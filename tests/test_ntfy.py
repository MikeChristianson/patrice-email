from unittest.mock import patch, MagicMock
import pytest
from patrice_monitor import ntfy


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
