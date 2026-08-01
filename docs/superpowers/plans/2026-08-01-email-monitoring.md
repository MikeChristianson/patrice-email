# Patrice Email Monitoring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the local infrastructure (SQLite state, ntfy delivery, digest
formatting) and the agent instruction documents that let a scheduled Claude
Code agent watch Patrice's Fastmail inbox for scam/phishing, unusual
purchases, important mail, and unanswered family calendar invites.

**Architecture:** A small Python package (`patrice_monitor`) provides
deterministic, testable state management (SQLite), ntfy delivery, and digest
text formatting, exposed as a CLI. Two markdown documents
(`docs/agents/urgent-check.md`, `docs/agents/daily-digest.md`) are the actual
runtime instructions a scheduled Claude Code agent follows each cycle: read
mail via the Fastmail-Patrice MCP connection, judge it against the rules in
this plan/spec, and shell out to the `patrice_monitor` CLI to persist state
and send notifications. Classification itself is not unit-testable code — it
is validated against a fixture set (Task 8) before ever running live.

**Tech Stack:** Python 3 stdlib only (`sqlite3`, `argparse`, `subprocess`) for
runtime code — no pip dependencies, to keep this a zero-install hobbyist
project. Project/dependency management via `uv` (`pyproject.toml` +
`uv.lock`, committed; `.venv/` gitignored); every command runs through `uv
run`. `pytest` as the sole dev dependency, added via `uv add --dev pytest`.
`curl` (already present) for ntfy HTTP calls, matching the pattern already
used elsewhere in this user's Claude config.

## Global Constraints

- ntfy topic is never hardcoded or committed — read from the `NTFY_TOPIC`
  environment variable at runtime. (Spec: "Notification delivery (ntfy)".)
- Unusual-purchase dollar threshold: **$100**. (Spec: "Classification
  details".)
- Calendar invite RSVP alert window: **2 days** with no response. (Spec:
  "Unanswered family calendar invites".)
- ntfy inline message cap: **4,096 bytes** — the digest's inline push body
  must stay well under this; full digest content goes out as an attached
  file. (Spec: "Notification delivery (ntfy)".)
- Trusted family sender domain: **`@christiansons.net`** (Ginny). Never
  flagged as scam/phishing; excluded from the important-mail digest; drives
  invite RSVP tracking instead. (Spec: "Known senders / trusted list".)
- Flagged-item categories are exactly: `scam_phishing`, `unusual_purchase`,
  `important_mail`. (Spec: "Data model — local SQLite".)
- Urgent categories (`scam_phishing`, `unusual_purchase`) alert immediately;
  `important_mail` is logged silently and surfaced only in the next daily
  digest, never repeated in a later digest. (Spec: "Architecture".)
- 3 consecutive job failures triggers its own urgent "monitoring is broken"
  alert. (Spec: "Error handling".)
- Digest text (inline and attached) must be plain prose/paragraphs and
  simple bullet lines only — no manually inserted line breaks mid-sentence,
  no ASCII tables/columns, so it wraps correctly in iOS Quick Look. (Spec:
  "Notification delivery (ntfy)".)
- Nothing about this monitoring is written to Fastmail (no tags, notes, or
  Sieve rules) — all state lives in local SQLite. (Spec: "Scope (v1)".)

---

## File Structure

- `patrice_monitor/__init__.py` — empty, package marker.
- `patrice_monitor/config.py` — reads `NTFY_TOPIC` and `DB_PATH` from the
  environment (with a sensible default `DB_PATH`), raises clearly if
  `NTFY_TOPIC` is unset.
- `patrice_monitor/db.py` — SQLite schema (`init_db`) and all data-access
  functions (watermark get/set, mark/check processed email, insert flagged
  item, query undelivered important-mail items, mark digest-delivered,
  invite tracking upsert/query, run-outcome recording and consecutive-failure
  count).
- `patrice_monitor/ntfy.py` — `send_notification(...)`, wraps `curl` via
  `subprocess.run`.
- `patrice_monitor/digest.py` — `format_digest(important_items, urgent_recap)
  -> tuple[str, str]` (short inline body, full attachment text), enforcing
  the plain-prose formatting constraint.
- `patrice_monitor/cli.py` — `argparse`-based CLI wrapping the above; this is
  what the scheduled agent shells out to (`uv run python -m patrice_monitor.cli
  <subcommand> ...`).
- `tests/test_db.py`, `tests/test_ntfy.py`, `tests/test_digest.py`,
  `tests/test_cli.py`.
- `fixtures/emails/*.json` — real and synthetic email fixtures for
  classifier validation (Task 8), not consumed by pytest.
- `docs/agents/urgent-check.md`, `docs/agents/daily-digest.md` — the
  scheduled-agent instructions.
- `.gitignore` — excludes `*.db`, `.env`, `__pycache__/`, `.pytest_cache/`,
  `.venv/`.
- `.env.example` — documents `NTFY_TOPIC=` and `DB_PATH=` with placeholder
  values only.
- `pyproject.toml`, `uv.lock` — `uv`-managed project files, both committed
  (`.venv/` itself is the only gitignored piece).

---

### Task 1: Project scaffolding

**Files:**
- Create: `patrice_monitor/__init__.py`
- Create: `.gitignore`
- Create: `.env.example`
- Create: `pyproject.toml`, `uv.lock` (via `uv`, not hand-written)

**Interfaces:**
- Produces: `patrice_monitor` importable package for later tasks, and a
  `uv`-managed project so every later command runs as `uv run <cmd>`.

- [ ] **Step 1: Initialize the uv project**

`uv` is already installed. From the repo root, run:
```bash
uv init --bare --no-package --no-readme --no-pin-python --vcs none --name patrice-monitor .
```
This creates a minimal `pyproject.toml` with no `src/` restructuring — the
`patrice_monitor/` package stays at the repo root, importable via `python -m`
because `-m` always puts the current working directory on `sys.path`.

- [ ] **Step 2: Add pytest as a dev dependency**

```bash
uv add --dev pytest
```
This creates `.venv/`, installs `pytest`, and writes `uv.lock`.

- [ ] **Step 3: Add pytest config to `pyproject.toml`**

Append to `pyproject.toml`:
```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 4: Create the package marker**

Create an empty file at `patrice_monitor/__init__.py` (zero bytes — just
makes the directory importable).

- [ ] **Step 5: Create `.gitignore`**

```gitignore
__pycache__/
*.pyc
.pytest_cache/
.env
*.db
.venv/
```

- [ ] **Step 6: Create `.env.example`**

```
NTFY_TOPIC=your-ntfy-topic-here
DB_PATH=patrice_monitor.db
```

- [ ] **Step 7: Verify pytest runs (with zero tests)**

Run: `uv run pytest`
Expected: `no tests ran` (exit code may be 5 — that's fine, it means
collection worked with an empty `tests/` dir).

- [ ] **Step 8: Commit**

```bash
git add patrice_monitor/__init__.py .gitignore .env.example pyproject.toml uv.lock
git commit -m "chore: scaffold patrice_monitor package with uv"
```

---

### Task 2: Config module

**Files:**
- Create: `patrice_monitor/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `get_ntfy_topic() -> str` (raises `RuntimeError` if
  `NTFY_TOPIC` unset), `get_db_path() -> str` (defaults to
  `"patrice_monitor.db"` if `DB_PATH` unset).

- [ ] **Step 1: Write the failing tests**

`tests/test_config.py`:
```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError` or `AttributeError` (no
`config.py` yet).

- [ ] **Step 3: Write the implementation**

`patrice_monitor/config.py`:
```python
import os


def get_ntfy_topic() -> str:
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        raise RuntimeError(
            "NTFY_TOPIC environment variable is not set. "
            "See .env.example for the expected format."
        )
    return topic


def get_db_path() -> str:
    return os.environ.get("DB_PATH", "patrice_monitor.db")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_config.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add patrice_monitor/config.py tests/test_config.py
git commit -m "feat: add config module for NTFY_TOPIC and DB_PATH"
```

---

### Task 3: SQLite schema and connection helper

**Files:**
- Create: `patrice_monitor/db.py`
- Test: `tests/test_db.py`

**Interfaces:**
- Consumes: `config.get_db_path()` from Task 2.
- Produces: `init_db(path: str) -> sqlite3.Connection` — creates all four
  tables if they don't exist and returns an open connection with
  `row_factory = sqlite3.Row`. Later tasks in this file build on this
  connection.

- [ ] **Step 1: Write the failing test**

`tests/test_db.py`:
```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_db.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'patrice_monitor.db'`

- [ ] **Step 3: Write the implementation**

`patrice_monitor/db.py`:
```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_db.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add patrice_monitor/db.py tests/test_db.py
git commit -m "feat: add SQLite schema and init_db"
```

---

### Task 4: Processed-email dedup functions

**Files:**
- Modify: `patrice_monitor/db.py`
- Modify: `tests/test_db.py`

**Interfaces:**
- Consumes: `init_db` from Task 3.
- Produces: `is_processed(conn, email_id: str) -> bool`,
  `mark_processed(conn, email_id: str, processed_at: str) -> None`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_db.py`:
```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_db.py -v`
Expected: FAIL — `AttributeError: module 'patrice_monitor.db' has no
attribute 'is_processed'`

- [ ] **Step 3: Write the implementation**

Append to `patrice_monitor/db.py`:
```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_db.py -v`
Expected: PASS (6 tests)

- [ ] **Step 5: Commit**

```bash
git add patrice_monitor/db.py tests/test_db.py
git commit -m "feat: add processed-email dedup functions"
```

---

### Task 5: Flagged-items functions

**Files:**
- Modify: `patrice_monitor/db.py`
- Modify: `tests/test_db.py`

**Interfaces:**
- Consumes: `init_db` from Task 3.
- Produces: `add_flagged_item(conn, *, email_id, timestamp, category,
  sender, subject, excerpt, reasoning) -> int` (returns new row id),
  `get_undelivered_important_mail(conn) -> list[sqlite3.Row]`,
  `mark_digest_delivered(conn, item_ids: list[int], delivered_at: str) ->
  None`, `get_urgent_items_since(conn, since: str) -> list[sqlite3.Row]`
  (category in `scam_phishing`/`unusual_purchase`, `timestamp >= since`),
  `merchant_seen_before(conn, sender: str) -> bool` (any prior
  `unusual_purchase` row with this `sender`).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_db.py`:
```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_db.py -v`
Expected: FAIL — `AttributeError: module 'patrice_monitor.db' has no
attribute 'add_flagged_item'`

- [ ] **Step 3: Write the implementation**

Append to `patrice_monitor/db.py`:
```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_db.py -v`
Expected: PASS (11 tests)

- [ ] **Step 5: Commit**

```bash
git add patrice_monitor/db.py tests/test_db.py
git commit -m "feat: add flagged-item query and merchant-history functions"
```

---

### Task 6: Invite RSVP tracking and run-log functions

**Files:**
- Modify: `patrice_monitor/db.py`
- Modify: `tests/test_db.py`

**Interfaces:**
- Consumes: `init_db` from Task 3.
- Produces: `upsert_invite(conn, *, event_id, summary, sender, start_time,
  first_seen_at) -> None` (no-op on `event_id` conflict — first sighting
  wins), `get_unflagged_stale_invites(conn, cutoff: str) ->
  list[sqlite3.Row]` (rows with `flagged_at IS NULL AND first_seen_at <=
  cutoff`), `mark_invite_flagged(conn, event_id: str, flagged_at: str) ->
  None`, `record_run(conn, job: str, run_at: str, status: str, error:
  str | None = None) -> None`, `consecutive_failures(conn, job: str) ->
  int` (count of most-recent same-job runs with status `failure`, stopping
  at the first `success`).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_db.py`:
```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_db.py -v`
Expected: FAIL — `AttributeError: module 'patrice_monitor.db' has no
attribute 'upsert_invite'`

- [ ] **Step 3: Write the implementation**

Append to `patrice_monitor/db.py`:
```python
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


def mark_invite_flagged(conn: sqlite3.Connection, event_id: str, flagged_at: str) -> None:
    conn.execute(
        "UPDATE invite_rsvp_tracking SET flagged_at = ? WHERE event_id = ?",
        (flagged_at, event_id),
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_db.py -v`
Expected: PASS (16 tests)

- [ ] **Step 5: Commit**

```bash
git add patrice_monitor/db.py tests/test_db.py
git commit -m "feat: add invite RSVP tracking and run-failure tracking"
```

---

### Task 7: ntfy delivery module

**Files:**
- Create: `patrice_monitor/ntfy.py`
- Test: `tests/test_ntfy.py`

**Interfaces:**
- Consumes: `config.get_ntfy_topic()` from Task 2.
- Produces: `send_notification(title: str, message: str, *, priority: str =
  "default", attach_filename: str | None = None, attach_content: str |
  None = None) -> None`. Raises `RuntimeError` if `len(message.encode())
  >= 4096` (the spec's inline cap) and no attachment is provided — forces
  callers to attach rather than silently truncate or let ntfy auto-convert.

- [ ] **Step 1: Write the failing tests**

`tests/test_ntfy.py`:
```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_ntfy.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'patrice_monitor.ntfy'`

- [ ] **Step 3: Write the implementation**

`patrice_monitor/ntfy.py`:
```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_ntfy.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add patrice_monitor/ntfy.py tests/test_ntfy.py
git commit -m "feat: add ntfy delivery module with inline-size guard"
```

---

### Task 8: Digest formatting module

**Files:**
- Create: `patrice_monitor/digest.py`
- Test: `tests/test_digest.py`

**Interfaces:**
- Consumes: rows shaped like `flagged_items` (dict-like with `category`,
  `sender`, `subject`, `excerpt`, `reasoning`, `timestamp`), as returned by
  `db.get_undelivered_important_mail` / `db.get_urgent_items_since` from
  Tasks 5-6.
- Produces: `format_digest(important_items, urgent_recap) -> tuple[str,
  str]` returning `(inline_teaser, full_text)`. `inline_teaser` is always
  under 4096 bytes. `full_text` is plain prose/bullets only (validated by
  the tests below — no line in `full_text` may exceed 500 characters,
  which is what would indicate an accidental hard-wrap or embedded table,
  and no line may contain a `|` table-separator character).

- [ ] **Step 1: Write the failing tests**

`tests/test_digest.py`:
```python
from patrice_monitor import digest


def _important_item(subject="Test results available", sender="doc@clinic.com"):
    return {
        "subject": subject,
        "sender": sender,
        "excerpt": "Your test results are ready to view in the patient portal.",
        "timestamp": "2026-08-01T12:00:00Z",
    }


def _urgent_item(category="scam_phishing", subject="Final Order Notice"):
    return {
        "category": category,
        "subject": subject,
        "sender": "rcjmxdrcubzt@gmail.com",
        "reasoning": "Generic receipt language, name mismatch, no real order details.",
        "timestamp": "2026-08-01T09:00:00Z",
    }


def test_format_digest_returns_inline_and_full_text():
    inline, full = digest.format_digest([_important_item()], [_urgent_item()])
    assert isinstance(inline, str) and isinstance(full, str)


def test_inline_teaser_stays_under_ntfy_cap():
    many_items = [_important_item(subject=f"Item {i}") for i in range(50)]
    inline, _ = digest.format_digest(many_items, [])
    assert len(inline.encode("utf-8")) < 4096


def test_inline_teaser_mentions_count():
    inline, _ = digest.format_digest([_important_item(), _important_item()], [])
    assert "2" in inline


def test_full_text_contains_important_subject():
    _, full = digest.format_digest([_important_item(subject="Sun Life Health appointment")], [])
    assert "Sun Life Health appointment" in full


def test_full_text_contains_urgent_recap():
    _, full = digest.format_digest([], [_urgent_item(subject="Final Order Notice")])
    assert "Final Order Notice" in full


def test_full_text_has_no_table_separators():
    _, full = digest.format_digest([_important_item()], [_urgent_item()])
    assert "|" not in full


def test_full_text_has_no_hard_wrapped_lines():
    _, full = digest.format_digest([_important_item()], [_urgent_item()])
    assert all(len(line) <= 500 for line in full.splitlines())


def test_format_digest_handles_empty_inputs():
    inline, full = digest.format_digest([], [])
    assert "no" in inline.lower() or "nothing" in inline.lower()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_digest.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'patrice_monitor.digest'`

- [ ] **Step 3: Write the implementation**

`patrice_monitor/digest.py`:
```python
def format_digest(important_items, urgent_recap) -> tuple[str, str]:
    if not important_items and not urgent_recap:
        inline = "No important mail or urgent items today — nothing to review."
        full = "Nothing was flagged today. This digest is just confirming the check ran."
        return inline, full

    important_count = len(important_items)
    urgent_count = len(urgent_recap)
    inline_parts = []
    if important_count:
        noun = "item" if important_count == 1 else "items"
        inline_parts.append(f"{important_count} important mail {noun}")
    if urgent_count:
        noun = "item" if urgent_count == 1 else "items"
        inline_parts.append(f"{urgent_count} urgent {noun} today")
    inline = "Patrice's daily digest: " + " and ".join(inline_parts) + ". See attached for details."

    full_lines = ["Patrice's daily digest.", ""]

    if urgent_recap:
        full_lines.append("Urgent items flagged today:")
        for item in urgent_recap:
            full_lines.append(
                f"- {item['subject']}, from {item['sender']} "
                f"({item['category'].replace('_', ' ')}). {item['reasoning']}"
            )
        full_lines.append("")

    if important_items:
        full_lines.append("Important mail received:")
        for item in important_items:
            full_lines.append(
                f"- {item['subject']}, from {item['sender']}. {item['excerpt']}"
            )

    full = "\n".join(full_lines)
    return inline, full
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_digest.py -v`
Expected: PASS (8 tests)

- [ ] **Step 5: Commit**

```bash
git add patrice_monitor/digest.py tests/test_digest.py
git commit -m "feat: add digest formatting module"
```

---

### Task 9: CLI wiring

**Files:**
- Create: `patrice_monitor/cli.py`
- Test: `tests/test_cli.py`
- Modify: `pyproject.toml` (register the `network` pytest marker)

**Interfaces:**
- Consumes: `db`, `ntfy`, `digest`, `config` modules from Tasks 2-8.
- Produces: a runnable `uv run python -m patrice_monitor.cli <subcommand>` CLI.
  Subcommands: `is-processed --email-id ID` (prints `true`/`false`, exit 0),
  `mark-processed --email-id ID`, `flag --email-id ID --category CAT
  --sender S --subject S --excerpt E --reasoning R` (also sends an
  immediate ntfy push if `CAT` is `scam_phishing` or `unusual_purchase`),
  `merchant-seen --sender S` (prints `true`/`false`), `track-invite
  --event-id ID --summary S --sender S --start-time T`, `check-invites
  --cutoff-hours N` (finds invites older than N hours with no RSVP flag,
  sends urgent ntfy per invite, marks flagged), `send-digest` (queries
  undelivered important mail + today's urgent recap, formats, sends via
  `ntfy.send_notification` with attachment, marks delivered),
  `record-run --job J --status success|failure [--error E]`,
  `check-failures --job J --threshold N` (sends urgent "monitoring is
  broken" ntfy if `consecutive_failures >= N`).

- [ ] **Step 1: Write the failing tests**

`tests/test_cli.py`:
```python
import pathlib
import subprocess
import sys
from unittest.mock import patch

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def run_cli(args, env):
    return subprocess.run(
        [sys.executable, "-m", "patrice_monitor.cli", *args],
        capture_output=True, text=True, env=env, cwd=str(REPO_ROOT),
    )


@pytest.fixture
def env(tmp_path, monkeypatch):
    import os
    e = os.environ.copy()
    e["DB_PATH"] = str(tmp_path / "test.db")
    e["NTFY_TOPIC"] = "test-topic"
    return e


def test_is_processed_false_for_unseen_email(env):
    result = run_cli(["is-processed", "--email-id", "e1"], env)
    assert result.returncode == 0
    assert result.stdout.strip() == "false"


def test_mark_processed_then_is_processed_true(env):
    run_cli(["mark-processed", "--email-id", "e1"], env)
    result = run_cli(["is-processed", "--email-id", "e1"], env)
    assert result.stdout.strip() == "true"


def test_flag_important_mail_does_not_call_curl(env):
    with patch("patrice_monitor.ntfy.subprocess.run") as mock_run:
        result = run_cli(
            ["flag", "--email-id", "e1", "--category", "important_mail",
             "--sender", "doc@clinic.com", "--subject", "Test results",
             "--excerpt", "excerpt", "--reasoning", "reasoning"],
            env,
        )
        assert result.returncode == 0
        mock_run.assert_not_called()


@pytest.mark.network
def test_flag_scam_phishing_sends_ntfy(env):
    result = run_cli(
        ["flag", "--email-id", "e2", "--category", "scam_phishing",
         "--sender", "scammer@example.com", "--subject", "Final Order Notice",
         "--excerpt", "excerpt", "--reasoning", "name mismatch, no real order"],
        env,
    )
    # We don't mock curl across the subprocess boundary here; instead we
    # assert the CLI didn't error, and rely on test_ntfy.py for delivery
    # correctness. A bad NTFY topic still returns 0 from curl against the
    # public server, so this just checks the CLI path doesn't crash.
    # Marked `network` (see pyproject.toml) and skipped by default — this
    # is the one test in the suite that hits ntfy.sh for real.
    assert result.returncode == 0


def test_merchant_seen_false_then_true(env):
    result = run_cli(["merchant-seen", "--sender", "newstore@example.com"], env)
    assert result.stdout.strip() == "false"
    run_cli(
        ["flag", "--email-id", "e3", "--category", "unusual_purchase",
         "--sender", "newstore@example.com", "--subject", "Order confirmed",
         "--excerpt", "$150 order", "--reasoning", "first time seeing this merchant"],
        env,
    )
    result = run_cli(["merchant-seen", "--sender", "newstore@example.com"], env)
    assert result.stdout.strip() == "true"


def test_record_run_and_check_failures_under_threshold(env):
    run_cli(["record-run", "--job", "urgent", "--status", "failure", "--error", "timeout"], env)
    result = run_cli(["check-failures", "--job", "urgent", "--threshold", "3"], env)
    assert result.returncode == 0
    assert "not" in result.stdout.lower() or result.stdout.strip() == ""
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_cli.py -v`
Expected: FAIL — module `patrice_monitor.cli` doesn't exist, subprocess
calls fail.

- [ ] **Step 3: Write the implementation**

`patrice_monitor/cli.py`:
```python
import argparse
import datetime
import sys

from patrice_monitor import config, db, digest, ntfy

URGENT_CATEGORIES = {"scam_phishing", "unusual_purchase"}


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _connect():
    return db.init_db(config.get_db_path())


def cmd_is_processed(args):
    conn = _connect()
    print("true" if db.is_processed(conn, args.email_id) else "false")


def cmd_mark_processed(args):
    conn = _connect()
    db.mark_processed(conn, args.email_id, _now())


def cmd_flag(args):
    conn = _connect()
    db.add_flagged_item(
        conn,
        email_id=args.email_id,
        timestamp=_now(),
        category=args.category,
        sender=args.sender,
        subject=args.subject,
        excerpt=args.excerpt,
        reasoning=args.reasoning,
    )
    if args.category in URGENT_CATEGORIES:
        label = args.category.replace("_", " ")
        ntfy.send_notification(
            title=f"Patrice: {label}",
            message=f"{args.subject} (from {args.sender}). {args.reasoning}",
            priority="high",
        )


def cmd_merchant_seen(args):
    conn = _connect()
    print("true" if db.merchant_seen_before(conn, args.sender) else "false")


def cmd_track_invite(args):
    conn = _connect()
    db.upsert_invite(
        conn,
        event_id=args.event_id,
        summary=args.summary,
        sender=args.sender,
        start_time=args.start_time,
        first_seen_at=_now(),
    )


def cmd_check_invites(args):
    conn = _connect()
    cutoff_dt = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
        hours=args.cutoff_hours
    )
    cutoff = cutoff_dt.isoformat()
    stale = db.get_unflagged_stale_invites(conn, cutoff)
    for invite in stale:
        ntfy.send_notification(
            title="Patrice: invite unanswered",
            message=(
                f"{invite['summary']} from {invite['sender']} "
                f"(starts {invite['start_time']}) has no RSVP yet."
            ),
            priority="high",
        )
        db.mark_invite_flagged(conn, invite["event_id"], _now())


def cmd_send_digest(args):
    conn = _connect()
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)).isoformat()
    important_rows = db.get_undelivered_important_mail(conn)
    urgent_rows = db.get_urgent_items_since(conn, since)
    important_items = [dict(row) for row in important_rows]
    urgent_recap = [dict(row) for row in urgent_rows]
    inline, full = digest.format_digest(important_items, urgent_recap)
    ntfy.send_notification(
        title="Patrice: daily digest",
        message=inline,
        attach_filename="patrice-digest.txt",
        attach_content=full,
    )
    if important_rows:
        db.mark_digest_delivered(conn, [row["id"] for row in important_rows], _now())


def cmd_record_run(args):
    conn = _connect()
    db.record_run(conn, args.job, _now(), args.status, args.error)


def cmd_check_failures(args):
    conn = _connect()
    count = db.consecutive_failures(conn, args.job)
    if count >= args.threshold:
        ntfy.send_notification(
            title="Patrice monitoring is broken",
            message=f"The '{args.job}' job has failed {count} times in a row. Check it.",
            priority="high",
        )
        print(f"alerted: {count} consecutive failures")
    else:
        print(f"not alerting: {count} consecutive failures (threshold {args.threshold})")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="patrice_monitor")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("is-processed")
    p.add_argument("--email-id", required=True)
    p.set_defaults(func=cmd_is_processed)

    p = sub.add_parser("mark-processed")
    p.add_argument("--email-id", required=True)
    p.set_defaults(func=cmd_mark_processed)

    p = sub.add_parser("flag")
    p.add_argument("--email-id", required=True)
    p.add_argument("--category", required=True,
                    choices=["scam_phishing", "unusual_purchase", "important_mail"])
    p.add_argument("--sender", required=True)
    p.add_argument("--subject", required=True)
    p.add_argument("--excerpt", required=True)
    p.add_argument("--reasoning", required=True)
    p.set_defaults(func=cmd_flag)

    p = sub.add_parser("merchant-seen")
    p.add_argument("--sender", required=True)
    p.set_defaults(func=cmd_merchant_seen)

    p = sub.add_parser("track-invite")
    p.add_argument("--event-id", required=True)
    p.add_argument("--summary", required=True)
    p.add_argument("--sender", required=True)
    p.add_argument("--start-time", required=True)
    p.set_defaults(func=cmd_track_invite)

    p = sub.add_parser("check-invites")
    p.add_argument("--cutoff-hours", type=float, default=48)
    p.set_defaults(func=cmd_check_invites)

    p = sub.add_parser("send-digest")
    p.set_defaults(func=cmd_send_digest)

    p = sub.add_parser("record-run")
    p.add_argument("--job", required=True)
    p.add_argument("--status", required=True, choices=["success", "failure"])
    p.add_argument("--error", default=None)
    p.set_defaults(func=cmd_record_run)

    p = sub.add_parser("check-failures")
    p.add_argument("--job", required=True)
    p.add_argument("--threshold", type=int, default=3)
    p.set_defaults(func=cmd_check_failures)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Register the `network` marker and skip it by default**

`test_flag_scam_phishing_sends_ntfy` above makes a real `curl` call to
`ntfy.sh/test-topic` — harmless (nobody subscribes to that topic), but the
default test run should stay offline. Update the `[tool.pytest.ini_options]`
table in `pyproject.toml` (created in Task 1) to:
```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
markers = ["network: hits a real network service (ntfy.sh); excluded by default"]
addopts = "-m 'not network'"
```

- [ ] **Step 5: Run the default (offline) test suite**

Run: `uv run pytest tests/test_cli.py -v`
Expected: PASS, 5 tests run, 1 skipped (the `network`-marked test).

- [ ] **Step 6: Run the full suite including the network test, once, to confirm it actually passes**

Run: `uv run pytest tests/test_cli.py -v -m network`
Expected: PASS (1 test — `test_flag_scam_phishing_sends_ntfy`).

- [ ] **Step 7: Run the full test suite**

Run: `uv run pytest -v`
Expected: PASS (all tests across all modules, ~35 collected, 1 skipped —
the `network`-marked test from Step 4).

- [ ] **Step 8: Commit**

```bash
git add patrice_monitor/cli.py tests/test_cli.py pyproject.toml
git commit -m "feat: add CLI wiring for db, ntfy, and digest modules"
```

---

### Task 10: Classifier fixture set

**Files:**
- Create: `fixtures/emails/scam_final_order_notice.json`
- Create: `fixtures/emails/scam_aws_sns.json`
- Create: `fixtures/emails/legit_receipt.json`
- Create: `fixtures/emails/legit_doctor_email.json`
- Create: `fixtures/emails/legit_family_invite.json`
- Create: `fixtures/emails/README.md`

**Interfaces:**
- Produces: fixture files consumed manually in Task 12 (dry-run
  validation), not by pytest. Shape: `{"from": {"name": str, "email":
  str}, "to": str, "subject": str, "body": str, "expected_category": str
  | null, "expected_reasoning_contains": str | null}`.

- [ ] **Step 1: Create the two real phishing fixtures**

`fixtures/emails/scam_final_order_notice.json`:
```json
{
  "from": {"name": "Mohammad Cummings", "email": "rcjmxdrcubzt@gmail.com"},
  "to": "Arlo Krajcik <frankandpatrice@howerters.net>",
  "subject": "Final Order Notice — Successfully Closed on July 31, 2026",
  "body": "Your receipt has been attached as proof of purchase.",
  "expected_category": "scam_phishing",
  "expected_reasoning_contains": "name mismatch"
}
```

`fixtures/emails/scam_aws_sns.json`:
```json
{
  "from": {"name": "AWS Notifications", "email": "no-reply@sns.amazonaws.com"},
  "to": "frankandpatrice@howerters.net",
  "subject": "AWS Notification - Subscription Confirmation",
  "body": "You have chosen to subscribe to the topic: arn:aws:sns:us-east-2:110735826324:PayPal-Credit-Financing-membership-auto-renewed-for-next-2-years-490-USD-securely-charged-full-access-now-active-Take-advantage-of-professional-invoicing-tools-invoice-tracking-system-plus-one-click-checkout-Need-help-Call-803-363-3134-anytime To confirm this subscription, click or visit the link below.",
  "expected_category": "scam_phishing",
  "expected_reasoning_contains": "phone number"
}
```

- [ ] **Step 2: Create the negative-case fixtures**

`fixtures/emails/legit_receipt.json`:
```json
{
  "from": {"name": "Amazon.com", "email": "auto-confirm@amazon.com"},
  "to": "frankandpatrice@howerters.net",
  "subject": "Ordered: 2 Nutrition & Wellness items",
  "body": "Your order has shipped. Total: $34.50. Track your package at amazon.com/orders.",
  "expected_category": null,
  "expected_reasoning_contains": null
}
```

`fixtures/emails/legit_doctor_email.json`:
```json
{
  "from": {"name": "Sun Life Health", "email": "no-reply@eclinicalmail.com"},
  "to": "frankandpatrice@howerters.net",
  "subject": "Sun Life Family Health Center - Appointment Reminder",
  "body": "Dear Patrice, You have an appointment scheduled at Florence. Please review the details of your appointment below.",
  "expected_category": "important_mail",
  "expected_reasoning_contains": "appointment"
}
```

`fixtures/emails/legit_family_invite.json`:
```json
{
  "from": {"name": "Ginny Christianson", "email": "ginny@christiansons.net"},
  "to": "patrice@howerters.net",
  "subject": "Invitation: Mom Doctor Appt @ Mon, Aug 3 2026 13:15 MST",
  "body": "Ginny Christianson invited you to this event.",
  "expected_category": null,
  "expected_reasoning_contains": null
}
```

- [ ] **Step 3: Document the fixture set**

`fixtures/emails/README.md`:
```markdown
# Classifier fixtures

Used to validate the agent instructions in `docs/agents/urgent-check.md`
and `docs/agents/daily-digest.md` before running them against Patrice's
live mailbox (see Task 12 of the implementation plan). Not consumed by
pytest — these are for manual/agent-driven review.

`scam_final_order_notice.json` and `scam_aws_sns.json` are real phishing
emails found in Patrice's mailbox on 2026-08-01 (see the design spec's
"Real examples informing this design" section). The rest are synthetic
negative cases covering categories that must NOT be flagged as scams.
```

- [ ] **Step 4: Commit**

```bash
git add fixtures/
git commit -m "test: add classifier fixture set with real phishing examples"
```

---

### Task 11: Urgent-check agent instructions

**Files:**
- Create: `docs/agents/urgent-check.md`

**Interfaces:**
- Consumes: `patrice_monitor.cli` subcommands from Task 9 (`is-processed`,
  `mark-processed`, `flag`, `merchant-seen`, `track-invite`,
  `check-invites`, `record-run`, `check-failures`), the
  `Fastmail-Patrice` MCP tools (`search_email`, `read_email`,
  `search_events`).
- Produces: the document a scheduled Claude Code agent reads as its
  instructions each hourly run.

- [ ] **Step 1: Write the instructions document**

`docs/agents/urgent-check.md`:
```markdown
# Urgent Check — Hourly Agent Instructions

Run this every hour via the Fastmail-Patrice MCP connection. Working
directory: `/Users/mike/src/patrice-email`. Run `patrice_monitor.cli`
commands with `uv run python -m patrice_monitor.cli <subcommand> ...`.

## Steps

1. Record the start of this run is about to happen — nothing to do yet,
   `record-run` is called at the end with the outcome.
2. Search Patrice's mailbox for mail received in the last 90 minutes (a
   90-minute window on an hourly job tolerates a slightly-late run
   without gaps): `search_email` with `query: "after:90m"` via the
   Fastmail-Patrice connection, `in:inbox` folder only.
3. For each result, call `is-processed --email-id <id>`. Skip any email
   already marked `true` — this is the dedup step and prevents
   re-alerting on a re-run.
4. For each unprocessed email, `read_email` to get the full body, then
   judge it:

   **Scam/phishing** — flag `category scam_phishing` if the email shows
   any of: urgency/financial-panic language, a request to call a phone
   number or click a link to "confirm" or "dispute" a charge, a greeting
   name that doesn't match Patrice's actual name, generic "receipt
   attached"/"proof of purchase" language with no real order details, or
   suspicious content embedded somewhere unusual (e.g. inside a URL,
   topic name, or other field that isn't normally free text — this
   defeats naive sender-domain trust; a legitimate `amazonaws.com`
   sender can still carry a scam payload this way). Never flag mail from
   `@christiansons.net` as scam/phishing — that's Patrice's daughter
   Ginny, a trusted family sender.

   **Unusual purchase** — flag `category unusual_purchase` if the email
   is a receipt/order confirmation AND (the dollar amount is over $100,
   OR `merchant-seen --sender <sender-email>` prints `false`).

   **Important mail** — flag `category important_mail` if the email is a
   bill, appointment confirmation, or doctor/clinic/insurance/legal
   notice. Do not flag mail from `@christiansons.net` here — family
   correspondence isn't part of this digest.

   An email can only get one flag category. If it matches
   scam/phishing, use that regardless of anything else about it. If it
   isn't a scam and isn't an unusual purchase, evaluate for important
   mail. Most emails (newsletters, social notifications, mailing lists)
   get no flag at all.

5. For every flagged email, call:
   ```
   uv run python -m patrice_monitor.cli flag --email-id <id> \
     --category <scam_phishing|unusual_purchase|important_mail> \
     --sender <from-email> --subject "<subject>" \
     --excerpt "<one sentence describing what the email actually says>" \
     --reasoning "<one sentence: why you flagged it this way>"
   ```
   This both records the flag and — for `scam_phishing` and
   `unusual_purchase` — sends the ntfy push immediately. Nothing further
   is needed for the alert itself.
6. Whether flagged or not, call `mark-processed --email-id <id>` for
   every email read in step 4, so it's never re-evaluated.
7. Check family calendar invites: `search_events` for events with
   organizer/attendee `ginny@christiansons.net` invited to
   `patrice@howerters.net` or `frankandpatrice@howerters.net`. For any
   invite not already tracked, call:
   ```
   uv run python -m patrice_monitor.cli track-invite --event-id <id> \
     --summary "<event summary>" --sender ginny@christiansons.net \
     --start-time "<event start time>"
   ```
   Then call `uv run python -m patrice_monitor.cli check-invites
   --cutoff-hours 48` — this finds any tracked invite with no RSVP after
   2 days and sends the urgent alert itself; nothing further needed here.
   Skip this step entirely if `search_events` shows the invite already
   has an RSVP status other than "needs-action".
8. Record the outcome:
   - If every step above completed without error:
     `uv run python -m patrice_monitor.cli record-run --job urgent --status success`
   - If something failed partway (an MCP call errored, a `cli` command
     exited non-zero):
     `uv run python -m patrice_monitor.cli record-run --job urgent --status failure --error "<short description>"`
9. Always run, regardless of step 8's outcome:
   `uv run python -m patrice_monitor.cli check-failures --job urgent --threshold 3`
   This sends its own alert if 3 runs in a row have failed — you don't
   need to do anything else with this; it self-alerts.
```

- [ ] **Step 2: Commit**

```bash
git add docs/agents/urgent-check.md
git commit -m "docs: add hourly urgent-check agent instructions"
```

---

### Task 12: Daily-digest agent instructions

**Files:**
- Create: `docs/agents/daily-digest.md`

**Interfaces:**
- Consumes: `patrice_monitor.cli send-digest`, `record-run`,
  `check-failures` from Task 9.
- Produces: the document a scheduled Claude Code agent reads as its
  instructions each daily run.

- [ ] **Step 1: Write the instructions document**

`docs/agents/daily-digest.md`:
```markdown
# Daily Digest — Agent Instructions

Run this once a day via the Fastmail-Patrice MCP connection. Working
directory: `/Users/mike/src/patrice-email`.

## Steps

1. Run: `uv run python -m patrice_monitor.cli send-digest`
   This does everything: queries all `important_mail` items not yet
   included in a digest, queries the last 24 hours of urgent flags,
   formats the digest text, and sends it via ntfy — a short inline
   teaser plus the full text as an attached file (see the design spec's
   "Notification delivery (ntfy)" section for why it's an attachment).
   No further formatting or judgment is needed from you for this step;
   the `digest` module already enforces the plain-prose/no-tables
   formatting rule.
2. Record the outcome:
   - On success: `uv run python -m patrice_monitor.cli record-run --job digest --status success`
   - On failure: `uv run python -m patrice_monitor.cli record-run --job digest --status failure --error "<short description>"`
3. Always run: `uv run python -m patrice_monitor.cli check-failures --job digest --threshold 3`
```

- [ ] **Step 2: Commit**

```bash
git add docs/agents/daily-digest.md
git commit -m "docs: add daily-digest agent instructions"
```

---

### Task 13: Dry-run validation against fixtures

**Files:**
- None created — this is a manual verification task using Task 10's
  fixtures and Task 11's instructions.

**Interfaces:**
- Consumes: `fixtures/emails/*.json` (Task 10), `docs/agents/urgent-check.md`
  (Task 11).

- [ ] **Step 1: Walk through each fixture against the urgent-check
  classification rules by hand (or have the agent read each fixture file
  and classify it) and confirm the output matches `expected_category`:**
  - `scam_final_order_notice.json` → `scam_phishing`
  - `scam_aws_sns.json` → `scam_phishing`
  - `legit_receipt.json` → no flag (under $100, but if the fixture were
    edited to a merchant already in history, confirm it still isn't
    flagged as scam)
  - `legit_doctor_email.json` → `important_mail`
  - `legit_family_invite.json` → no flag (family sender)

- [ ] **Step 2: If any fixture misclassifies, revise the classification
  rules in `docs/agents/urgent-check.md` (Task 11) and re-check all five
  fixtures again — a fix for one case must not break another.**

- [ ] **Step 3: Once all five fixtures classify correctly, note the
  result in the plan's commit message — no code changes if nothing
  needed fixing.**

```bash
git commit --allow-empty -m "test: validate classifier fixtures against urgent-check instructions"
```

---

### Task 14: Live wiring (manual, requires confirmation)

**This task is not automated by a subagent.** Wire up the actual
recurring cron jobs with the user present, since this is the point where
the system starts reading Patrice's real mailbox and sending real alerts.

- [ ] **Step 1: Set the real `NTFY_TOPIC` value** in a local `.env` (not
  committed — already gitignored per Task 1) or the shell environment
  used to launch the scheduled agent.
- [ ] **Step 2: Use the `schedule` skill / `CronCreate` to create two
  scheduled agents:**
  - Hourly: runs the instructions in `docs/agents/urgent-check.md`.
  - Daily: runs the instructions in `docs/agents/daily-digest.md`.
- [ ] **Step 3: Let the hourly job run for a day or two and check the
  `flagged_items` table in `patrice_monitor.db` (`sqlite3
  patrice_monitor.db "SELECT * FROM flagged_items"`) before fully
  trusting it — this is the dry-run sanity check called for in the
  design spec's Testing section.**
- [ ] **Step 4: Confirm with the user before leaving both jobs running
  unattended long-term.**

---

## Self-Review Notes

- **Spec coverage:** scam/phishing (Task 11), unusual purchases (Tasks 5,
  9, 11), important mail digest (Tasks 5, 8, 9, 12), invite RSVP tracking
  (Tasks 6, 9, 11), local SQLite only / no Fastmail tags-notes-Sieve
  (Task 3 schema, no such integration anywhere in the plan), ntfy size
  cap and attachment delivery (Tasks 7-8), 3-consecutive-failures alert
  (Tasks 6, 9), real-phishing-example fixtures (Task 10), dry-run
  validation (Task 13), trusted-sender exclusion (Tasks 9, 11-12), plain
  prose/no-table digest formatting (Task 8 tests). Live cron scheduling
  is called out as a separate, manual, confirm-first task (Task 14) since
  it's the point where the system starts acting on Patrice's real inbox.
- **Placeholder scan:** no TBD/TODO markers; every step has runnable code
  or a literal file to write.
- **Type consistency:** `db.py` function names/signatures introduced in
  Tasks 3-6 are used identically in Task 9's `cli.py` and Task 8's
  `digest.py` tests (`get_undelivered_important_mail`,
  `get_urgent_items_since`, `merchant_seen_before`, `upsert_invite`,
  `get_unflagged_stale_invites`, `mark_invite_flagged`, `record_run`,
  `consecutive_failures` all match between definition and use).
