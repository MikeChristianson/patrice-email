import datetime
import subprocess

from patrice_monitor import config, db

MAX_INLINE_BYTES = 4096


def _sanitize_header_value(value: str) -> str:
    """Remove CR/LF characters from header values to prevent header injection."""
    return value.replace("\r", " ").replace("\n", " ")


def send_notification(
    title: str,
    message: str,
    *,
    priority: str = "default",
    attach_filename: str | None = None,
    attach_content: str | None = None,
    conn=None,
) -> None:
    topic = config.get_ntfy_topic()
    url = f"ntfy.sh/{topic}"

    # Sanitize header values to prevent injection
    safe_title = _sanitize_header_value(title)
    safe_message = _sanitize_header_value(message)
    safe_priority = _sanitize_header_value(priority)

    if attach_content is not None:
        if attach_filename is None:
            raise ValueError("attach_filename is required when attach_content is set")
        safe_attach_filename = _sanitize_header_value(attach_filename)
        result = subprocess.run(
            [
                "curl", "-s", "-S",
                "-T", "-",
                "-H", f"Filename: {safe_attach_filename}",
                "-H", f"Title: {safe_title}",
                "-H", f"Priority: {safe_priority}",
                "-H", f"Message: {safe_message}",
                url,
            ],
            input=attach_content,
            capture_output=True,
            text=True,
        )
    else:
        if len(message.encode("utf-8")) >= MAX_INLINE_BYTES:
            raise RuntimeError(
                f"Message body is >= {MAX_INLINE_BYTES} bytes; pass "
                "attach_content/attach_filename instead of sending inline."
            )
        result = subprocess.run(
            [
                "curl", "-s", "-S",
                "--data-raw", message,
                "-H", f"Title: {safe_title}",
                "-H", f"Priority: {safe_priority}",
                url,
            ],
            capture_output=True,
            text=True,
        )

    if result.returncode != 0:
        raise RuntimeError(f"ntfy publish failed: {result.stderr}")

    if conn is not None:
        db.record_ntfy_send(
            conn,
            sent_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            title=title,
            message=message,
            priority=priority,
            attach_filename=attach_filename,
            attach_content=attach_content,
        )
