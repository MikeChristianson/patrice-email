import os
import pytest
from patrice_monitor import config


def test_get_ntfy_topic_reads_env(monkeypatch):
    monkeypatch.setenv("NTFY_TOPIC", "mike-test-topic")
    assert config.get_ntfy_topic() == "mike-test-topic"


def test_get_ntfy_topic_raises_when_unset(monkeypatch):
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    with pytest.raises(RuntimeError, match="NTFY_TOPIC"):
        config.get_ntfy_topic()


def test_get_db_path_defaults(monkeypatch):
    monkeypatch.delenv("DB_PATH", raising=False)
    assert config.get_db_path() == "patrice_monitor.db"


def test_get_db_path_reads_env(monkeypatch):
    monkeypatch.setenv("DB_PATH", "/tmp/custom.db")
    assert config.get_db_path() == "/tmp/custom.db"
