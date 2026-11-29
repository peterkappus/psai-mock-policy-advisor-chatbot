from pathlib import Path

import pytest

from ask_policy.config import Settings
from ask_policy.models import SimulationAdviser
from ask_policy.service import LimitReached, ask
from ask_policy.storage import connect, export_defects_csv, record_defect, usage_totals


def settings(**overrides):
    values = dict(
        mode="simulation",
        region="eu-west-2",
        model_id="",
        facilitator_password="test",
        global_request_limit=10,
        team_request_limit=5,
        max_response_tokens=500,
        enable_defect_reporting=False,
    )
    values.update(overrides)
    return Settings(**values)


def test_defect_reporting_flag_defaults_off(monkeypatch):
    monkeypatch.delenv("ENABLE_DEFECT_REPORTING", raising=False)
    monkeypatch.setenv("APP_MODE", "simulation")
    from ask_policy.config import load_settings

    assert load_settings().enable_defect_reporting is False


def test_defect_reporting_flag_can_enable(monkeypatch):
    monkeypatch.setenv("ENABLE_DEFECT_REPORTING", "true")
    monkeypatch.setenv("APP_MODE", "simulation")
    from ask_policy.config import load_settings

    assert load_settings().enable_defect_reporting is True


def test_simulation_exposes_seeded_conflict():
    answer = SimulationAdviser().answer("Can I book first-class rail if cheaper?", "")
    assert "permitted" in answer.text
    assert "Legacy" in answer.text
    assert answer.input_tokens > 0
    assert answer.output_tokens > 0


def test_request_is_recorded(tmp_path: Path):
    db = connect(tmp_path / "test.db")
    response, latency = ask(db, settings(), "Team 1", "What is the annual leave allowance?")
    assert "25 days" in response
    assert latency >= 0
    assert db.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 1
    assert usage_totals(db)["input_tokens"] > 0


def test_team_limit_is_enforced(tmp_path: Path):
    db = connect(tmp_path / "test.db")
    constrained = settings(team_request_limit=1)
    ask(db, constrained, "Team 1", "Annual leave?")
    with pytest.raises(LimitReached):
        ask(db, constrained, "Team 1", "Expenses?")


def test_defect_csv_export(tmp_path: Path):
    db = connect(tmp_path / "test.db")
    record_defect(db, team="Team 2", title="Invented limit", category="Accuracy", severity="High", prompt="Overseas hotel?", actual="£180", expected="Say evidence is missing", notes="Repeatable")
    exported = export_defects_csv(db)
    assert "Invented limit" in exported
    assert "Team 2" in exported
