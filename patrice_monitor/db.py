import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS processed_emails (
    email_id TEXT PRIMARY KEY,
    processed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS flagged_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email_id TEXT,
    timestamp TEXT NOT NULL,
    category TEXT NOT NULL CHECK (
        category IN ('scam_phishing', 'unusual_purchase', 'important_mail')
    ),
    sender TEXT NOT NULL,
    subject TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    reasoning TEXT NOT NULL,
    digest_included_at TEXT
);

CREATE TABLE IF NOT EXISTS invite_rsvp_tracking (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT UNIQUE NOT NULL,
    summary TEXT NOT NULL,
    sender TEXT NOT NULL,
    start_time TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    flagged_at TEXT
);

CREATE TABLE IF NOT EXISTS run_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job TEXT NOT NULL,
    run_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('success', 'failure')),
    error TEXT
);

CREATE TABLE IF NOT EXISTS ntfy_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sent_at TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    priority TEXT NOT NULL,
    attach_filename TEXT,
    attach_content TEXT
);
"""

# Columns added after the initial release. `init_db` adds any that are
# missing from an existing database file, since CREATE TABLE IF NOT
# EXISTS won't alter a table that already exists.
RUN_LOG_ADDED_COLUMNS = {
    "cost_usd": "REAL",
    "duration_ms": "INTEGER",
    "num_turns": "INTEGER",
    "permission_denials": "INTEGER",
    "is_error": "INTEGER",
    "stop_reason": "TEXT",
    "result_summary": "TEXT",
}


def init_db(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(run_log)")}
    for column, sql_type in RUN_LOG_ADDED_COLUMNS.items():
        if column not in existing:
            conn.execute(f"ALTER TABLE run_log ADD COLUMN {column} {sql_type}")
    conn.commit()
    return conn


def is_processed(conn: sqlite3.Connection, email_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM processed_emails WHERE email_id = ?", (email_id,)
    ).fetchone()
    return row is not None


def mark_processed(conn: sqlite3.Connection, email_id: str, processed_at: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO processed_emails (email_id, processed_at) "
        "VALUES (?, ?)",
        (email_id, processed_at),
    )
    conn.commit()


def add_flagged_item(
    conn: sqlite3.Connection,
    *,
    email_id: str,
    timestamp: str,
    category: str,
    sender: str,
    subject: str,
    excerpt: str,
    reasoning: str,
) -> int:
    cur = conn.execute(
        "INSERT INTO flagged_items "
        "(email_id, timestamp, category, sender, subject, excerpt, reasoning) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (email_id, timestamp, category, sender, subject, excerpt, reasoning),
    )
    conn.commit()
    return cur.lastrowid


def get_undelivered_important_mail(conn: sqlite3.Connection):
    return conn.execute(
        "SELECT * FROM flagged_items "
        "WHERE category = 'important_mail' AND digest_included_at IS NULL "
        "ORDER BY timestamp"
    ).fetchall()


def mark_digest_delivered(conn: sqlite3.Connection, item_ids, delivered_at: str) -> None:
    conn.executemany(
        "UPDATE flagged_items SET digest_included_at = ? WHERE id = ?",
        [(delivered_at, item_id) for item_id in item_ids],
    )
    conn.commit()


def get_urgent_items_since(conn: sqlite3.Connection, since: str):
    return conn.execute(
        "SELECT * FROM flagged_items "
        "WHERE category IN ('scam_phishing', 'unusual_purchase') "
        "AND timestamp >= ? ORDER BY timestamp",
        (since,),
    ).fetchall()


def merchant_seen_before(conn: sqlite3.Connection, sender: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM flagged_items "
        "WHERE category = 'unusual_purchase' AND sender = ? LIMIT 1",
        (sender,),
    ).fetchone()
    return row is not None


def upsert_invite(
    conn: sqlite3.Connection,
    *,
    event_id: str,
    summary: str,
    sender: str,
    start_time: str,
    first_seen_at: str,
) -> None:
    conn.execute(
        "INSERT INTO invite_rsvp_tracking "
        "(event_id, summary, sender, start_time, first_seen_at) "
        "VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(event_id) DO NOTHING",
        (event_id, summary, sender, start_time, first_seen_at),
    )
    conn.commit()


def get_unflagged_stale_invites(conn: sqlite3.Connection, cutoff: str):
    return conn.execute(
        "SELECT * FROM invite_rsvp_tracking "
        "WHERE flagged_at IS NULL AND first_seen_at <= ? "
        "ORDER BY first_seen_at",
        (cutoff,),
    ).fetchall()


def clear_invite_tracking(conn: sqlite3.Connection, event_id: str) -> None:
    conn.execute(
        "DELETE FROM invite_rsvp_tracking WHERE event_id = ?", (event_id,)
    )
    conn.commit()


def mark_invite_flagged(conn: sqlite3.Connection, event_id: str, flagged_at: str) -> None:
    conn.execute(
        "UPDATE invite_rsvp_tracking SET flagged_at = ? WHERE event_id = ?",
        (flagged_at, event_id),
    )
    conn.commit()


def record_ntfy_send(
    conn: sqlite3.Connection,
    *,
    sent_at: str,
    title: str,
    message: str,
    priority: str,
    attach_filename: str | None = None,
    attach_content: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO ntfy_log "
        "(sent_at, title, message, priority, attach_filename, attach_content) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (sent_at, title, message, priority, attach_filename, attach_content),
    )
    conn.commit()


def record_run(
    conn: sqlite3.Connection, job: str, run_at: str, status: str, error: str | None = None
) -> None:
    conn.execute(
        "INSERT INTO run_log (job, run_at, status, error) VALUES (?, ?, ?, ?)",
        (job, run_at, status, error),
    )
    conn.commit()


def record_run_metrics(
    conn: sqlite3.Connection,
    job: str,
    *,
    since: str | None = None,
    cost_usd: float | None = None,
    duration_ms: int | None = None,
    num_turns: int | None = None,
    permission_denials: int | None = None,
    is_error: bool | None = None,
    stop_reason: str | None = None,
    result_summary: str | None = None,
) -> None:
    """Attach post-run metrics (only known after `claude -p` exits) to the
    most recent run_log row for this job — the row the agent's own
    `record-run` call already inserted during the run itself.

    `since` bounds how recent that row must be (ISO timestamp). Without
    it, a run that exits 0 without ever reaching its own `record-run`
    call (e.g. it got stuck mid-task waiting on a tool-permission prompt)
    would silently attach its metrics to the *previous* run's row instead
    — `since` makes that a no-op rather than mislabeling stale data.
    """
    query = "SELECT id FROM run_log WHERE job = ?"
    params = [job]
    if since is not None:
        query += " AND run_at >= ?"
        params.append(since)
    query += " ORDER BY id DESC LIMIT 1"
    row = conn.execute(query, params).fetchone()
    if row is None:
        return
    conn.execute(
        "UPDATE run_log SET cost_usd = ?, duration_ms = ?, num_turns = ?, "
        "permission_denials = ?, is_error = ?, stop_reason = ?, result_summary = ? "
        "WHERE id = ?",
        (
            cost_usd,
            duration_ms,
            num_turns,
            permission_denials,
            None if is_error is None else int(is_error),
            stop_reason,
            result_summary,
            row["id"],
        ),
    )
    conn.commit()


def consecutive_failures(conn: sqlite3.Connection, job: str) -> int:
    rows = conn.execute(
        "SELECT status FROM run_log WHERE job = ? ORDER BY id DESC", (job,)
    ).fetchall()
    count = 0
    for row in rows:
        if row["status"] == "failure":
            count += 1
        else:
            break
    return count
