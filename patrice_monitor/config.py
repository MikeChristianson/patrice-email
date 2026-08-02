import os


def get_ntfy_topic() -> str:
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        raise RuntimeError(
            "NTFY_TOPIC environment variable is not set. "
            "See .env.example for the expected format."
        )
    return topic


def get_db_path() -> str:
    return os.environ.get("DB_PATH", "patrice_monitor.db")


def get_fastmail_account_params() -> str | None:
    """The `u=...&a=...` query-string suffix that routes a Fastmail search
    URL to Mike's logged-in account/session. Optional — if unset, digest
    report links are omitted rather than built broken."""
    return os.environ.get("FASTMAIL_ACCOUNT_PARAMS") or None
