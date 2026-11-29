# Policy Advisor — AI Testing Workshop Sandbox

Policy Advisor is a deliberately imperfect fictional policy adviser for a cross-government AI testing workshop. Teams question the adviser and report defects (in-app or orally). It is **not** a real government service and must not be used for genuine employment or policy advice.

## Quick start

Requires Python 3.9 or later.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

The default `APP_MODE=simulation` needs no cloud credentials. Open the participant interface, choose a team, and test the fictional policies.

## Configuration

| Variable | Purpose | Default |
|----------|---------|---------|
| `APP_PASSWORD` | Shared workshop gate (blank = no gate) | unset |
| `APP_MODE` | `simulation` or `bedrock` | `simulation` |
| `ENABLE_DEFECT_REPORTING` | In-app defect capture / findings / CSV | `false` |
| `FACILITATOR_PASSWORD` | Facilitator dashboard password | `change-me` |
| `GLOBAL_REQUEST_LIMIT` | Max model calls for the event | `5000` |
| `TEAM_REQUEST_LIMIT` | Max model calls per team | `250` |
| `MAX_RESPONSE_TOKENS` | Model response ceiling | `500` |
| `BEDROCK_REGION` | Region for Bedrock Runtime | `eu-west-2` |
| `BEDROCK_MODEL_ID` | Approved model / inference profile (Bedrock mode) | unset |
| `BEDROCK_INPUT_USD_PER_MTOK` | Input price for the usage ticker | `0` |
| `BEDROCK_OUTPUT_USD_PER_MTOK` | Output price for the usage ticker | `0` |

With `ENABLE_DEFECT_REPORTING=false` (the workshop default), teams capture findings orally. Request counts and token/cost estimates still use a local SQLite file on the container and **reset when the task is replaced**.

The simulation contains known weaknesses. Keep [facilitator_guide.md](facilitator_guide.md) away from participants until the reveal.

## Bedrock mode

```text
APP_MODE=bedrock
BEDROCK_REGION=eu-west-2
BEDROCK_MODEL_ID=<approved model inference profile or model ID>
```

Uses the standard AWS credential chain and Bedrock Runtime `converse`. Do not commit credentials. Grant the minimum `bedrock:InvokeModel` permission on the approved model and validate quotas, networking, and logging.

## Tests

```bash
pytest -q
```

## Deploy (ECS Express Mode)

Hosting uses **Amazon ECS Express Mode** (AWS’s recommended path now that App Runner is closed to new customers). The workshop runs as **one Fargate task** (`minTaskCount=1`, `maxTaskCount=1`) so local SQLite stays consistent for a small audience (&lt;30 people).

### Prerequisites

- AWS CLI v2 with `ecs create-express-gateway-service` support
- Docker
- Credentials that can manage ECR, IAM roles (first run), and ECS Express Mode

### One-command deploy

```bash
chmod +x deploy.sh
./deploy.sh
```

The script:

1. Creates IAM roles if missing (execution, Express infrastructure; Bedrock task role only when needed)
2. Creates the ECR repository if missing
3. Builds and pushes an amd64 image (`.dockerignore` keeps `.env`, `.venv`, and `data/` out)
4. Creates or updates the Express service with simulation mode and defect reporting off
5. Prints the public HTTPS URL

Passwords are read from `APP_PASSWORD` / `FACILITATOR_PASSWORD` or prompted interactively.

### Switch on Bedrock

```bash
./deploy.sh --bedrock --model-id "<approved-model-or-inference-profile-id>"
```

### Optional flags

```bash
./deploy.sh --enable-defects          # in-app defect reporting
./deploy.sh --region eu-west-2
./deploy.sh --service-name ask-policy
./deploy.sh --app-password '…' --facilitator-password '…'
```

### View logs (CloudWatch)

After deployment, tail logs from the ECS-created log group:

```bash
aws logs tail /aws/ecs/default/ask-policy-a492 \
  --region eu-west-2 \
  --follow
```

Useful variants:

```bash
aws logs tail /aws/ecs/default/ask-policy-a492 \
  --region eu-west-2 \
  --since 10m \
  --follow

aws logs tail /aws/ecs/default/ask-policy-a492 \
  --region eu-west-2 \
  --since 30m \
  --follow \
  --format short
```

If `aws logs tail` is unavailable, find the newest stream first:

```bash
aws logs describe-log-streams \
  --log-group-name /aws/ecs/default/ask-policy-a492 \
  --region eu-west-2 \
  --order-by LastEventTime \
  --descending \
  --max-items 1
```

## Custom domain (HTTPS)

A plain CNAME to the Express `*.on.aws` URL is **not** enough: that hostname’s ACM certificate will not match your custom domain, so browsers fail TLS. Use `custom_domain_setup.sh` instead. It:

1. Finds the Express Mode ALB / HTTPS listener / rule  
2. Requests or reuses an ACM certificate for your hostname  
3. Creates Route 53 DNS validation records and waits for issuance  
4. Attaches the certificate to the ALB listener (SNI)  
5. Adds your hostname to the Express host-header rule (keeps `*.on.aws`)  
6. Creates a Route 53 **Alias A** record to the ALB  

```bash
chmod +x custom_domain_setup.sh
./custom_domain_setup.sh <main-domain> <custom-hostname>
```

Example:

```bash
./custom_domain_setup.sh example.gov.uk workshop.example.gov.uk
```

Requires the domain’s DNS to be in Route 53 in this account. Optional flags: `--service-name ask-policy`, `--region eu-west-2`.

### DNS troubleshooting (`.on.aws` endpoint)

If the ECS endpoint does not open in a browser but the service looks healthy, test DNS resolution:

```bash
nslookup as-<id>.ecs.eu-west-2.on.aws
nslookup as-<id>.ecs.eu-west-2.on.aws 8.8.8.8
```

If your normal resolver fails but `8.8.8.8` works, the deployment is usually fine and the issue is local/corporate DNS policy.

You can also verify HTTPS reachability directly by pinning a resolved IP:

```bash
curl -I --resolve as-<id>.ecs.eu-west-2.on.aws:443:<ip> \
  https://as-<id>.ecs.eu-west-2.on.aws/
```

Workshop guidance:

- Participants on the same corporate network may hit the same DNS issue.
- Confirm endpoint access from representative participant networks before the event.
- Ask network/IT teams to allow DNS resolution and HTTPS egress for the ECS Express endpoint domain (for example `*.ecs.eu-west-2.on.aws` / `*.on.aws`) if blocked.
- Per-participant DNS workarounds are not practical for live workshops.

### Local Docker smoke test

```bash
docker build -t ask-policy .
docker run -p 8501:8501 \
  -e APP_PASSWORD=test123 \
  -e APP_MODE=simulation \
  -e ENABLE_DEFECT_REPORTING=false \
  -e FACILITATOR_PASSWORD=change-me \
  ask-policy
```

Open `http://localhost:8501`.

## Before the workshop

1. Run `./deploy.sh` (simulation) and confirm the HTTPS URL and passwords.
2. Rehearse with 5–6 teams from representative corporate networks.
3. Keep simulation mode available as the Bedrock contingency.
4. If enabling Bedrock for the live event, redeploy with `./deploy.sh --bedrock --model-id …` and confirm model access in-region.
5. Remember usage counters reset on redeploy; with defect reporting off, findings are oral.

---

## Appendix: IAM roles (reference)

`deploy.sh` creates these automatically on first run. Use this section only if you need to recreate roles by hand.

### Task execution role (`ecsTaskExecutionRole`)

Trust: `ecs-tasks.amazonaws.com`. Managed policy: `AmazonECSTaskExecutionRolePolicy`.

```bash
aws iam create-role \
  --role-name ecsTaskExecutionRole \
  --assume-role-policy-document '{
    "Version": "2012-10-17",
    "Statement": [{
      "Effect": "Allow",
      "Principal": {"Service": "ecs-tasks.amazonaws.com"},
      "Action": "sts:AssumeRole"
    }]
  }'

aws iam attach-role-policy \
  --role-name ecsTaskExecutionRole \
  --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy
```

### Infrastructure role (`ecsInfrastructureRoleForExpressServices`)

Trust: `ecs.amazonaws.com`. Managed policy: `AmazonECSInfrastructureRoleforExpressGatewayServices`.

If the console created this role, its ARN includes a path such as `role/service-role/...`. `deploy.sh` resolves the real ARN via `iam get-role` so create/update calls do not use a constructed ARN missing that path.

```bash
aws iam create-role \
  --role-name ecsInfrastructureRoleForExpressServices \
  --assume-role-policy-document '{
    "Version": "2012-10-17",
    "Statement": [{
      "Sid": "AllowAccessInfrastructureForECSExpressServices",
      "Effect": "Allow",
      "Principal": {"Service": "ecs.amazonaws.com"},
      "Action": "sts:AssumeRole"
    }]
  }'

aws iam attach-role-policy \
  --role-name ecsInfrastructureRoleForExpressServices \
  --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices
```

### Task role for Bedrock only (`askPolicyTaskRole`)

Trust: `ecs-tasks.amazonaws.com`. Inline policy granting `bedrock:InvokeModel` on foundation models and inference profiles in your region. Prefer narrowing `Resource` to the approved model ARN. See `deploy.sh` for the exact policy document it applies.
