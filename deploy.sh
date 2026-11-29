#!/usr/bin/env bash
# Deploy Policy Advisor to Amazon ECS Express Mode (single task, simulation by default).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

SERVICE_NAME="${SERVICE_NAME:-ask-policy}"
ECR_REPO="${ECR_REPO:-ask-policy}"
AWS_REGION="${AWS_REGION:-eu-west-2}"
EXECUTION_ROLE_NAME="${EXECUTION_ROLE_NAME:-ecsTaskExecutionRole}"
INFRA_ROLE_NAME="${INFRA_ROLE_NAME:-ecsInfrastructureRoleForExpressServices}"
TASK_ROLE_NAME="${TASK_ROLE_NAME:-askPolicyTaskRole}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
ENABLE_DEFECT_REPORTING="${ENABLE_DEFECT_REPORTING:-false}"
APP_MODE="${APP_MODE:-simulation}"
BEDROCK_REGION="${BEDROCK_REGION:-$AWS_REGION}"
BEDROCK_MODEL_ID="${BEDROCK_MODEL_ID:-}"
USE_BEDROCK=0

usage() {
  cat <<'EOF'
Usage: ./deploy.sh [options]

Options:
  --bedrock              Deploy with APP_MODE=bedrock (requires BEDROCK_MODEL_ID)
  --model-id <id>        Bedrock model / inference profile ID
  --region <region>      AWS region (default: eu-west-2)
  --service-name <name>  ECS Express service name (default: ask-policy)
  --enable-defects       Set ENABLE_DEFECT_REPORTING=true
  --app-password <pw>    Workshop gate password (or set APP_PASSWORD)
  --facilitator-password <pw>
                         Facilitator dashboard password (or set FACILITATOR_PASSWORD)
  -h, --help             Show this help

Environment variables are also accepted for the values above.
Passwords default to prompting interactively when unset.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bedrock) USE_BEDROCK=1; APP_MODE=bedrock; shift ;;
    --model-id) BEDROCK_MODEL_ID="$2"; shift 2 ;;
    --region) AWS_REGION="$2"; BEDROCK_REGION="${BEDROCK_REGION:-$2}"; shift 2 ;;
    --service-name) SERVICE_NAME="$2"; shift 2 ;;
    --enable-defects) ENABLE_DEFECT_REPORTING=true; shift ;;
    --app-password) APP_PASSWORD="$2"; shift 2 ;;
    --facilitator-password) FACILITATOR_PASSWORD="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
  esac
done

if [[ "$USE_BEDROCK" -eq 1 || "$APP_MODE" == "bedrock" ]]; then
  APP_MODE=bedrock
  if [[ -z "$BEDROCK_MODEL_ID" ]]; then
    echo "BEDROCK_MODEL_ID is required for Bedrock mode (pass --model-id or set the env var)." >&2
    exit 1
  fi
fi

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

need_cmd aws
need_cmd docker
need_cmd python3

if ! aws ecs create-express-gateway-service help >/dev/null 2>&1; then
  echo "Your AWS CLI does not support ecs create-express-gateway-service. Upgrade AWS CLI v2." >&2
  exit 1
fi

AWS_ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
IMAGE_URI="${AWS_ACCOUNT}.dkr.ecr.${AWS_REGION}.amazonaws.com/${ECR_REPO}:${IMAGE_TAG}"
# Role ARNs are resolved after ensure_* below — console-created roles often use /service-role/.
EXECUTION_ROLE_ARN=""
INFRA_ROLE_ARN=""
TASK_ROLE_ARN=""

if [[ -z "${APP_PASSWORD:-}" ]]; then
  read -r -s -p "APP_PASSWORD (workshop gate): " APP_PASSWORD
  echo
fi
if [[ -z "${FACILITATOR_PASSWORD:-}" ]]; then
  read -r -s -p "FACILITATOR_PASSWORD: " FACILITATOR_PASSWORD
  echo
fi
if [[ -z "$APP_PASSWORD" || -z "$FACILITATOR_PASSWORD" ]]; then
  echo "APP_PASSWORD and FACILITATOR_PASSWORD are required." >&2
  exit 1
fi
if [[ "$FACILITATOR_PASSWORD" == "change-me" ]]; then
  echo "Refusing to deploy with the default facilitator password. Choose a real value." >&2
  exit 1
fi

role_exists() {
  aws iam get-role --role-name "$1" >/dev/null 2>&1
}

role_arn() {
  aws iam get-role --role-name "$1" --query 'Role.Arn' --output text
}

ensure_execution_role() {
  if role_exists "$EXECUTION_ROLE_NAME"; then
    echo "Using existing role ${EXECUTION_ROLE_NAME}"
  else
    echo "Creating role ${EXECUTION_ROLE_NAME}"
    aws iam create-role \
      --role-name "$EXECUTION_ROLE_NAME" \
      --assume-role-policy-document '{
        "Version": "2012-10-17",
        "Statement": [{
          "Effect": "Allow",
          "Principal": {"Service": "ecs-tasks.amazonaws.com"},
          "Action": "sts:AssumeRole"
        }]
      }' >/dev/null
  fi
  aws iam attach-role-policy \
    --role-name "$EXECUTION_ROLE_NAME" \
    --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy \
    >/dev/null 2>&1 || true
  EXECUTION_ROLE_ARN="$(role_arn "$EXECUTION_ROLE_NAME")"
  echo "Execution role ARN: ${EXECUTION_ROLE_ARN}"
}

ensure_infra_role() {
  if role_exists "$INFRA_ROLE_NAME"; then
    echo "Using existing role ${INFRA_ROLE_NAME}"
  else
    echo "Creating role ${INFRA_ROLE_NAME}"
    aws iam create-role \
      --role-name "$INFRA_ROLE_NAME" \
      --assume-role-policy-document '{
        "Version": "2012-10-17",
        "Statement": [{
          "Sid": "AllowAccessInfrastructureForECSExpressServices",
          "Effect": "Allow",
          "Principal": {"Service": "ecs.amazonaws.com"},
          "Action": "sts:AssumeRole"
        }]
      }' >/dev/null
  fi
  aws iam attach-role-policy \
    --role-name "$INFRA_ROLE_NAME" \
    --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices \
    >/dev/null 2>&1 || true
  INFRA_ROLE_ARN="$(role_arn "$INFRA_ROLE_NAME")"
  echo "Infrastructure role ARN: ${INFRA_ROLE_ARN}"
}

ensure_bedrock_task_role() {
  if role_exists "$TASK_ROLE_NAME"; then
    echo "Using existing role ${TASK_ROLE_NAME}"
  else
    echo "Creating role ${TASK_ROLE_NAME}"
    aws iam create-role \
      --role-name "$TASK_ROLE_NAME" \
      --assume-role-policy-document '{
        "Version": "2012-10-17",
        "Statement": [{
          "Effect": "Allow",
          "Principal": {"Service": "ecs-tasks.amazonaws.com"},
          "Action": "sts:AssumeRole"
        }]
      }' >/dev/null
  fi
  aws iam put-role-policy \
    --role-name "$TASK_ROLE_NAME" \
    --policy-name BedrockInvokeAccess \
    --policy-document "{
      \"Version\": \"2012-10-17\",
      \"Statement\": [{
        \"Effect\": \"Allow\",
        \"Action\": \"bedrock:InvokeModel\",
        \"Resource\": [
          \"arn:aws:bedrock:${BEDROCK_REGION}::foundation-model/*\",
          \"arn:aws:bedrock:${BEDROCK_REGION}:${AWS_ACCOUNT}:inference-profile/*\"
        ]
      }]
    }"
  TASK_ROLE_ARN="$(role_arn "$TASK_ROLE_NAME")"
  echo "Task role ARN: ${TASK_ROLE_ARN}"
}

ensure_ecr_repo() {
  if aws ecr describe-repositories --repository-names "$ECR_REPO" --region "$AWS_REGION" >/dev/null 2>&1; then
    echo "Using existing ECR repository ${ECR_REPO}"
    return
  fi
  echo "Creating ECR repository ${ECR_REPO}"
  aws ecr create-repository --repository-name "$ECR_REPO" --region "$AWS_REGION" >/dev/null
}

build_primary_container_json() {
  local env_json
  env_json="$(
    APP_PASSWORD="$APP_PASSWORD" \
    FACILITATOR_PASSWORD="$FACILITATOR_PASSWORD" \
    APP_MODE="$APP_MODE" \
    ENABLE_DEFECT_REPORTING="$ENABLE_DEFECT_REPORTING" \
    BEDROCK_REGION="$BEDROCK_REGION" \
    BEDROCK_MODEL_ID="$BEDROCK_MODEL_ID" \
    IMAGE_URI="$IMAGE_URI" \
    python3 - <<'PY'
import json, os

env = [
    {"name": "APP_PASSWORD", "value": os.environ["APP_PASSWORD"]},
    {"name": "FACILITATOR_PASSWORD", "value": os.environ["FACILITATOR_PASSWORD"]},
    {"name": "APP_MODE", "value": os.environ["APP_MODE"]},
    {"name": "ENABLE_DEFECT_REPORTING", "value": os.environ["ENABLE_DEFECT_REPORTING"]},
]
if os.environ["APP_MODE"] == "bedrock":
    env.extend([
        {"name": "BEDROCK_REGION", "value": os.environ["BEDROCK_REGION"]},
        {"name": "BEDROCK_MODEL_ID", "value": os.environ["BEDROCK_MODEL_ID"]},
    ])

print(json.dumps({
    "image": os.environ["IMAGE_URI"],
    "containerPort": 8501,
    "environment": env,
}))
PY
  )"
  printf '%s' "$env_json"
}

find_service_arn() {
  local clusters cluster arns arn
  clusters="$(aws ecs list-clusters --region "$AWS_REGION" --query 'clusterArns[]' --output text 2>/dev/null || true)"
  # Always check the default cluster name as well.
  clusters="default ${clusters}"
  for cluster in $clusters; do
    [[ -z "$cluster" || "$cluster" == "None" ]] && continue
    arns="$(aws ecs list-services --cluster "$cluster" --region "$AWS_REGION" \
      --query 'serviceArns[]' --output text 2>/dev/null || true)"
    for arn in $arns; do
      [[ -z "$arn" || "$arn" == "None" ]] && continue
      case "$arn" in
        */"${SERVICE_NAME}")
          if aws ecs describe-express-gateway-service --service-arn "$arn" --region "$AWS_REGION" >/dev/null 2>&1; then
            printf '%s' "$arn"
            return 0
          fi
          ;;
      esac
    done
  done
  return 1
}

print_endpoint() {
  local service_arn="$1"
  local endpoint
  endpoint="$(aws ecs describe-express-gateway-service \
    --service-arn "$service_arn" \
    --region "$AWS_REGION" \
    --query 'service.activeServiceRevision.ingressPaths[0].endpoint' \
    --output text 2>/dev/null || true)"
  if [[ -z "$endpoint" || "$endpoint" == "None" ]]; then
    endpoint="$(aws ecs describe-express-gateway-service \
      --service-arn "$service_arn" \
      --region "$AWS_REGION" \
      --query 'service.serviceRevisions[0].ingressPaths[0].endpoint' \
      --output text 2>/dev/null || true)"
  fi
  if [[ -n "$endpoint" && "$endpoint" != "None" ]]; then
    echo "Service URL: ${endpoint}"
  else
    echo "Service ARN: ${service_arn}"
    echo "URL not ready yet. Check: aws ecs describe-express-gateway-service --service-arn ${service_arn} --region ${AWS_REGION}"
  fi
}

echo "==> Ensuring IAM roles"
ensure_execution_role
ensure_infra_role
if [[ "$APP_MODE" == "bedrock" ]]; then
  ensure_bedrock_task_role
fi

echo "==> Ensuring ECR repository"
ensure_ecr_repo

echo "==> Logging in to ECR"
aws ecr get-login-password --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "${AWS_ACCOUNT}.dkr.ecr.${AWS_REGION}.amazonaws.com"

echo "==> Building and pushing ${IMAGE_URI}"
docker build --platform linux/amd64 -t "${ECR_REPO}:${IMAGE_TAG}" .
docker tag "${ECR_REPO}:${IMAGE_TAG}" "$IMAGE_URI"
docker push "$IMAGE_URI"

PRIMARY_CONTAINER="$(build_primary_container_json)"
SCALING_TARGET='{"minTaskCount":1,"maxTaskCount":1}'

SERVICE_ARN=""
if SERVICE_ARN="$(find_service_arn)"; then
  echo "==> Updating existing Express service ${SERVICE_NAME}"
  UPDATE_ARGS=(
    ecs update-express-gateway-service
    --region "$AWS_REGION"
    --service-arn "$SERVICE_ARN"
    --primary-container "$PRIMARY_CONTAINER"
    --scaling-target "$SCALING_TARGET"
    --health-check-path "/_stcore/health"
  )
  if [[ "$APP_MODE" == "bedrock" ]]; then
    UPDATE_ARGS+=(--task-role-arn "$TASK_ROLE_ARN")
  fi
  aws "${UPDATE_ARGS[@]}" >/dev/null
else
  echo "==> Creating Express service ${SERVICE_NAME} (single task)"
  CREATE_ARGS=(
    ecs create-express-gateway-service
    --region "$AWS_REGION"
    --service-name "$SERVICE_NAME"
    --execution-role-arn "$EXECUTION_ROLE_ARN"
    --infrastructure-role-arn "$INFRA_ROLE_ARN"
    --health-check-path "/_stcore/health"
    --primary-container "$PRIMARY_CONTAINER"
    --scaling-target "$SCALING_TARGET"
  )
  if [[ "$APP_MODE" == "bedrock" ]]; then
    CREATE_ARGS+=(--task-role-arn "$TASK_ROLE_ARN")
  fi
  CREATE_OUT="$(aws "${CREATE_ARGS[@]}")"
  SERVICE_ARN="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["service"]["serviceArn"])' <<<"$CREATE_OUT")"
fi

echo "==> Waiting briefly for endpoint provisioning"
sleep 5
print_endpoint "$SERVICE_ARN"
echo
echo "Mode: ${APP_MODE}"
echo "Defect reporting: ${ENABLE_DEFECT_REPORTING}"
echo "Note: SQLite usage counters reset whenever the task is replaced."
