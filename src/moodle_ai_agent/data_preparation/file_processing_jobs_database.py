import sqlite3
from pathlib import Path

from moodle_ai_agent.enviroment_config import STATE_DIR
from moodle_ai_agent.logger import logger


DB_PATH = (Path(STATE_DIR) if STATE_DIR else Path(__file__).parent) / "job_repository.db"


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

        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(file_processing_jobs)")
        }

        if "embedding_model" not in columns:
            conn.execute(
                "ALTER TABLE file_processing_jobs ADD COLUMN embedding_model TEXT"
            )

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
        # Serialize check-then-insert between the watcher and the startup scan.
        conn.execute("BEGIN IMMEDIATE")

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

def mark_job_completed(job_id: int, embedding_model: str | None = None) -> bool:
    """
    Complete a job only if it is still being processed.

    If the file changed meanwhile, the job was reset to 'pending' and must
    stay pending so the newer version is indexed.
    """
    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE file_processing_jobs
            SET job_status = 'completed',
                embedding_model = ?,
                last_error = NULL
            WHERE id = ? AND job_status = 'processing'
            """,
            (embedding_model, job_id),
        )
        return cursor.rowcount == 1

def mark_job_failed(job_id: int, error: str) -> str | None:
    """
    Record a failed attempt of a job that is still being processed.

    Returns the new status ('pending' to retry, 'failed' when attempts are
    exhausted), or None if the job was superseded by a file change.
    """
    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE file_processing_jobs
            SET attempts = attempts + 1,
                last_error = ?,
                job_status = CASE
                    WHEN attempts + 1 >= max_attempts THEN 'failed'
                    ELSE 'pending'
                END
            WHERE id = ? AND job_status = 'processing'
            """,
            (error, job_id),
        )

        if cursor.rowcount != 1:
            return None

        return conn.execute(
            "SELECT job_status FROM file_processing_jobs WHERE id = ?",
            (job_id,),
        ).fetchone()["job_status"]

def recover_interrupted_jobs():
    """Reset interrupted jobs and return all pending ids, smallest files first
    so the first documents become searchable quickly."""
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
            ORDER BY file_size, id
        """).fetchall()

        return [row["id"] for row in rows]

def get_all_jobs() -> list[tuple[int, str, str]]:
    """(job_id, user_id, file_path) of every registered file."""
    with get_db_connection() as conn:
        return [
            (row["id"], row["user_id"], row["file_path"])
            for row in conn.execute(
                "SELECT id, user_id, file_path FROM file_processing_jobs"
            )
        ]

def delete_jobs(job_ids: list[int]) -> None:
    with get_db_connection() as conn:
        conn.executemany(
            "DELETE FROM file_processing_jobs WHERE id = ?",
            [(job_id,) for job_id in job_ids],
        )

def requeue_stale_jobs(embedding_model: str) -> int:
    """Send files indexed with another (or unknown) embedding model back to
    'pending'; their vectors live in a different collection."""
    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE file_processing_jobs
            SET job_status = 'pending',
                attempts = 0,
                last_error = NULL
            WHERE job_status = 'completed'
              AND COALESCE(embedding_model, '') != ?
            """,
            (embedding_model,),
        )
        return cursor.rowcount

def get_indexing_progress(user_id: int | str) -> dict[str, int]:
    """File counts for one user: total, completed, failed and remaining."""
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT job_status, COUNT(*) AS count
            FROM file_processing_jobs
            WHERE user_id = ?
            GROUP BY job_status
            """,
            (str(user_id),),
        ).fetchall()

    counts = {row["job_status"]: row["count"] for row in rows}

    return {
        "total": sum(counts.values()),
        "completed": counts.get("completed", 0),
        "failed": counts.get("failed", 0),
        "remaining": counts.get("pending", 0) + counts.get("processing", 0),
    }