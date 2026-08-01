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
