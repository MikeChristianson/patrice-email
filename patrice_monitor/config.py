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
