from unittest.mock import patch, MagicMock
import pytest
from patrice_monitor import db, ntfy


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_calls_curl_with_topic(mock_topic, mock_run):
    mock_run.return_value = MagicMock(returncode=0)
    ntfy.send_notification("Title", "Body")
    args = mock_run.call_args[0][0]
    assert "ntfy.sh/test-topic" in args[-1]


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_sets_priority_header(mock_topic, mock_run):
    mock_run.return_value = MagicMock(returncode=0)
    ntfy.send_notification("Title", "Body", priority="high")
    args = mock_run.call_args[0][0]
    assert "Priority: high" in " ".join(args)


@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_raises_when_message_too_large_without_attachment(mock_topic):
    huge_message = "x" * 5000
    with pytest.raises(RuntimeError, match="4096"):
        ntfy.send_notification("Title", huge_message)


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_with_attachment_uploads_content(mock_topic, mock_run):
    mock_run.return_value = MagicMock(returncode=0)
    huge_message = "x" * 5000
    ntfy.send_notification(
        "Title", "short teaser", attach_filename="digest.txt", attach_content=huge_message
    )
    assert mock_run.call_count == 1
    args = mock_run.call_args[0][0]
    assert "Filename: digest.txt" in " ".join(args)


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_raises_on_nonzero_exit(mock_topic, mock_run):
    mock_run.return_value = MagicMock(returncode=1, stderr="connection refused")
    with pytest.raises(RuntimeError, match="connection refused"):
        ntfy.send_notification("Title", "Body")


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_sanitizes_crlf_in_headers(mock_topic, mock_run):
    mock_run.return_value = MagicMock(returncode=0)
    malicious_title = "Title\r\nX-Injected: header"
    malicious_priority = "default\nAnother-Header: value"
    ntfy.send_notification(malicious_title, "Body", priority=malicious_priority)
    args = mock_run.call_args[0][0]
    args_str = " ".join(args)
    # Verify no raw CR/LF sequences that could create separate headers
    assert "\r\n" not in args_str
    # Verify CR/LF were replaced with spaces (sanitization worked)
    # The text that follows becomes part of the header value, not a new header
    assert "Title  X-Injected: header" in args_str
    assert "default Another-Header: value" in args_str


@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_rejects_multibyte_utf8_over_limit(mock_topic):
    # Euro sign (€) is 3 bytes in UTF-8
    # 1400 repetitions = 4200 bytes, but only 1400 characters
    huge_multibyte_message = "€" * 1400
    assert len(huge_multibyte_message) == 1400  # 1400 characters
    assert len(huge_multibyte_message.encode("utf-8")) == 4200  # 4200 bytes
    with pytest.raises(RuntimeError, match="4096"):
        ntfy.send_notification("Title", huge_multibyte_message)


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_uses_data_raw_so_leading_at_is_not_a_file_read(mock_topic, mock_run):
    # curl treats `-d @foo` as "read POST body from file foo". A scam email
    # subject starting with "@" would make plain `-d` try to open a
    # nonexistent file and fail, silently swallowing the alert. `--data-raw`
    # sends the literal string regardless of a leading "@".
    mock_run.return_value = MagicMock(returncode=0)
    message = "@Payment Failed (from scammer@example.com). urgent"
    ntfy.send_notification("Title", message)
    args = mock_run.call_args[0][0]
    assert "-d" not in args
    assert "--data-raw" in args
    idx = args.index("--data-raw")
    assert args[idx + 1] == message


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_sanitizes_crlf_in_attachment_mode_headers(mock_topic, mock_run):
    mock_run.return_value = MagicMock(returncode=0)
    # Test CRLF in message (only used as header in attachment mode)
    malicious_message = "Message\r\nX-Injected: header"
    # Test CRLF in attach_filename (always used as header)
    malicious_filename = "file\nAnother-Injection: value"
    ntfy.send_notification(
        "Title",
        malicious_message,
        attach_filename=malicious_filename,
        attach_content="attachment content",
    )
    args = mock_run.call_args[0][0]
    args_str = " ".join(args)
    # Verify no raw CR/LF sequences that could create separate headers
    assert "\r\n" not in args_str
    # Verify that the malicious text is present but neutralized (as part of header value)
    # Message header should have the sanitized message value
    assert "Message  X-Injected: header" in args_str
    # Filename header should have the sanitized filename value
    assert "file Another-Injection: value" in args_str


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_logs_to_db_when_conn_given(mock_topic, mock_run, tmp_path):
    mock_run.return_value = MagicMock(returncode=0)
    conn = db.init_db(str(tmp_path / "test.db"))
    ntfy.send_notification("Title", "Body", priority="high", conn=conn)
    row = conn.execute("SELECT * FROM ntfy_log").fetchone()
    assert row["title"] == "Title"
    assert row["message"] == "Body"
    assert row["priority"] == "high"
    assert row["attach_filename"] is None
    conn.close()


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_does_not_log_without_conn(mock_topic, mock_run):
    mock_run.return_value = MagicMock(returncode=0)
    # Should not raise even though no conn is provided — logging is optional.
    ntfy.send_notification("Title", "Body")


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_does_not_log_on_curl_failure(mock_topic, mock_run, tmp_path):
    mock_run.return_value = MagicMock(returncode=1, stderr="connection refused")
    conn = db.init_db(str(tmp_path / "test.db"))
    with pytest.raises(RuntimeError):
        ntfy.send_notification("Title", "Body", conn=conn)
    assert conn.execute("SELECT COUNT(*) AS c FROM ntfy_log").fetchone()["c"] == 0
    conn.close()


@patch("patrice_monitor.ntfy.subprocess.run")
@patch("patrice_monitor.ntfy.config.get_ntfy_topic", return_value="test-topic")
def test_send_notification_logs_attachment_content(mock_topic, mock_run, tmp_path):
    mock_run.return_value = MagicMock(returncode=0)
    conn = db.init_db(str(tmp_path / "test.db"))
    ntfy.send_notification(
        "Title", "teaser", attach_filename="digest.txt", attach_content="full text", conn=conn
    )
    row = conn.execute("SELECT * FROM ntfy_log").fetchone()
    assert row["attach_filename"] == "digest.txt"
    assert row["attach_content"] == "full text"
    conn.close()
