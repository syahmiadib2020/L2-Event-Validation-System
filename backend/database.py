"""SQLite storage for L2 validation events and analysts."""

from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import sqlite3
from typing import Optional

DATABASE_DIRECTORY = Path(__file__).resolve().parents[1] / "database"
DATABASE_DIRECTORY.mkdir(exist_ok=True)
DB_PATH = str(DATABASE_DIRECTORY / "l2_events.db")

EVENT_SUMMARY_COLUMNS = (
    "id, created_at, date_time, van_number, event_id, relevant, "
    "classification, session_id, onenote_link, notes, user_name, "
    "analyst_id, safer_email_time"
)


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def _db_session():
    conn = get_connection()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db():
    """Create tables, missing columns, and indexes if they do not exist."""
    with _db_session() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS analysts (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                name         TEXT NOT NULL,
                employee_id  TEXT NOT NULL UNIQUE,
                created_at   TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at       TEXT    NOT NULL,
                date_time        TEXT,
                van_number       TEXT,
                event_id         TEXT,
                relevant         TEXT    NOT NULL,
                classification   TEXT    NOT NULL,
                session_id       TEXT,
                onenote_link     TEXT,
                notes            TEXT,
                result_json      TEXT,
                user_name        TEXT,
                analyst_id       INTEGER REFERENCES analysts(id),
                safer_email_time TEXT
            )
        """)

        cols = {row["name"] for row in conn.execute("PRAGMA table_info(events)").fetchall()}
        for col, definition in (
            ("result_json", "TEXT"),
            ("user_name", "TEXT"),
            ("analyst_id", "INTEGER"),
            ("safer_email_time", "TEXT"),
        ):
            if col not in cols:
                conn.execute(f"ALTER TABLE events ADD COLUMN {col} {definition}")

        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_relevant ON events(relevant)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_classification ON events(classification)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_user_name ON events(user_name)")


# CREATE
def save_event(
    date_time: str,
    van_number: str,
    event_id: str,
    relevant: str,
    classification: str,
    user_name: str,
    analyst_id: Optional[int] = None,
    session_id: str = "",
    onenote_link: str = "",
    notes: str = "",
    result_json: Optional[str] = None,
    safer_email_time: str = "",
) -> int:
    """Insert a new event record and return its row id."""
    with _db_session() as conn:
        cur = conn.execute("""
            INSERT INTO events
                (created_at, date_time, van_number, event_id, relevant,
                 classification, session_id, onenote_link, notes, result_json,
                 user_name, analyst_id, safer_email_time)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            date_time, van_number, event_id,
            relevant, classification, session_id,
            onenote_link, notes, result_json, user_name, analyst_id, safer_email_time,
        ))
        return cur.lastrowid


# ANALYSTS
def save_analyst(name: str, employee_id: str) -> int:
    """Insert an analyst if employee_id is new; otherwise return the existing id."""
    with _db_session() as conn:
        existing = conn.execute(
            "SELECT id FROM analysts WHERE employee_id = ?", (employee_id,)
        ).fetchone()
        if existing:
            return existing["id"]
        cur = conn.execute(
            "INSERT INTO analysts (name, employee_id, created_at) VALUES (?, ?, ?)",
            (name, employee_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        return cur.lastrowid


def get_analyst_by_employee_id(employee_id: str) -> Optional[dict]:
    with _db_session() as conn:
        row = conn.execute(
            "SELECT * FROM analysts WHERE employee_id = ?", (employee_id,)
        ).fetchone()
        return dict(row) if row else None


def get_all_analysts() -> list:
    """Return all analysts ordered by name."""
    with _db_session() as conn:
        rows = conn.execute("SELECT * FROM analysts ORDER BY name").fetchall()
        return [dict(r) for r in rows]


# READ
def get_all_events(
    search: str = "",
    filter_relevant: str = "All",
    filter_class: str = "All",
    filter_user: str = "All",
    include_result_json: bool = False,
) -> list:
    """Return event records, optionally filtered. Excludes result_json by default."""
    columns = "*" if include_result_json else EVENT_SUMMARY_COLUMNS
    query = f"SELECT {columns} FROM events WHERE 1=1"
    params = []

    if search:
        query += (
            " AND (van_number LIKE ? OR event_id LIKE ? OR session_id LIKE ?"
            " OR user_name LIKE ? OR notes LIKE ?)"
        )
        like = f"%{search}%"
        params.extend([like, like, like, like, like])

    if filter_relevant and filter_relevant != "All":
        query += " AND relevant = ?"
        params.append(filter_relevant)

    if filter_class and filter_class != "All":
        query += " AND classification = ?"
        params.append(filter_class)

    if filter_user and filter_user != "All":
        query += " AND user_name = ?"
        params.append(filter_user)

    query += " ORDER BY id DESC"
    with _db_session() as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def get_distinct_users() -> list:
    with _db_session() as conn:
        rows = conn.execute(
            "SELECT DISTINCT user_name FROM events "
            "WHERE user_name IS NOT NULL AND user_name != '' ORDER BY user_name"
        ).fetchall()
        return [r["user_name"] for r in rows]


def get_event_by_id(row_id: int) -> Optional[dict]:
    with _db_session() as conn:
        row = conn.execute("SELECT * FROM events WHERE id = ?", (row_id,)).fetchone()
        return dict(row) if row else None


# UPDATE
def update_event_record(
    row_id: int,
    event_id: str,
    van_number: str,
    onenote_link: str,
    notes: str,
    safer_email_time: str,
    result_json: Optional[str],
) -> bool:
    with _db_session() as conn:
        cur = conn.execute("""
            UPDATE events
            SET event_id = ?, van_number = ?, onenote_link = ?,
                notes = ?, safer_email_time = ?, result_json = ?
            WHERE id = ?
        """, (event_id, van_number, onenote_link, notes, safer_email_time, result_json, row_id))
        return cur.rowcount > 0


# DELETE
def delete_event(row_id: int) -> bool:
    with _db_session() as conn:
        cur = conn.execute("DELETE FROM events WHERE id = ?", (row_id,))
        return cur.rowcount > 0


def delete_events(row_ids: list) -> int:
    """Delete multiple records at once and return the number of rows removed."""
    if not row_ids:
        return 0
    placeholders = ",".join("?" * len(row_ids))
    with _db_session() as conn:
        cur = conn.execute(f"DELETE FROM events WHERE id IN ({placeholders})", row_ids)
        return cur.rowcount
