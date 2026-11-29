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

## Deployment (ECS Express Mode)

ECS Express Mode is the simplest way to deploy a container on AWS. You provide a container image and two IAM roles; ECS provisions the Fargate service, Application Load Balancer with TLS, auto-scaling, security groups, and CloudWatch logging automatically. You get a public HTTPS URL.

### Prerequisites

- AWS CLI v2 with `ecs create-express-gateway-service` support (run `aws ecs create-express-gateway-service help` to verify)
- Docker
- Two IAM roles (see step 2 below)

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

### 2. Create the IAM roles

You need two roles (three if using Bedrock mode). Create them in the AWS Console under **IAM → Roles → Create role**, or use the CLI commands below.

#### a) Task execution role

This lets ECS pull images from ECR and write logs to CloudWatch.

1. Go to **IAM → Roles → Create role**.
2. Trusted entity type: **AWS service**.
3. Use case: **Elastic Container Service → Elastic Container Service Task**.
4. Click **Next**.
5. Search for and select the managed policy **AmazonECSTaskExecutionRolePolicy**.
6. Click **Next**.
7. Role name: `ecsTaskExecutionRole`.
8. Click **Create role**.

Or via the CLI:

```bash
cat > /tmp/ecs-task-trust.json << 'TRUST'
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Service": "ecs-tasks.amazonaws.com"},
    "Action": "sts:AssumeRole"
  }]
}
TRUST

aws iam create-role \
  --role-name ecsTaskExecutionRole \
  --assume-role-policy-document file:///tmp/ecs-task-trust.json

aws iam attach-role-policy \
  --role-name ecsTaskExecutionRole \
  --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy
```

#### b) Infrastructure role

This lets ECS create and manage the load balancer, target groups, security groups, and auto-scaling on your behalf. It is used only during service create/update/delete operations.

1. Go to **IAM → Roles → Create role**.
2. Trusted entity type: **Custom trust policy**. Paste the following:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Principal": {"Service": "ecs.amazonaws.com"},
       "Action": "sts:AssumeRole"
     }]
   }
   ```
3. Click **Next**.
4. Skip the managed policies page (click **Next** — we will add an inline policy after creation).
5. Role name: `ecsExpressInfraRole`.
6. Click **Create role**.
7. Open the newly created role and click **Add permissions → Create inline policy**.
8. Switch to the **JSON** editor and paste:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Sid": "ELB",
         "Effect": "Allow",
         "Action": [
           "elasticloadbalancing:CreateLoadBalancer",
           "elasticloadbalancing:DeleteLoadBalancer",
           "elasticloadbalancing:DescribeLoadBalancers",
           "elasticloadbalancing:ModifyLoadBalancerAttributes",
           "elasticloadbalancing:DescribeLoadBalancerAttributes",
           "elasticloadbalancing:CreateTargetGroup",
           "elasticloadbalancing:DeleteTargetGroup",
           "elasticloadbalancing:DescribeTargetGroups",
           "elasticloadbalancing:ModifyTargetGroupAttributes",
           "elasticloadbalancing:DescribeTargetGroupAttributes",
           "elasticloadbalancing:DescribeTargetHealth",
           "elasticloadbalancing:CreateListener",
           "elasticloadbalancing:DeleteListener",
           "elasticloadbalancing:DescribeListeners",
           "elasticloadbalancing:CreateRule",
           "elasticloadbalancing:DeleteRule",
           "elasticloadbalancing:DescribeRules",
           "elasticloadbalancing:RegisterTargets",
           "elasticloadbalancing:DeregisterTargets",
           "elasticloadbalancing:AddTags",
           "elasticloadbalancing:RemoveTags",
           "elasticloadbalancing:DescribeTags"
         ],
         "Resource": "*"
       },
       {
         "Sid": "EC2SecurityGroups",
         "Effect": "Allow",
         "Action": [
           "ec2:CreateSecurityGroup",
           "ec2:DeleteSecurityGroup",
           "ec2:DescribeSecurityGroups",
           "ec2:AuthorizeSecurityGroupIngress",
           "ec2:RevokeSecurityGroupIngress",
           "ec2:AuthorizeSecurityGroupEgress",
           "ec2:RevokeSecurityGroupEgress",
           "ec2:DescribeVpcs",
           "ec2:DescribeSubnets",
           "ec2:CreateTags",
           "ec2:DeleteTags"
         ],
         "Resource": "*"
       },
       {
         "Sid": "AutoScaling",
         "Effect": "Allow",
         "Action": [
           "application-autoscaling:RegisterScalableTarget",
           "application-autoscaling:DeregisterScalableTarget",
           "application-autoscaling:DescribeScalableTargets",
           "application-autoscaling:PutScalingPolicy",
           "application-autoscaling:DeleteScalingPolicy",
           "application-autoscaling:DescribeScalingPolicies"
         ],
         "Resource": "*"
       },
       {
         "Sid": "ECS",
         "Effect": "Allow",
         "Action": [
           "ecs:CreateService",
           "ecs:UpdateService",
           "ecs:DeleteService",
           "ecs:DescribeServices",
           "ecs:RegisterTaskDefinition",
           "ecs:DeregisterTaskDefinition",
           "ecs:DescribeTaskDefinition",
           "ecs:CreateCluster",
           "ecs:DescribeClusters"
         ],
         "Resource": "*"
       },
       {
         "Sid": "CloudWatch",
         "Effect": "Allow",
         "Action": [
           "logs:CreateLogGroup",
           "logs:DescribeLogGroups"
         ],
         "Resource": "*"
       },
       {
         "Sid": "IAMPassRole",
         "Effect": "Allow",
         "Action": "iam:PassRole",
         "Resource": "*",
         "Condition": {
           "StringEquals": {
             "iam:PassedToService": "ecs-tasks.amazonaws.com"
           }
         }
       }
     ]
   }
   ```
9. Name the policy `ECSExpressInfraPolicy` and click **Create policy**.

Or via the CLI:

```bash
cat > /tmp/ecs-infra-trust.json << 'TRUST'
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {"Service": "ecs.amazonaws.com"},
    "Action": "sts:AssumeRole"
  }]
}
TRUST

aws iam create-role \
  --role-name ecsExpressInfraRole \
  --assume-role-policy-document file:///tmp/ecs-infra-trust.json

aws iam put-role-policy \
  --role-name ecsExpressInfraRole \
  --policy-name ECSExpressInfraPolicy \
  --policy-document file:///tmp/ecs-express-infra-policy.json
```

Save the JSON policy above as `/tmp/ecs-express-infra-policy.json` before running the last command.

#### c) Task role (optional — Bedrock mode only)

This lets the running container call Bedrock. Skip this if using simulation mode.

1. Go to **IAM → Roles → Create role**.
2. Trusted entity type: **AWS service**.
3. Use case: **Elastic Container Service → Elastic Container Service Task**.
4. Click **Next**. Skip the managed policies page (click **Next** again).
5. Role name: `askPolicyTaskRole`.
6. Click **Create role**.
7. Open the newly created role and click **Add permissions → Create inline policy**.
8. Switch to the **JSON** editor and paste:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": "bedrock:InvokeModel",
       "Resource": "arn:aws:bedrock:eu-west-2::foundation-model/*"
     }]
   }
   ```
   Narrow the `Resource` to your specific model ARN for production use.
9. Name the policy `BedrockInvokeAccess` and click **Create policy**.

### 3. Create the Express service

```bash
aws ecs create-express-gateway-service \
  --region $AWS_REGION \
  --service-name ask-policy \
  --execution-role-arn arn:aws:iam::${AWS_ACCOUNT}:role/ecsTaskExecutionRole \
  --infrastructure-role-arn arn:aws:iam::${AWS_ACCOUNT}:role/ecsExpressInfraRole \
  --health-check-path "/_stcore/health" \
  --primary-container '{
    "image": "'${AWS_ACCOUNT}'.dkr.ecr.'${AWS_REGION}'.amazonaws.com/ask-policy:latest",
    "containerPort": 8501,
    "environment": [
      {"name": "APP_PASSWORD", "value": "your-workshop-password"},
      {"name": "APP_MODE", "value": "simulation"},
      {"name": "FACILITATOR_PASSWORD", "value": "your-facilitator-password"}
    ]
  }'
```

For Bedrock mode, add `BEDROCK_REGION` and `BEDROCK_MODEL_ID` to the environment list and append `--task-role-arn` with your Bedrock-enabled task role.

### 4. Get the service URL

```bash
aws ecs describe-express-gateway-service \
  --service-arn <service-arn-from-step-3> \
  --region $AWS_REGION \
  --query 'service.activeServiceRevision.ingressPaths[0].endpoint' \
  --output text
```

This returns the public HTTPS URL. Share it and the `APP_PASSWORD` with participants.

### Redeploying

Push a new image to ECR with the same `latest` tag, then update the service:

```bash
aws ecs update-express-gateway-service \
  --service-arn <service-arn> \
  --region $AWS_REGION \
  --primary-container '{"image": "'${AWS_ACCOUNT}'.dkr.ecr.'${AWS_REGION}'.amazonaws.com/ask-policy:latest", "containerPort": 8501}'
```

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
