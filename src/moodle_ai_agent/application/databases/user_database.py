import sqlite3
import os
from pathlib import Path
from cryptography.fernet import Fernet

from moodle_ai_agent.logger import logger

DB_PATH = Path(__file__).parent / "users.db"
KEY_PATH = Path(__file__).parent / "secret.key"


def get_or_create_encryption_key() -> bytes:
    if KEY_PATH.exists():
        return KEY_PATH.read_bytes()
    else:
        key = Fernet.generate_key()
        KEY_PATH.write_bytes(key)
        return key

fernet = Fernet(get_or_create_encryption_key())

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                app_password_hash TEXT NOT NULL,
                moodle_login TEXT NOT NULL,
                moodle_pass_encrypted TEXT NOT NULL,
                moodle_url TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL DEFAULT 'New conversation',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            thread_id TEXT,
            FOREIGN KEY (user_id)
                REFERENCES users(id)
                ON DELETE CASCADE
        );
        """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            role TEXT NOT NULL
                CHECK (role IN ('system', 'user', 'assistant', 'tool')),
            content TEXT NOT NULL,
            metadata TEXT, -- Optional JSON: citations, tool calls, etc.
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversation_id)
                REFERENCES conversations(id)
                ON DELETE CASCADE
        );
        """
        )
        conn.commit()
    logger.info(f"Database initialized successfully at: {DB_PATH}")


def add_user(
    email: str,
    app_password: str,
    moodle_login: str,
    moodle_pass: str,
    moodle_url: str,
) -> int:

    encrypted_moodle_pass = fernet.encrypt(moodle_pass.encode("utf-8"))

    app_password_hash = "hashed_local_password_placeholder"

    try:
        with get_db_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO users (
                    email,
                    app_password_hash,
                    moodle_login,
                    moodle_pass_encrypted,
                    moodle_url
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    email,
                    app_password_hash,
                    moodle_login,
                    encrypted_moodle_pass,
                    moodle_url,
                ),
            )

            user_id = cursor.lastrowid
            conn.commit()

            return user_id

    except sqlite3.IntegrityError:
        raise ValueError(f"Email '{email}' already exists.")


def get_active_users():
    with get_db_connection() as conn:
        cursor = conn.execute(
            "SELECT * FROM users WHERE status = ?", 
            ("active",)
        )
        return cursor.fetchall()

def mark_user_active(user_id: str):
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE users SET status = 'active' WHERE id = ?",
            (user_id,),
        )
        conn.commit()

def mark_user_pending(user_id: str):
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE users SET status = 'pending' WHERE id = ?",
            (user_id,),
        )
        conn.commit()

def mark_user_authenticating(user_id: str):
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE users SET status = 'authenticating' WHERE id = ?",
            (user_id,),
        )
        conn.commit()

def mark_user_action_required(user_id: str):
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE users SET status = 'action_required' WHERE id = ?",
            (user_id,),
        )
        conn.commit()

def mark_user_syncing(user_id: str):
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE users SET status = 'syncing' WHERE id = ?",
            (user_id,),
        )
        conn.commit()

def mark_user_error(user_id: str):
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE users SET status = 'error' WHERE id = ?",
            (user_id,),
        )
        conn.commit()


def get_decrypted_moodle_credentials(user_id: int):
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT moodle_login, moodle_pass_encrypted, moodle_url FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

        if not row:
            raise ValueError(f"User ID {user_id} not found.")

        decrypted_password = fernet.decrypt(row["moodle_pass_encrypted"]).decode(
            "utf-8"
        )

        return {
            "moodle_login": row["moodle_login"],
            "moodle_pass": decrypted_password,
            "moodle_url": row["moodle_url"],
        }


if __name__ == "__main__":
    init_db()

    add_user(
        email="john.doe@university.edu",
        app_password="secure_app_pwd",
        moodle_login="john.doe@university.edu",
        moodle_pass="my_real_moodle_password",
        moodle_url="https://moodle.university.edu",
    )

    creds = get_decrypted_moodle_credentials(user_id=1)
    logger.info("Ready to run moodle-dl for: %s", creds["moodle_login"])
    logger.info("University URL: %s", creds["moodle_url"])