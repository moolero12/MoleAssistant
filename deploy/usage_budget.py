"""Persist provider quotas and text-free daily usage across service restarts."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final, Literal

Provider = Literal["groq", "openclaw", "web_search"]
DEFAULT_LIMITS: Final[dict[Provider, int]] = {
    "groq": 60,
    "openclaw": 40,
    "web_search": 30,
}


class BudgetExhausted(Exception):
    """The provider was not contacted because its allowance was exhausted."""


class UsageBudget:
    def __init__(self, path: Path, limits: dict[Provider, int]) -> None:
        self.path = path
        self.limits = limits

    @classmethod
    def from_environment(cls) -> "UsageBudget":
        default = (
            Path(os.getenv("STATE_DIRECTORY", "/var/lib/mole-api")) / "usage.sqlite3"
        )
        limits = {
            key: int(os.getenv(f"MOLE_DAILY_{key.upper()}_CALLS", str(limit)))
            for key, limit in DEFAULT_LIMITS.items()
        }
        if any(not 0 <= limit <= 10_000 for limit in limits.values()):
            raise ValueError("Invalid daily provider quota")
        return cls(Path(os.getenv("MOLE_USAGE_DB", str(default))), limits)

    @contextmanager
    def _connection(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_usage (
                    day TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    blocked INTEGER NOT NULL DEFAULT 0,
                    responses INTEGER NOT NULL DEFAULT 0,
                    failures INTEGER NOT NULL DEFAULT 0,
                    token_reports INTEGER NOT NULL DEFAULT 0,
                    tokens INTEGER NOT NULL DEFAULT 0,
                    elapsed_ms INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (day, provider)
                )
                """
            )
            yield connection

    def reserve(self, provider: Provider) -> str:
        now = datetime.now(UTC).date()
        day = now.isoformat()
        with self._connection() as connection:
            connection.execute(
                "DELETE FROM daily_usage WHERE day < ?",
                ((now - timedelta(days=29)).isoformat(),),
            )
            connection.execute(
                "INSERT OR IGNORE INTO daily_usage (day, provider) VALUES (?, ?)",
                (day, provider),
            )
            # The conditional update is atomic across threads and processes.
            reserved = connection.execute(
                """UPDATE daily_usage SET attempts = attempts + 1
                   WHERE day = ? AND provider = ? AND attempts < ?""",
                (day, provider, self.limits[provider]),
            ).rowcount
            if not reserved:
                connection.execute(
                    """UPDATE daily_usage SET blocked = blocked + 1
                       WHERE day = ? AND provider = ?""",
                    (day, provider),
                )
        if not reserved:
            raise BudgetExhausted
        return day

    def finish(
        self,
        day: str,
        provider: Provider,
        *,
        ok: bool,
        elapsed_ms: int,
        tokens: int | None,
    ) -> None:
        with self._connection() as connection:
            connection.execute(
                """UPDATE daily_usage SET responses = responses + ?, failures = failures + ?,
                       elapsed_ms = elapsed_ms + ?, token_reports = token_reports + ?,
                       tokens = tokens + ?
                   WHERE day = ? AND provider = ?""",
                (
                    ok,
                    not ok,
                    elapsed_ms,
                    tokens is not None,
                    tokens or 0,
                    day,
                    provider,
                ),
            )

    def today(self) -> dict:
        day = datetime.now(UTC).date().isoformat()
        with self._connection() as connection:
            found = {
                row["provider"]: dict(row)
                for row in connection.execute(
                    "SELECT * FROM daily_usage WHERE day = ?", (day,)
                )
            }
        providers = []
        for provider, limit in self.limits.items():
            row = found.get(provider, {})
            completed = row.get("responses", 0) + row.get("failures", 0)
            providers.append(
                {
                    "provider": provider,
                    "daily_limit": limit,
                    "attempts": row.get("attempts", 0),
                    "blocked": row.get("blocked", 0),
                    "responses": row.get("responses", 0),
                    "failures": row.get("failures", 0),
                    "unresolved": row.get("attempts", 0) - completed,
                    "token_reports": row.get("token_reports", 0),
                    "reported_tokens": row.get("tokens")
                    if row.get("token_reports")
                    else None,
                    "mean_latency_ms": round(row["elapsed_ms"] / completed)
                    if completed
                    else None,
                }
            )
        return {"utc_date": day, "providers": providers}


def total_tokens(result: dict) -> int | None:
    usage = result.get("usage")
    if not isinstance(usage, dict):
        return None
    total = usage.get("total_tokens")
    return total if type(total) is int and 0 <= total <= 10_000_000 else None


if __name__ == "__main__":
    print(json.dumps(UsageBudget.from_environment().today(), indent=2))
