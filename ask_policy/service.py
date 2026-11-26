import time
from typing import Tuple

from ask_policy.config import Settings
from ask_policy.knowledge import load_policy_context
from ask_policy.models import BedrockAdviser, SimulationAdviser
from ask_policy.storage import record_request, request_counts


class LimitReached(RuntimeError):
    pass


def build_adviser(settings: Settings):
    if settings.mode == "bedrock":
        return BedrockAdviser(settings.region, settings.model_id, settings.max_response_tokens)
    return SimulationAdviser()


def ask(connection, settings: Settings, team: str, question: str) -> Tuple[str, int]:
    counts = request_counts(connection, team)
    if counts["global"] >= settings.global_request_limit:
        raise LimitReached("The workshop-wide request limit has been reached.")
    if counts["team"] >= settings.team_request_limit:
        raise LimitReached(f"{team} has reached its request limit.")

    started = time.perf_counter()
    response = ""
    error = None
    input_tokens = 0
    output_tokens = 0
    estimated_cost_usd = 0.0
    try:
        result = build_adviser(settings).answer(question, load_policy_context())
        response = result.text
        input_tokens = result.input_tokens
        output_tokens = result.output_tokens
        estimated_cost_usd = (
            (input_tokens * settings.input_cost_per_million)
            + (output_tokens * settings.output_cost_per_million)
        ) / 1_000_000
        return response, round((time.perf_counter() - started) * 1000)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        latency = round((time.perf_counter() - started) * 1000)
        record_request(
            connection,
            team=team,
            prompt=question,
            response=response,
            mode=settings.mode,
            latency_ms=latency,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=estimated_cost_usd,
            error=error,
        )
