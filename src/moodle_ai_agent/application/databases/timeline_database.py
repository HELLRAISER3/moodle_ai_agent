import sqlite3
import time

from moodle_ai_agent.application.databases.user_database import get_db_connection


def init_db() -> None:
    with get_db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS deadlines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                key TEXT NOT NULL,
                title TEXT NOT NULL,
                course TEXT NOT NULL,
                kind TEXT NOT NULL,
                due_ts INTEGER NOT NULL,
                url TEXT,
                status TEXT NOT NULL DEFAULT 'open',
                dismissed INTEGER NOT NULL DEFAULT 0,
                UNIQUE (user_id, key),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        try:
            conn.execute("ALTER TABLE deadlines ADD COLUMN description TEXT NOT NULL DEFAULT ''")
        except sqlite3.OperationalError:
            pass  # the column already exists
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS updates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                key TEXT NOT NULL,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL DEFAULT '',
                url TEXT,
                created_ts INTEGER NOT NULL,
                read INTEGER NOT NULL DEFAULT 0,
                UNIQUE (user_id, key),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS timeline_sync (
                user_id INTEGER PRIMARY KEY,
                synced_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()


def synced_at(user_id: int) -> int | None:
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT synced_at FROM timeline_sync WHERE user_id = ?", (user_id,)
        ).fetchone()

    return row["synced_at"] if row else None


def mark_synced(user_id: int) -> None:
    with get_db_connection() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO timeline_sync (user_id, synced_at) VALUES (?, ?)",
            (user_id, int(time.time())),
        )
        conn.commit()


def upsert_deadline(user_id: int, item: dict) -> str:
    """Store a deadline. Returns "new", "moved" (its due date changed),
    "reopened" (it was marked done) or "same"."""
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT id, due_ts, status FROM deadlines WHERE user_id = ? AND key = ?",
            (user_id, item["key"]),
        ).fetchone()

        if row is None:
            conn.execute(
                """
                INSERT INTO deadlines (user_id, key, title, course, kind, due_ts, url, description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id, item["key"], item["title"], item["course"],
                    item["kind"], item["due_ts"], item["url"], item.get("description", ""),
                ),
            )
            conn.commit()
            return "new"

        conn.execute(
            """
            UPDATE deadlines
            SET title = ?, course = ?, kind = ?, due_ts = ?, url = ?, description = ?, status = 'open'
            WHERE id = ?
            """,
            (
                item["title"], item["course"], item["kind"], item["due_ts"], item["url"],
                item.get("description", ""), row["id"],
            ),
        )
        conn.commit()

    if row["due_ts"] != item["due_ts"]:
        return "moved"

    return "reopened" if row["status"] == "done" else "same"


def mark_missing_done(user_id: int, seen_keys: set[str], not_before: int) -> int:
    """Moodle stops listing a deadline once it is submitted. Only deadlines
    inside the fetched window can be judged that way."""
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT id, key FROM deadlines WHERE user_id = ? AND status = 'open' AND due_ts >= ?",
            (user_id, not_before),
        ).fetchall()
        gone = [row["id"] for row in rows if row["key"] not in seen_keys]

        for deadline_id in gone:
            conn.execute("UPDATE deadlines SET status = 'done' WHERE id = ?", (deadline_id,))

        conn.commit()

    return len(gone)


def list_deadlines(user_id: int, include_done_since: int):
    """Open deadlines, and finished ones from the recent past."""
    with get_db_connection() as conn:
        return conn.execute(
            """
            SELECT id, title, course, kind, due_ts, url, status, dismissed, description
            FROM deadlines
            WHERE user_id = ? AND (status = 'open' OR due_ts >= ?)
            ORDER BY due_ts ASC, id ASC
            """,
            (user_id, include_done_since),
        ).fetchall()


def set_dismissed(user_id: int, deadline_id: int, dismissed: bool) -> bool:
    with get_db_connection() as conn:
        cursor = conn.execute(
            "UPDATE deadlines SET dismissed = ? WHERE id = ? AND user_id = ?",
            (int(dismissed), deadline_id, user_id),
        )
        conn.commit()

        return cursor.rowcount > 0


def add_update(
    user_id: int,
    key: str,
    kind: str,
    title: str,
    body: str = "",
    url: str | None = None,
    created_ts: int | None = None,
    read: bool = False,
) -> bool:
    """False if this update was already recorded."""
    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO updates (user_id, key, kind, title, body, url, created_ts, read)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, key, kind, title, body, url, created_ts or int(time.time()), int(read)),
        )
        conn.commit()

        return cursor.rowcount > 0


def list_updates(user_id: int, limit: int = 50):
    with get_db_connection() as conn:
        return conn.execute(
            """
            SELECT id, kind, title, body, url, created_ts, read
            FROM updates WHERE user_id = ?
            ORDER BY created_ts DESC, id DESC LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()


def unread_updates(user_id: int) -> int:
    with get_db_connection() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM updates WHERE user_id = ? AND read = 0", (user_id,)
        ).fetchone()[0]


def mark_updates_read(user_id: int) -> None:
    with get_db_connection() as conn:
        conn.execute("UPDATE updates SET read = 1 WHERE user_id = ?", (user_id,))
        conn.commit()
