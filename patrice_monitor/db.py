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
"""


def init_db(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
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
