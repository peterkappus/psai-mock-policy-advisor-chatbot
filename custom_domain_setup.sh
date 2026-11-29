#!/usr/bin/env bash
# Attach a custom HTTPS domain to an ECS Express Mode service.
# Covers ACM certificate, ALB listener/SNI, host-header routing, and Route 53 alias DNS.
set -euo pipefail

SERVICE_NAME="${SERVICE_NAME:-ask-policy}"
AWS_REGION="${AWS_REGION:-eu-west-2}"

usage() {
  cat <<'EOF'
Usage: ./custom_domain_setup.sh <main-domain> <custom-hostname> [options]

Arguments:
  main-domain       Route 53 hosted zone apex (e.g. example.gov.uk)
  custom-hostname   FQDN to serve over HTTPS (e.g. workshop.example.gov.uk)

Options:
  --service-name <name>  Express service name (default: ask-policy)
  --region <region>      AWS region of the Express service (default: eu-west-2)
  -h, --help             Show this help

Example:
  ./custom_domain_setup.sh example.gov.uk workshop.example.gov.uk

What this does:
  1. Finds the Express Mode ALB / HTTPS listener / listener rule
  2. Requests (or reuses) an ACM certificate for the custom hostname
  3. Creates Route 53 DNS validation records and waits for ISSUED
  4. Attaches the certificate to the ALB listener (SNI)
  5. Adds the custom hostname to the Express host-header rule
     (keeps the original *.on.aws hostname)
  6. Creates a Route 53 Alias A record to the ALB

Prerequisites:
  - AWS CLI v2 authenticated with rights for ACM, ELBv2, ECS, Route 53
  - Domain DNS hosted in Route 53 in this account
EOF
}

POSITIONAL=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --service-name) SERVICE_NAME="$2"; shift 2 ;;
    --region) AWS_REGION="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    -*)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
    *) POSITIONAL+=("$1"); shift ;;
  esac
done

if [[ ${#POSITIONAL[@]} -ne 2 ]]; then
  usage >&2
  exit 1
fi

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

need_cmd aws
need_cmd python3

MAIN_DOMAIN="${POSITIONAL[0]%.}"
CUSTOM_HOST="${POSITIONAL[1]#https://}"
CUSTOM_HOST="${CUSTOM_HOST#http://}"
CUSTOM_HOST="${CUSTOM_HOST%/}"
CUSTOM_HOST="${CUSTOM_HOST%.}"

if [[ -z "$MAIN_DOMAIN" || -z "$CUSTOM_HOST" ]]; then
  usage >&2
  exit 1
fi

if [[ "$CUSTOM_HOST" != *".$MAIN_DOMAIN" && "$CUSTOM_HOST" != "$MAIN_DOMAIN" ]]; then
  echo "ERROR: custom hostname '${CUSTOM_HOST}' is not under main domain '${MAIN_DOMAIN}'." >&2
  exit 1
fi

echo "==> Looking up Route 53 hosted zone for ${MAIN_DOMAIN}"
HOSTED_ZONE_ID="$(
  aws route53 list-hosted-zones-by-name \
    --dns-name "${MAIN_DOMAIN}." \
    --query "HostedZones[?Name=='${MAIN_DOMAIN}.'].Id | [0]" \
    --output text
)"
if [[ -z "$HOSTED_ZONE_ID" || "$HOSTED_ZONE_ID" == "None" ]]; then
  echo "ERROR: Could not find a Route 53 hosted zone for ${MAIN_DOMAIN}." >&2
  exit 1
fi
HOSTED_ZONE_ID="${HOSTED_ZONE_ID##*/}"
echo "Hosted zone ID: ${HOSTED_ZONE_ID}"

find_service_arn() {
  local clusters cluster arns arn
  clusters="$(aws ecs list-clusters --region "$AWS_REGION" --query 'clusterArns[]' --output text 2>/dev/null || true)"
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

echo "==> Finding Express Mode service '${SERVICE_NAME}' in ${AWS_REGION}"
SERVICE_ARN="$(find_service_arn)" || {
  echo "ERROR: Express Mode service '${SERVICE_NAME}' not found in ${AWS_REGION}." >&2
  exit 1
}
echo "Service ARN: ${SERVICE_ARN}"

REVISION_ARN="$(
  aws ecs describe-express-gateway-service \
    --service-arn "$SERVICE_ARN" \
    --region "$AWS_REGION" \
    --query 'service.activeConfigurations[0].serviceRevisionArn' \
    --output text
)"
if [[ -z "$REVISION_ARN" || "$REVISION_ARN" == "None" ]]; then
  echo "ERROR: No active service revision found for ${SERVICE_NAME}." >&2
  exit 1
fi

INGRESS_JSON="$(
  aws ecs describe-service-revisions \
    --service-revision-arns "$REVISION_ARN" \
    --region "$AWS_REGION" \
    --query 'serviceRevisions[0].ecsManagedResources.ingressPaths[0]' \
    --output json
)"

read -r EXPRESS_HOST ALB_ARN LISTENER_ARN RULE_ARN < <(
  python3 -c '
import json, sys
data = json.loads(sys.argv[1])
endpoint = (data.get("endpoint") or "")
endpoint = endpoint.removeprefix("https://").removeprefix("http://").rstrip("/")
alb = (data.get("loadBalancer") or {}).get("arn") or ""
listener = (data.get("listener") or {}).get("arn") or ""
rule = (data.get("rule") or {}).get("arn") or ""
print(endpoint, alb, listener, rule)
' "$INGRESS_JSON"
)

if [[ -z "$EXPRESS_HOST" || -z "$ALB_ARN" || -z "$LISTENER_ARN" || -z "$RULE_ARN" ]]; then
  echo "ERROR: Could not resolve Express ingress resources (endpoint/ALB/listener/rule)." >&2
  echo "$INGRESS_JSON" >&2
  exit 1
fi

echo "Express hostname: ${EXPRESS_HOST}"
echo "ALB: ${ALB_ARN}"
echo "Listener: ${LISTENER_ARN}"
echo "Rule: ${RULE_ARN}"

ALB_DNS="$(
  aws elbv2 describe-load-balancers \
    --load-balancer-arns "$ALB_ARN" \
    --region "$AWS_REGION" \
    --query 'LoadBalancers[0].DNSName' \
    --output text
)"
ALB_ZONE_ID="$(
  aws elbv2 describe-load-balancers \
    --load-balancer-arns "$ALB_ARN" \
    --region "$AWS_REGION" \
    --query 'LoadBalancers[0].CanonicalHostedZoneId' \
    --output text
)"
echo "ALB DNS: ${ALB_DNS}"

echo "==> Ensuring ACM certificate for ${CUSTOM_HOST} in ${AWS_REGION}"
CERT_ARN="$(
  aws acm list-certificates \
    --region "$AWS_REGION" \
    --certificate-statuses ISSUED PENDING_VALIDATION INACTIVE EXPIRED VALIDATION_TIMED_OUT \
    --query "CertificateSummaryList[?DomainName=='${CUSTOM_HOST}'].CertificateArn | [0]" \
    --output text
)"

if [[ -z "$CERT_ARN" || "$CERT_ARN" == "None" ]]; then
  echo "Requesting new ACM certificate..."
  CERT_ARN="$(
    aws acm request-certificate \
      --region "$AWS_REGION" \
      --domain-name "$CUSTOM_HOST" \
      --validation-method DNS \
      --query CertificateArn \
      --output text
  )"
  # Brief pause so DomainValidationOptions are populated.
  sleep 5
else
  echo "Reusing existing certificate: ${CERT_ARN}"
fi

CERT_STATUS="$(
  aws acm describe-certificate \
    --certificate-arn "$CERT_ARN" \
    --region "$AWS_REGION" \
    --query 'Certificate.Status' \
    --output text
)"
echo "Certificate: ${CERT_ARN} (${CERT_STATUS})"

if [[ "$CERT_STATUS" != "ISSUED" ]]; then
  echo "==> Creating/updating Route 53 DNS validation records"
  CERT_JSON="$(
    aws acm describe-certificate \
      --certificate-arn "$CERT_ARN" \
      --region "$AWS_REGION" \
      --output json
  )"
  VALIDATION_BATCH="$(
    python3 -c '
import json, sys
cert = json.loads(sys.argv[1])["Certificate"]
changes = []
seen = set()
for option in cert.get("DomainValidationOptions", []):
    record = option.get("ResourceRecord") or {}
    name = record.get("Name")
    value = record.get("Value")
    rtype = record.get("Type", "CNAME")
    if not name or not value:
        continue
    key = (name, value, rtype)
    if key in seen:
        continue
    seen.add(key)
    changes.append({
        "Action": "UPSERT",
        "ResourceRecordSet": {
            "Name": name,
            "Type": rtype,
            "TTL": 300,
            "ResourceRecords": [{"Value": value}],
        },
    })
if not changes:
    raise SystemExit("No ACM DNS validation records available yet; retry in a few seconds.")
print(json.dumps({"Comment": "ACM DNS validation", "Changes": changes}))
' "$CERT_JSON"
  )"
  aws route53 change-resource-record-sets \
    --hosted-zone-id "$HOSTED_ZONE_ID" \
    --change-batch "$VALIDATION_BATCH" >/dev/null
  echo "Waiting for ACM certificate validation (this can take several minutes)..."
  aws acm wait certificate-validated \
    --certificate-arn "$CERT_ARN" \
    --region "$AWS_REGION"
  echo "Certificate ISSUED."
fi

echo "==> Attaching certificate to ALB HTTPS listener (SNI)"
EXISTING_LISTENER_CERT="$(
  aws elbv2 describe-listener-certificates \
    --listener-arn "$LISTENER_ARN" \
    --region "$AWS_REGION" \
    --query "Certificates[?CertificateArn=='${CERT_ARN}'].CertificateArn | [0]" \
    --output text
)"
if [[ -z "$EXISTING_LISTENER_CERT" || "$EXISTING_LISTENER_CERT" == "None" ]]; then
  aws elbv2 add-listener-certificates \
    --listener-arn "$LISTENER_ARN" \
    --certificates "CertificateArn=${CERT_ARN}" \
    --region "$AWS_REGION" >/dev/null
  echo "Certificate attached."
else
  echo "Certificate already attached to listener."
fi

echo "==> Updating Express listener rule host-header conditions"
# Preserve rule actions (canary/blue-green weights) by only modifying conditions.
aws elbv2 modify-rule \
  --rule-arn "$RULE_ARN" \
  --region "$AWS_REGION" \
  --conditions "Field=host-header,Values=${EXPRESS_HOST},${CUSTOM_HOST}" >/dev/null
echo "Host headers now accept: ${EXPRESS_HOST} OR ${CUSTOM_HOST}"

echo "==> Creating Route 53 Alias A record ${CUSTOM_HOST} -> ALB"
ALIAS_BATCH="$(
  python3 -c '
import json, sys
custom_host, alb_zone_id, alb_dns = sys.argv[1:4]
print(json.dumps({
  "Comment": "Custom domain alias to ECS Express ALB",
  "Changes": [{
    "Action": "UPSERT",
    "ResourceRecordSet": {
      "Name": custom_host + ".",
      "Type": "A",
      "AliasTarget": {
        "HostedZoneId": alb_zone_id,
        "DNSName": alb_dns,
        "EvaluateTargetHealth": False,
      },
    },
  }],
}))
' "$CUSTOM_HOST" "$ALB_ZONE_ID" "$ALB_DNS"
)"
aws route53 change-resource-record-sets \
  --hosted-zone-id "$HOSTED_ZONE_ID" \
  --change-batch "$ALIAS_BATCH" >/dev/null

echo
echo "SUCCESS."
echo "Custom URL:  https://${CUSTOM_HOST}/"
echo "Express URL: https://${EXPRESS_HOST}/"
echo
echo "DNS and certificate propagation can take a few minutes. Verify with:"
echo "  dig +short ${CUSTOM_HOST}"
echo "  curl -I https://${CUSTOM_HOST}/"
echo
echo "Ask IT to allowlist https://${CUSTOM_HOST}/ for workshop participants if needed."
