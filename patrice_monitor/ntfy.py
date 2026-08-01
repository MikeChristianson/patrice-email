import subprocess

from patrice_monitor import config

MAX_INLINE_BYTES = 4096


def send_notification(
    title: str,
    message: str,
    *,
    priority: str = "default",
    attach_filename: str | None = None,
    attach_content: str | None = None,
) -> None:
    topic = config.get_ntfy_topic()
    url = f"ntfy.sh/{topic}"

    if attach_content is not None:
        if attach_filename is None:
            raise ValueError("attach_filename is required when attach_content is set")
        result = subprocess.run(
            [
                "curl", "-s", "-S",
                "-T", "-",
                "-H", f"Filename: {attach_filename}",
                "-H", f"Title: {title}",
                "-H", f"Priority: {priority}",
                "-H", f"Message: {message}",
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
                "-d", message,
                "-H", f"Title: {title}",
                "-H", f"Priority: {priority}",
                url,
            ],
            capture_output=True,
            text=True,
        )

    if result.returncode != 0:
        raise RuntimeError(f"ntfy publish failed: {result.stderr}")
