import json
from typing import Any

from moodle_ai_agent.application.databases.user_database import get_db_connection


DEFAULT_TITLE = "New conversation"


def create_conversation(user_id: int, title: str = DEFAULT_TITLE) -> int:
    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO conversations (user_id, title)
            VALUES (?, ?)
            """,
            (user_id, title),
        )
        return cursor.lastrowid

def list_conversations(user_id: int, limit: int = 100):
    """A user's conversations, most recently active first."""
    with get_db_connection() as conn:
        return conn.execute(
            """
            SELECT id, title, updated_at
            FROM conversations
            WHERE user_id = ?
            ORDER BY updated_at DESC, id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()

def rename_conversation(conversation_id: int, user_id: int, title: str) -> bool:
    with get_db_connection() as conn:
        cursor = conn.execute(
            "UPDATE conversations SET title = ? WHERE id = ? AND user_id = ?",
            (title, conversation_id, user_id),
        )
        return cursor.rowcount == 1

def delete_conversation(conversation_id: int, user_id: int) -> bool:
    """Deletes the conversation and, by cascade, its messages."""
    with get_db_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
        return cursor.rowcount == 1

def get_conversation(conversation_id: int, user_id: int):
    """Return a conversation only if it belongs to this user."""
    with get_db_connection() as conn:
        return conn.execute(
            """
            SELECT *
            FROM conversations
            WHERE id = ? AND user_id = ?
            """,
            (conversation_id, user_id),
        ).fetchone()

def get_messages(conversation_id: int, limit: int = 30):
    with get_db_connection() as conn:
        return conn.execute(
            """
            SELECT id, conversation_id, role, content, metadata, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (conversation_id, limit),
        ).fetchall()[::-1]

def add_message(
    conversation_id: int,
    role: str,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> int:
    metadata_json = json.dumps(metadata) if metadata is not None else None

    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO messages (
                conversation_id,
                role,
                content,
                metadata
            )
            VALUES (?, ?, ?, ?)
            """,
            (conversation_id, role, content, metadata_json),
        )

        conn.execute(
            """
            UPDATE conversations
            SET updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (conversation_id,),
        )

        return cursor.lastrowid