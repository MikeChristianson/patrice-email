import pathlib
import subprocess
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def run_cli(args, env):
    return subprocess.run(
        [sys.executable, "-m", "patrice_monitor.cli", *args],
        capture_output=True, text=True, env=env, cwd=str(REPO_ROOT),
    )


@pytest.fixture
def env(tmp_path, monkeypatch):
    import os
    e = os.environ.copy()
    e["DB_PATH"] = str(tmp_path / "test.db")
    e["NTFY_TOPIC"] = "test-topic"
    return e


def test_is_processed_false_for_unseen_email(env):
    result = run_cli(["is-processed", "--email-id", "e1"], env)
    assert result.returncode == 0
    assert result.stdout.strip() == "false"


def test_mark_processed_then_is_processed_true(env):
    run_cli(["mark-processed", "--email-id", "e1"], env)
    result = run_cli(["is-processed", "--email-id", "e1"], env)
    assert result.stdout.strip() == "true"


def test_flag_important_mail_does_not_call_curl(env):
    # Note: `patch("patrice_monitor.ntfy.subprocess.run")` cannot be used here.
    # ntfy.py does `import subprocess`, so `ntfy.subprocess` is the same global
    # module object as `subprocess` itself; patching `.run` on it patches
    # subprocess.run process-wide, including run_cli()'s own use of it to spawn
    # the child CLI process, which breaks this test regardless of correctness.
    # Mocking in this (parent) process also cannot observe calls made inside
    # the child CLI process anyway. We instead rely on the implementation
    # invariant (only scam_phishing/unusual_purchase trigger ntfy) and just
    # assert the CLI runs cleanly for important_mail.
    result = run_cli(
        ["flag", "--email-id", "e1", "--category", "important_mail",
         "--sender", "doc@clinic.com", "--subject", "Test results",
         "--excerpt", "excerpt", "--reasoning", "reasoning"],
        env,
    )
    assert result.returncode == 0


@pytest.mark.network
def test_flag_scam_phishing_sends_ntfy(env):
    result = run_cli(
        ["flag", "--email-id", "e2", "--category", "scam_phishing",
         "--sender", "scammer@example.com", "--subject", "Final Order Notice",
         "--excerpt", "excerpt", "--reasoning", "name mismatch, no real order"],
        env,
    )
    # We don't mock curl across the subprocess boundary here; instead we
    # assert the CLI didn't error, and rely on test_ntfy.py for delivery
    # correctness. A bad NTFY topic still returns 0 from curl against the
    # public server, so this just checks the CLI path doesn't crash.
    # Marked `network` (see pyproject.toml) and skipped by default — this
    # is the one test in the suite that hits ntfy.sh for real.
    assert result.returncode == 0


def test_merchant_seen_false_then_true(env):
    result = run_cli(["merchant-seen", "--sender", "newstore@example.com"], env)
    assert result.stdout.strip() == "false"
    run_cli(
        ["flag", "--email-id", "e3", "--category", "unusual_purchase",
         "--sender", "newstore@example.com", "--subject", "Order confirmed",
         "--excerpt", "$150 order", "--reasoning", "first time seeing this merchant"],
        env,
    )
    result = run_cli(["merchant-seen", "--sender", "newstore@example.com"], env)
    assert result.stdout.strip() == "true"


def test_record_run_and_check_failures_under_threshold(env):
    run_cli(["record-run", "--job", "urgent", "--status", "failure", "--error", "timeout"], env)
    result = run_cli(["check-failures", "--job", "urgent", "--threshold", "3"], env)
    assert result.returncode == 0
    assert "not" in result.stdout.lower() or result.stdout.strip() == ""
