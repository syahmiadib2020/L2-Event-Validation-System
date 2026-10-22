"""
L2 Event Database — SQLite
EDAG Holding Sdn Bhd - FYP Adib Syahmi 2023114045

Stores past L2 crash analysis records.
CRUD: Create, Read, Update, Delete
"""

import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Optional

DATABASE_DIRECTORY = Path(__file__).resolve().parents[1] / "database"
DATABASE_DIRECTORY.mkdir(exist_ok=True)
DB_PATH = str(DATABASE_DIRECTORY / "l2_events.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create table if it does not exist."""
    conn = get_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS analysts (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            name         TEXT NOT NULL,
            employee_id  TEXT NOT NULL UNIQUE,
            created_at   TEXT NOT NULL
        )
    """)
    conn.commit()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at      TEXT    NOT NULL,
            date_time       TEXT,
            van_number      TEXT,
            event_id        TEXT,
            relevant        TEXT    NOT NULL,
            classification  TEXT    NOT NULL,
            session_id      TEXT,
            onenote_link    TEXT,
            notes           TEXT,
            result_json     TEXT,
            user_name       TEXT,
            analyst_id      INTEGER REFERENCES analysts(id),
            safer_email_time TEXT
        )
    """)
    conn.commit()

    cols = [row["name"] for row in conn.execute("PRAGMA table_info(events)").fetchall()]
    if "result_json" not in cols:
        conn.execute("ALTER TABLE events ADD COLUMN result_json TEXT")
        conn.commit()
    if "user_name" not in cols:
        conn.execute("ALTER TABLE events ADD COLUMN user_name TEXT")
        conn.commit()
    if "analyst_id" not in cols:
        conn.execute("ALTER TABLE events ADD COLUMN analyst_id INTEGER")
        conn.commit()
    if "safer_email_time" not in cols:
        conn.execute("ALTER TABLE events ADD COLUMN safer_email_time TEXT")
        conn.commit()

    conn.close()


# CREATE
def save_event(
    date_time:      str,
    van_number:     str,
    event_id:       str,
    relevant:       str,
    classification: str,
    user_name:      str,
    analyst_id:     Optional[int] = None,
    session_id:     str  = "",
    onenote_link:   str  = "",
    notes:          str  = "",
    result_json:    Optional[str] = None,
    safer_email_time: str = "",
) -> int:
    """Insert a new event record. Returns the new row id."""
    conn = get_connection()
    cur = conn.execute("""
        INSERT INTO events
            (created_at, date_time, van_number, event_id, relevant,
             classification, session_id, onenote_link, notes, result_json, user_name, analyst_id, safer_email_time)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        date_time, van_number, event_id,
        relevant, classification, session_id,
        onenote_link, notes, result_json, user_name, analyst_id, safer_email_time,
    ))
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


# ANALYSTS
def save_analyst(name: str, employee_id: str) -> int:
    """Insert an analyst if the employee_id is new; otherwise return the existing id."""
    conn = get_connection()
    existing = conn.execute(
        "SELECT id FROM analysts WHERE employee_id = ?", (employee_id,)
    ).fetchone()
    if existing:
        conn.close()
        return existing["id"]
    cur = conn.execute(
        "INSERT INTO analysts (name, employee_id, created_at) VALUES (?, ?, ?)",
        (name, employee_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.commit()
    row_id = cur.lastrowid
    conn.close()
    return row_id


def get_analyst_by_employee_id(employee_id: str) -> Optional[dict]:
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM analysts WHERE employee_id = ?", (employee_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_analysts() -> list:
    """Return all analysts ordered by name."""
    conn = get_connection()
    rows = conn.execute("SELECT * FROM analysts ORDER BY name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


# READ
def get_all_events(
    search:         str  = "",
    filter_relevant: str = "All",
    filter_class:   str  = "All",
    filter_user:    str  = "All",
) -> list:
    """Return all events, optionally filtered."""
    conn = get_connection()
    query = "SELECT * FROM events WHERE 1=1"
    params = []

    if search:
        query += " AND (van_number LIKE ? OR event_id LIKE ? OR session_id LIKE ? OR user_name LIKE ?)"
        like = f"%{search}%"
        params += [like, like, like, like]

    if filter_relevant != "All":
        query += " AND relevant = ?"
        params.append(filter_relevant)

    if filter_class != "All":
        query += " AND classification = ?"
        params.append(filter_class)

    if filter_user != "All":
        query += " AND user_name = ?"
        params.append(filter_user)

    query += " ORDER BY id DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_distinct_users() -> list:
    conn = get_connection()
    rows = conn.execute(
        "SELECT DISTINCT user_name FROM events WHERE user_name IS NOT NULL AND user_name != '' ORDER BY user_name"
    ).fetchall()
    conn.close()
    return [r["user_name"] for r in rows]


def get_event_by_id(row_id: int) -> Optional[dict]:
    conn = get_connection()
    row = conn.execute("SELECT * FROM events WHERE id = ?", (row_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


# UPDATE
def update_event(
    row_id:            int,
    onenote_link:      str,
    notes:             str,
    event_id:          str,
    van_number:        str,
    safer_email_time:  Optional[str] = None,
) -> bool:
    onenote_link = onenote_link.strip()
    if onenote_link and not onenote_link.lower().startswith(("http://", "https://")):
        onenote_link = "https://" + onenote_link

    conn = get_connection()
    if safer_email_time is None:
        cur = conn.execute("""
            UPDATE events
            SET onenote_link = ?, notes = ?, event_id = ?, van_number = ?
            WHERE id = ?
        """, (onenote_link, notes, event_id, van_number, row_id))
    else:
        cur = conn.execute("""
            UPDATE events
            SET onenote_link = ?, notes = ?, event_id = ?, van_number = ?, safer_email_time = ?
            WHERE id = ?
        """, (onenote_link, notes, event_id, van_number, safer_email_time, row_id))
    conn.commit()
    affected = cur.rowcount
    conn.close()
    return affected > 0


# DELETE
def delete_event(row_id: int) -> bool:
    conn = get_connection()
    cur = conn.execute("DELETE FROM events WHERE id = ?", (row_id,))
    conn.commit()
    affected = cur.rowcount
    conn.close()
    return affected > 0


def delete_events(row_ids: list) -> int:
    """Delete multiple records at once. Returns the number of rows removed."""
    if not row_ids:
        return 0
    conn = get_connection()
    placeholders = ",".join("?" * len(row_ids))
    cur = conn.execute(f"DELETE FROM events WHERE id IN ({placeholders})", row_ids)
    conn.commit()
    affected = cur.rowcount
    conn.close()
    return affected


# Initialise on import
init_db()
