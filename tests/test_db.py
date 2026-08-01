import sqlite3
from patrice_monitor import db


def test_init_db_creates_all_tables(tmp_path):
    path = str(tmp_path / "test.db")
    conn = db.init_db(path)
    tables = {
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    assert {
        "processed_emails",
        "flagged_items",
        "invite_rsvp_tracking",
        "run_log",
    }.issubset(tables)
    conn.close()


def test_init_db_is_idempotent(tmp_path):
    path = str(tmp_path / "test.db")
    db.init_db(path).close()
    conn = db.init_db(path)  # should not raise on second call
    conn.close()


def test_init_db_returns_row_factory_connection(tmp_path):
    path = str(tmp_path / "test.db")
    conn = db.init_db(path)
    assert conn.row_factory is sqlite3.Row
    conn.close()


def test_is_processed_false_for_unseen_email(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    assert db.is_processed(conn, "email-123") is False
    conn.close()


def test_mark_processed_then_is_processed_true(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.mark_processed(conn, "email-123", "2026-08-01T12:00:00Z")
    assert db.is_processed(conn, "email-123") is True
    conn.close()


def test_mark_processed_twice_does_not_raise(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.mark_processed(conn, "email-123", "2026-08-01T12:00:00Z")
    db.mark_processed(conn, "email-123", "2026-08-01T12:00:00Z")  # no raise
    conn.close()
