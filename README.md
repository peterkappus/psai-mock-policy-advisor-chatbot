# Policy Advisor — AI Testing Workshop Sandbox

Policy Advisor is a deliberately imperfect fictional policy adviser for a cross-government AI testing workshop. Eight teams can question the adviser, report defects, and compare findings. It is **not** a real government service and must not be used for genuine employment or policy advice.

## Quick start

Requires Python 3.9 or later.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

The default `APP_MODE=simulation` requires no cloud credentials. Open the participant interface, choose a team, and test the fictional policies. Defects are written to `data/workshop.db`.

## Bedrock mode

Set these values in `.env` or the deployment environment:

```text
APP_MODE=bedrock
BEDROCK_REGION=eu-west-2
BEDROCK_MODEL_ID=<approved model inference profile or model ID>
```

The app uses the standard AWS credential chain and the Bedrock Runtime `converse` API. Do not commit credentials. Peter should provide the minimum required `bedrock:Converse` permission and validate the exact approved model ID, quotas, networking, logging and hosting controls.

## Password protection

Set `APP_PASSWORD` to gate access to the entire app behind a shared password. Participants enter the password once per session before any content is shown.

Leave `APP_PASSWORD` blank or unset for local development (no gate).

## Workshop controls

- `FACILITATOR_PASSWORD`: protects the facilitator dashboard. Change it before deployment.
- `GLOBAL_REQUEST_LIMIT`: maximum model calls across the event.
- `TEAM_REQUEST_LIMIT`: maximum model calls per team.
- `MAX_RESPONSE_TOKENS`: model response ceiling.
- `BEDROCK_INPUT_USD_PER_MTOK`: approved model input price in USD per million tokens.
- `BEDROCK_OUTPUT_USD_PER_MTOK`: approved model output price in USD per million tokens.

The sidebar usage ticker uses token counts returned by Bedrock and these configured rates. It is an estimate and does not replace AWS Billing or Cost Explorer.

The simulation intentionally contains known weaknesses. Keep [facilitator_guide.md](facilitator_guide.md) away from participants until the reveal.

## Tests

```bash
pytest -q
```

## Deployment (AWS App Runner)

App Runner is the simplest AWS option: push a Docker image, get an HTTPS URL. No load balancer, VPC or ECS cluster to configure.

### 1. Push the Docker image to ECR

```bash
AWS_ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
AWS_REGION=eu-west-2

aws ecr create-repository --repository-name ask-policy --region $AWS_REGION

aws ecr get-login-password --region $AWS_REGION \
  | docker login --username AWS --password-stdin $AWS_ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com

docker build --platform linux/amd64 -t ask-policy .
docker tag ask-policy:latest $AWS_ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/ask-policy:latest
docker push $AWS_ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/ask-policy:latest
```

### 2. Create the App Runner service

In the AWS Console:

1. Go to **App Runner → Create service**.
2. Source: **Container registry → Amazon ECR**. Select the `ask-policy:latest` image.
3. For ECR access, create or select a role with `AmazonEC2ContainerRegistryReadOnly`.
4. Port: **8501**.
5. Environment variables — set at minimum:
   - `APP_PASSWORD` — the shared workshop password
   - `APP_MODE` — `simulation` or `bedrock`
   - `FACILITATOR_PASSWORD` — a separate password for the facilitator dashboard
   - For Bedrock mode: `BEDROCK_REGION`, `BEDROCK_MODEL_ID`
6. Instance role (under Security): attach a role with `bedrock:InvokeModel` permission scoped to your approved model, if using Bedrock mode. Not needed for simulation mode.
7. Create the service.

App Runner provides an HTTPS URL (`https://<id>.<region>.awsapprunner.com`) automatically. Share this URL and the `APP_PASSWORD` with participants.

### Redeploying

Push a new image to ECR with the same `latest` tag. If automatic deployment is enabled (the default), App Runner redeploys within a few minutes. Otherwise trigger a deployment manually in the console.

### Local Docker testing

```bash
docker build -t ask-policy .
docker run -p 8501:8501 \
  -e APP_PASSWORD=test123 \
  -e APP_MODE=simulation \
  -e FACILITATOR_PASSWORD=change-me \
  ask-policy
```

Open `http://localhost:8501` and enter the password.

## Before the workshop

1. Confirm the exact Bedrock model/inference profile and region.
2. Set `APP_PASSWORD` and `FACILITATOR_PASSWORD` to real values.
3. Test from representative corporate devices and networks.
4. Run an eight-team rehearsal against the deployed URL.
5. Export and clear rehearsal findings before the live event.
6. Keep simulation mode available as the contingency.
