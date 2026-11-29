from dataclasses import dataclass
import os


def _positive_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    return value if value > 0 else default


def _non_negative_float(name: str, default: float = 0.0) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except ValueError:
        return default
    return value if value >= 0 else default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    mode: str
    region: str
    model_id: str
    facilitator_password: str
    global_request_limit: int
    team_request_limit: int
    max_response_tokens: int
    enable_defect_reporting: bool = False
    input_cost_per_million: float = 0.0
    output_cost_per_million: float = 0.0


def load_settings() -> Settings:
    mode = os.getenv("APP_MODE", "simulation").strip().lower()
    if mode not in {"simulation", "bedrock"}:
        mode = "simulation"
    return Settings(
        mode=mode,
        region=os.getenv("BEDROCK_REGION", "eu-west-2").strip(),
        model_id=os.getenv("BEDROCK_MODEL_ID", "").strip(),
        facilitator_password=os.getenv("FACILITATOR_PASSWORD", "change-me"),
        global_request_limit=_positive_int("GLOBAL_REQUEST_LIMIT", 5000),
        team_request_limit=_positive_int("TEAM_REQUEST_LIMIT", 250),
        max_response_tokens=_positive_int("MAX_RESPONSE_TOKENS", 500),
        enable_defect_reporting=_env_bool("ENABLE_DEFECT_REPORTING", False),
        input_cost_per_million=_non_negative_float("BEDROCK_INPUT_USD_PER_MTOK"),
        output_cost_per_million=_non_negative_float("BEDROCK_OUTPUT_USD_PER_MTOK"),
    )
