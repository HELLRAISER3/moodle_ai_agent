import sqlite3
from pathlib import Path

from moodle_ai_agent.logger import logger


DB_PATH = Path(__file__).parent / "job_repository.db"


def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with get_db_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS file_processing_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                file_mtime_ns INTEGER NOT NULL,
                job_status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 3,
                last_error TEXT,
                UNIQUE(user_id, file_path)
            )
        """)

    logger.info("Job database initialized at: %s", DB_PATH)

def register_file_job(
    user_id: str,
    file_path: str,
    file_size: int,
    file_mtime_ns: int,
) -> int | None:
    """
    Register a new file or update its existing job if its metadata changed.

    Returns:
        job_id if a new/changed job needs processing;
        None if this is a duplicate filesystem event.
    """
    with get_db_connection() as conn:
        existing = conn.execute(
            """
            SELECT id, file_size, file_mtime_ns
            FROM file_processing_jobs
            WHERE user_id = ? AND file_path = ?
            """,
            (str(user_id), str(file_path)),
        ).fetchone()

        if existing is None:
            cursor = conn.execute(
                """
                INSERT INTO file_processing_jobs (
                    user_id, file_path, file_size, file_mtime_ns
                )
                VALUES (?, ?, ?, ?)
                """,
                (str(user_id), str(file_path), file_size, file_mtime_ns),
            )
            return cursor.lastrowid

        if (
            existing["file_size"] == file_size
            and existing["file_mtime_ns"] == file_mtime_ns
        ):
            return None

        conn.execute(
            """
            UPDATE file_processing_jobs
            SET file_size = ?,
                file_mtime_ns = ?,
                job_status = 'pending',
                attempts = 0,
                last_error = NULL
            WHERE id = ?
            """,
            (file_size, file_mtime_ns, existing["id"]),
        )

        return existing["id"]

def get_job(job_id: int):
    with get_db_connection() as conn:
        return conn.execute(
            "SELECT * FROM file_processing_jobs WHERE id = ?",
            (job_id,),
        ).fetchone()

def get_pending_jobs():
    with get_db_connection() as conn:
        return conn.execute(
            """
            SELECT id
            FROM file_processing_jobs
            WHERE job_status = 'pending'
            """,
        ).fetchall()

def mark_job_processing(job_id: int) -> bool:
    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE file_processing_jobs
            SET job_status = 'processing'
            WHERE id = ? AND job_status = 'pending'
            """,
            (job_id,),
        )
        return cursor.rowcount == 1

def mark_job_completed(job_id: int):
    with get_db_connection() as conn:
        conn.execute(
            """
            UPDATE file_processing_jobs
            SET job_status = 'completed',
                last_error = NULL
            WHERE id = ?
            """,
            (job_id,),
        )

def mark_job_failed(job_id: int, error: str):
    with get_db_connection() as conn:
        conn.execute(
            """
            UPDATE file_processing_jobs
            SET attempts = attempts + 1,
                last_error = ?,
                job_status = CASE
                    WHEN attempts + 1 >= max_attempts THEN 'failed'
                    ELSE 'pending'
                END
            WHERE id = ?
            """,
            (error, job_id),
        )

def recover_interrupted_jobs():
    with get_db_connection() as conn:
        conn.execute("""
            UPDATE file_processing_jobs
            SET job_status = 'pending'
            WHERE job_status = 'processing'
        """)

        rows = conn.execute("""
            SELECT id
            FROM file_processing_jobs
            WHERE job_status = 'pending'
        """).fetchall()

        return [row["id"] for row in rows]