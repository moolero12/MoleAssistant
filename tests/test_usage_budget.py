from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from deploy.usage_budget import BudgetExhausted, UsageBudget, total_tokens


def test_daily_limit_is_atomic_and_survives_restart(tmp_path: Path) -> None:
    db = tmp_path / "usage.sqlite3"

    def attempt(_: int) -> bool:
        # A separate instance simulates concurrent workers sharing one ledger.
        budget = UsageBudget(db, {"groq": 4, "openclaw": 1})
        try:
            day = budget.reserve("groq")
        except BudgetExhausted:
            return False
        budget.finish(day, "groq", ok=True, elapsed_ms=120, tokens=17)
        return True

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(attempt, range(16))) == 4
    groq, openclaw = UsageBudget(db, {"groq": 4, "openclaw": 1}).today()["providers"]
    assert groq == {
        "provider": "groq",
        "daily_limit": 4,
        "attempts": 4,
        "blocked": 12,
        "responses": 4,
        "failures": 0,
        "unresolved": 0,
        "token_reports": 4,
        "reported_tokens": 68,
        "mean_latency_ms": 120,
    }
    assert openclaw["attempts"] == 0


def test_uncertain_and_failed_calls_still_spend_allowance(tmp_path: Path) -> None:
    budget = UsageBudget(tmp_path / "usage.sqlite3", {"groq": 2})
    day = budget.reserve("groq")
    budget.reserve("groq")
    budget.finish(day, "groq", ok=False, elapsed_ms=50, tokens=None)
    (row,) = budget.today()["providers"]
    assert row["attempts"] == 2
    assert row["failures"] == row["unresolved"] == 1
    assert row["token_reports"] == 0


def test_reported_usage_accepts_only_numeric_counts() -> None:
    assert total_tokens({"usage": {"total_tokens": 143}}) == 143
    assert total_tokens({"usage": {"total_tokens": True}}) is None
    assert total_tokens({"usage": {"total_tokens": "provider payload"}}) is None
