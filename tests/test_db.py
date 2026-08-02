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


def _flag(conn, category="important_mail", sender="doc@clinic.com",
          subject="Test results available", email_id="e1"):
    return db.add_flagged_item(
        conn,
        email_id=email_id,
        timestamp="2026-08-01T12:00:00Z",
        category=category,
        sender=sender,
        subject=subject,
        excerpt="excerpt text",
        reasoning="reasoning text",
    )


def test_add_flagged_item_returns_row_id(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    row_id = _flag(conn)
    assert isinstance(row_id, int) and row_id > 0
    conn.close()


def test_get_undelivered_important_mail_excludes_other_categories(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    _flag(conn, category="important_mail", email_id="e1")
    _flag(conn, category="scam_phishing", email_id="e2")
    items = db.get_undelivered_important_mail(conn)
    assert len(items) == 1
    assert items[0]["email_id"] == "e1"
    conn.close()


def test_mark_digest_delivered_excludes_from_future_queries(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    row_id = _flag(conn, category="important_mail", email_id="e1")
    db.mark_digest_delivered(conn, [row_id], "2026-08-02T08:00:00Z")
    assert db.get_undelivered_important_mail(conn) == []
    conn.close()


def test_get_urgent_items_since_filters_by_category_and_time(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    conn.execute(
        "INSERT INTO flagged_items "
        "(email_id, timestamp, category, sender, subject, excerpt, reasoning) "
        "VALUES ('e1', '2026-07-30T00:00:00Z', 'scam_phishing', 's', 'subj', 'x', 'r')"
    )
    conn.execute(
        "INSERT INTO flagged_items "
        "(email_id, timestamp, category, sender, subject, excerpt, reasoning) "
        "VALUES ('e2', '2026-08-01T12:00:00Z', 'scam_phishing', 's', 'subj', 'x', 'r')"
    )
    conn.execute(
        "INSERT INTO flagged_items "
        "(email_id, timestamp, category, sender, subject, excerpt, reasoning) "
        "VALUES ('e3', '2026-08-01T12:00:00Z', 'important_mail', 's', 'subj', 'x', 'r')"
    )
    conn.commit()
    items = db.get_urgent_items_since(conn, "2026-08-01T00:00:00Z")
    assert [row["email_id"] for row in items] == ["e2"]
    conn.close()


def test_merchant_seen_before(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    assert db.merchant_seen_before(conn, "shop@newstore.com") is False
    _flag(conn, category="unusual_purchase", sender="shop@newstore.com", email_id="e1")
    assert db.merchant_seen_before(conn, "shop@newstore.com") is True
    conn.close()


def test_upsert_invite_first_sighting_is_kept_on_conflict(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.upsert_invite(
        conn, event_id="evt1", summary="Mom Doctor Appt", sender="ginny@christiansons.net",
        start_time="2026-08-03T13:15:00Z", first_seen_at="2026-07-30T18:51:00Z",
    )
    db.upsert_invite(
        conn, event_id="evt1", summary="Mom Doctor Appt", sender="ginny@christiansons.net",
        start_time="2026-08-03T13:15:00Z", first_seen_at="2026-08-01T00:00:00Z",
    )
    row = conn.execute(
        "SELECT first_seen_at FROM invite_rsvp_tracking WHERE event_id = 'evt1'"
    ).fetchone()
    assert row["first_seen_at"] == "2026-07-30T18:51:00Z"
    conn.close()


def test_get_unflagged_stale_invites(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.upsert_invite(
        conn, event_id="evt-stale", summary="s", sender="ginny@christiansons.net",
        start_time="2026-08-03T13:15:00Z", first_seen_at="2026-07-28T00:00:00Z",
    )
    db.upsert_invite(
        conn, event_id="evt-fresh", summary="s", sender="ginny@christiansons.net",
        start_time="2026-08-03T13:15:00Z", first_seen_at="2026-08-01T00:00:00Z",
    )
    stale = db.get_unflagged_stale_invites(conn, cutoff="2026-07-30T00:00:00Z")
    assert [row["event_id"] for row in stale] == ["evt-stale"]
    conn.close()


def test_clear_invite_tracking_removes_from_stale_query(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.upsert_invite(
        conn, event_id="evt-answered", summary="s", sender="ginny@christiansons.net",
        start_time="2026-08-03T13:15:00Z", first_seen_at="2026-07-28T00:00:00Z",
    )
    stale_before = db.get_unflagged_stale_invites(conn, cutoff="2026-07-30T00:00:00Z")
    assert [row["event_id"] for row in stale_before] == ["evt-answered"]

    db.clear_invite_tracking(conn, "evt-answered")

    stale_after = db.get_unflagged_stale_invites(conn, cutoff="2026-07-30T00:00:00Z")
    assert stale_after == []
    conn.close()


def test_mark_invite_flagged_excludes_from_future_queries(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.upsert_invite(
        conn, event_id="evt1", summary="s", sender="ginny@christiansons.net",
        start_time="2026-08-03T13:15:00Z", first_seen_at="2026-07-28T00:00:00Z",
    )
    db.mark_invite_flagged(conn, "evt1", "2026-08-01T00:00:00Z")
    assert db.get_unflagged_stale_invites(conn, cutoff="2026-07-30T00:00:00Z") == []
    conn.close()


def test_consecutive_failures_counts_from_most_recent(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.record_run(conn, "urgent", "2026-08-01T09:00:00Z", "success")
    db.record_run(conn, "urgent", "2026-08-01T10:00:00Z", "failure", error="timeout")
    db.record_run(conn, "urgent", "2026-08-01T11:00:00Z", "failure", error="timeout")
    assert db.consecutive_failures(conn, "urgent") == 2
    conn.close()


def test_consecutive_failures_resets_after_success(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.record_run(conn, "urgent", "2026-08-01T09:00:00Z", "failure", error="x")
    db.record_run(conn, "urgent", "2026-08-01T10:00:00Z", "success")
    assert db.consecutive_failures(conn, "urgent") == 0
    conn.close()


def test_init_db_adds_run_log_metrics_columns_to_existing_db(tmp_path):
    path = str(tmp_path / "test.db")
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE run_log (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "job TEXT NOT NULL, run_at TEXT NOT NULL, "
        "status TEXT NOT NULL, error TEXT)"
    )
    conn.commit()
    conn.close()

    conn = db.init_db(path)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(run_log)")}
    assert {
        "cost_usd", "duration_ms", "num_turns", "permission_denials",
        "is_error", "stop_reason", "result_summary",
    } <= columns
    conn.close()


def test_init_db_is_idempotent_on_run_log_migration(tmp_path):
    path = str(tmp_path / "test.db")
    db.init_db(path).close()
    conn = db.init_db(path)  # should not error re-adding existing columns
    db.record_run(conn, "urgent", "2026-08-01T09:00:00Z", "success")
    assert db.consecutive_failures(conn, "urgent") == 0
    conn.close()


def test_record_run_metrics_updates_most_recent_row(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.record_run(conn, "urgent", "2026-08-01T09:00:00Z", "success")
    db.record_run(conn, "urgent", "2026-08-01T12:00:00Z", "success")
    db.record_run_metrics(
        conn, "urgent",
        cost_usd=0.42, duration_ms=15000, num_turns=6,
        permission_denials=0, is_error=False,
        stop_reason="end_turn", result_summary="done",
    )
    rows = conn.execute(
        "SELECT run_at, cost_usd, duration_ms, num_turns, permission_denials, "
        "is_error, stop_reason, result_summary FROM run_log "
        "WHERE job = 'urgent' ORDER BY id"
    ).fetchall()
    assert rows[0]["cost_usd"] is None  # older row untouched
    assert rows[1]["run_at"] == "2026-08-01T12:00:00Z"
    assert rows[1]["cost_usd"] == 0.42
    assert rows[1]["duration_ms"] == 15000
    assert rows[1]["num_turns"] == 6
    assert rows[1]["permission_denials"] == 0
    assert rows[1]["is_error"] == 0
    assert rows[1]["stop_reason"] == "end_turn"
    assert rows[1]["result_summary"] == "done"
    conn.close()


def test_record_run_metrics_no_op_when_no_row_for_job(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.record_run_metrics(conn, "urgent", cost_usd=0.42)  # should not raise
    assert conn.execute("SELECT COUNT(*) AS c FROM run_log").fetchone()["c"] == 0
    conn.close()


def test_record_run_metrics_respects_since_cutoff(tmp_path):
    conn = db.init_db(str(tmp_path / "test.db"))
    db.record_run(conn, "urgent", "2026-08-01T09:00:00Z", "success")
    db.record_run_metrics(
        conn, "urgent", since="2026-08-01T10:00:00Z", cost_usd=0.42,
    )
    row = conn.execute(
        "SELECT cost_usd FROM run_log WHERE job = 'urgent' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert row["cost_usd"] is None
    conn.close()
