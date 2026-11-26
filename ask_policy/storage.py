from pathlib import Path
import csv
import io
import sqlite3
from typing import Dict, List, Optional


DB_PATH = Path(__file__).resolve().parent.parent / "data" / "workshop.db"


def connect(path: Optional[Path] = None) -> sqlite3.Connection:
    target = path or DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(target), check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            team TEXT NOT NULL,
            prompt TEXT NOT NULL,
            response TEXT NOT NULL,
            mode TEXT NOT NULL,
            latency_ms INTEGER NOT NULL,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            estimated_cost_usd REAL NOT NULL DEFAULT 0,
            error TEXT
        );
        CREATE TABLE IF NOT EXISTS defects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            team TEXT NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            severity TEXT NOT NULL,
            prompt TEXT NOT NULL,
            actual TEXT NOT NULL,
            expected TEXT NOT NULL,
            notes TEXT NOT NULL
        );
        """
    )
    existing_columns = {row[1] for row in connection.execute("PRAGMA table_info(requests)")}
    migrations = {
        "input_tokens": "ALTER TABLE requests ADD COLUMN input_tokens INTEGER NOT NULL DEFAULT 0",
        "output_tokens": "ALTER TABLE requests ADD COLUMN output_tokens INTEGER NOT NULL DEFAULT 0",
        "estimated_cost_usd": "ALTER TABLE requests ADD COLUMN estimated_cost_usd REAL NOT NULL DEFAULT 0",
    }
    for column, statement in migrations.items():
        if column not in existing_columns:
            connection.execute(statement)
    connection.commit()
    return connection


def request_counts(connection: sqlite3.Connection, team: str) -> Dict[str, int]:
    global_count = connection.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
    team_count = connection.execute(
        "SELECT COUNT(*) FROM requests WHERE team = ?", (team,)
    ).fetchone()[0]
    return {"global": global_count, "team": team_count}


def record_request(connection: sqlite3.Connection, **values: object) -> None:
    connection.execute(
        """INSERT INTO requests(
               team, prompt, response, mode, latency_ms,
               input_tokens, output_tokens, estimated_cost_usd, error
           ) VALUES (
               :team, :prompt, :response, :mode, :latency_ms,
               :input_tokens, :output_tokens, :estimated_cost_usd, :error
           )""",
        values,
    )
    connection.commit()


def usage_totals(connection: sqlite3.Connection) -> Dict[str, object]:
    row = connection.execute(
        """SELECT
               COALESCE(SUM(input_tokens), 0),
               COALESCE(SUM(output_tokens), 0),
               COALESCE(SUM(estimated_cost_usd), 0)
           FROM requests WHERE error IS NULL"""
    ).fetchone()
    return {"input_tokens": int(row[0]), "output_tokens": int(row[1]), "cost_usd": float(row[2])}


def record_defect(connection: sqlite3.Connection, **values: str) -> None:
    connection.execute(
        """INSERT INTO defects(team, title, category, severity, prompt, actual, expected, notes)
           VALUES (:team, :title, :category, :severity, :prompt, :actual, :expected, :notes)""",
        values,
    )
    connection.commit()


def list_defects(connection: sqlite3.Connection, team: Optional[str] = None) -> List[Dict[str, object]]:
    if team:
        rows = connection.execute(
            "SELECT * FROM defects WHERE team = ? ORDER BY id DESC", (team,)
        ).fetchall()
    else:
        rows = connection.execute("SELECT * FROM defects ORDER BY id DESC").fetchall()
    return [dict(row) for row in rows]


def export_defects_csv(connection: sqlite3.Connection) -> str:
    rows = list_defects(connection)
    output = io.StringIO()
    fields = ["id", "created_at", "team", "title", "category", "severity", "prompt", "actual", "expected", "notes"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()
