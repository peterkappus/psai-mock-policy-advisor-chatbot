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

## Before Monday

1. Confirm the exact Bedrock model/inference profile and region.
2. Deploy behind approved authentication and HTTPS; the built-in team selector is not access control.
3. Test from representative corporate devices and networks.
4. Run an eight-team rehearsal and a higher-concurrency load test against the approved endpoint.
5. Export and clear rehearsal findings before the live workshop.
6. Keep simulation mode available as the contingency.
