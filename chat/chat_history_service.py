
import json
import sqlite3

from database.db import get_connection


def _validate_id(value, field_name):
    """Validate positive integer IDs."""

    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value <= 0
    ):
        raise ValueError(f"Invalid {field_name}.")


def _require_student(connection, user_id):
    """Verify that the account exists and belongs to a student."""

    _validate_id(user_id, "user ID")

    user = connection.execute("""
        SELECT id, role
        FROM users
        WHERE id = ?
    """, (user_id,)).fetchone()

    if user is None or user["role"] != "student":
        raise PermissionError(
            "Student account required."
        )


def create_conversation(user_id, title="New Chat"):
    """Create a conversation for an authenticated student."""

    if not isinstance(title, str) or not title.strip():
        raise ValueError("Conversation title cannot be empty.")

    title = title.strip()

    if len(title) > 200:
        raise ValueError("Conversation title is too long.")

    connection = get_connection()

    try:

        _require_student(connection, user_id)

        cursor = connection.execute("""
            INSERT INTO conversations (user_id, title)
            VALUES (?, ?)
        """, (user_id, title))

        connection.commit()

        return cursor.lastrowid

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def save_message(
    conversation_id,
    user_id,
    role,
    content,
    sources=None
):
    """Save a message only inside its owner's conversation."""

    _validate_id(conversation_id, "conversation ID")

    if role not in ("user", "assistant"):
        raise ValueError("Invalid message role.")

    if not isinstance(content, str) or not content.strip():
        raise ValueError("Message content cannot be empty.")

    if len(content) > 100000:
        raise ValueError("Message content is too long.")

    if sources is not None and not isinstance(sources, list):
        raise ValueError("Sources must be provided as a list.")

    try:
        sources_json = json.dumps(
            sources or [],
            ensure_ascii=False
        )
    except (TypeError, ValueError):
        raise ValueError("Invalid source data.")

    connection = get_connection()

    try:

        _require_student(connection, user_id)

        conversation = connection.execute("""
            SELECT id, title
            FROM conversations
            WHERE id = ? AND user_id = ?
        """, (conversation_id, user_id)).fetchone()

        if conversation is None:
            raise PermissionError(
                "Conversation access denied."
            )

        cursor = connection.execute("""
            INSERT INTO messages (
                conversation_id,
                role,
                content,
                sources_json
            )
            VALUES (?, ?, ?, ?)
        """, (
            conversation_id,
            role,
            content.strip(),
            sources_json
        ))

        # Generate title from the first student question.
        if role == "user" and conversation["title"] == "New Chat":

            title = content.strip().replace("\n", " ")

            if len(title) > 45:
                title = title[:45].rsplit(" ", 1)[0] + "..."

            connection.execute("""
                UPDATE conversations
                SET title = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
            """, (title, conversation_id, user_id))

        else:

            connection.execute("""
                UPDATE conversations
                SET updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
            """, (conversation_id, user_id))

        connection.commit()

        return cursor.lastrowid

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def get_user_conversations(user_id):
    """Retrieve only the authenticated student's conversations."""

    connection = get_connection()

    try:

        _require_student(connection, user_id)

        rows = connection.execute("""
            SELECT
                id,
                title,
                created_at,
                updated_at
            FROM conversations
            WHERE user_id = ?
            ORDER BY updated_at DESC, id DESC
        """, (user_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def get_conversation_messages(conversation_id, user_id):
    """Retrieve messages only after verifying conversation ownership."""

    _validate_id(conversation_id, "conversation ID")

    connection = get_connection()

    try:

        _require_student(connection, user_id)

        conversation = connection.execute("""
            SELECT id
            FROM conversations
            WHERE id = ? AND user_id = ?
        """, (conversation_id, user_id)).fetchone()

        if conversation is None:
            raise PermissionError(
                "Conversation access denied."
            )

        rows = connection.execute("""
            SELECT
                id,
                role,
                content,
                sources_json,
                created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id ASC
        """, (conversation_id,)).fetchall()

        messages = []

        for row in rows:

            message = dict(row)

            try:
                message["sources"] = json.loads(
                    message.pop("sources_json")
                )

                if not isinstance(message["sources"], list):
                    message["sources"] = []

            except (json.JSONDecodeError, TypeError):
                message["sources"] = []

            messages.append(message)

        return messages

    finally:
        connection.close()
