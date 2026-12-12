import hashlib
import hmac
import secrets
import sqlite3
import time
import os
from pathlib import Path
from cryptography.fernet import Fernet

from moodle_ai_agent.enviroment_config import STATE_DIR
from moodle_ai_agent.logger import logger

_STATE_DIR = Path(STATE_DIR) if STATE_DIR else Path(__file__).parent
DB_PATH = _STATE_DIR / "users.db"
KEY_PATH = _STATE_DIR / "secret.key"

SESSION_TTL_SECONDS = 7 * 24 * 3600
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32
    )

    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False

        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n), r=int(r), p=int(p),
            dklen=len(digest_hex) // 2,
        )
    except ValueError:
        # Malformed or legacy (placeholder) hash.
        return False

    return hmac.compare_digest(digest.hex(), digest_hex)


def get_or_create_encryption_key() -> bytes:
    if KEY_PATH.exists():
        return KEY_PATH.read_bytes()
    else:
        KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        key = Fernet.generate_key()
        KEY_PATH.write_bytes(key)

        if os.name != "nt":
            KEY_PATH.chmod(0o600)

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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            FOREIGN KEY (user_id)
                REFERENCES users(id)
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

    email = email.strip().lower()
    encrypted_moodle_pass = fernet.encrypt(moodle_pass.encode("utf-8"))

    app_password_hash = hash_password(app_password)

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

def get_user(user_id: int):
    """id, email and status of a user (never any secrets), or None."""
    with get_db_connection() as conn:
        return conn.execute(
            "SELECT id, email, status, moodle_url, moodle_login FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

def update_moodle_credentials(
    user_id: int, moodle_url: str, moodle_login: str, moodle_pass: str
) -> None:
    """Replace the Moodle details (e.g. after a typo) and restart onboarding."""
    with get_db_connection() as conn:
        conn.execute(
            """
            UPDATE users
            SET moodle_url = ?, moodle_login = ?, moodle_pass_encrypted = ?,
                status = 'pending'
            WHERE id = ?
            """,
            (moodle_url, moodle_login, fernet.encrypt(moodle_pass.encode("utf-8")), user_id),
        )
        conn.commit()

# Checked against when the email is unknown, so login takes the same time.
_DUMMY_HASH = hash_password("not-a-real-password")

def verify_login(email: str, password: str) -> int | None:
    """The user id if email and password match, otherwise None."""
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT id, app_password_hash FROM users WHERE email = ?",
            (email.strip().lower(),),
        ).fetchone()

    if row is None:
        verify_password(password, _DUMMY_HASH)
        return None

    return row["id"] if verify_password(password, row["app_password_hash"]) else None

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def create_session(user_id: int, ttl_seconds: int = SESSION_TTL_SECONDS) -> str:
    """A new login token. Only its hash is stored."""
    token = secrets.token_urlsafe(32)
    now = int(time.time())

    with get_db_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (_token_hash(token), user_id, now + ttl_seconds),
        )
        conn.commit()

    return token

def get_session_user_id(token: str) -> int | None:
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT user_id FROM sessions WHERE token_hash = ? AND expires_at >= ?",
            (_token_hash(token), int(time.time())),
        ).fetchone()

    return row["user_id"] if row else None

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