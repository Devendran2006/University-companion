
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.db import initialize_database, get_connection

from chat.chat_history_service import (
    create_conversation,
    save_message,
    get_user_conversations,
    get_conversation_messages
)


def test_chat_history():

    print("\n===== CHAT HISTORY SERVICE TEST =====")

    initialize_database()

    connection = get_connection()

    student = connection.execute("""
        SELECT id FROM users
        WHERE role = 'student'
        LIMIT 1
    """).fetchone()

    connection.close()

    if student is None:
        print("No student account found. Register a student first.")
        return

    user_id = student["id"]

    # Create test conversation
    conversation_id = create_conversation(user_id)

    print("\nConversation created:", conversation_id)

    # Save student question
    save_message(
        conversation_id,
        user_id,
        "user",
        "When is the BDU examination?"
    )

    # Save assistant answer and sources
    test_sources = [
        {
            "document_name": "Bharathidasan University Exam Notice.png",
            "page_number": None
        }
    ]

    save_message(
        conversation_id,
        user_id,
        "assistant",
        "The notice provides application deadlines.",
        test_sources
    )

    # Retrieve conversations
    conversations = get_user_conversations(user_id)

    print("\nStudent conversations:")

    for conversation in conversations:
        print(
            conversation["id"],
            conversation["title"]
        )

    # Retrieve messages
    messages = get_conversation_messages(
        conversation_id,
        user_id
    )

    print("\nSaved messages:")

    for message in messages:
        print(message["role"], ":", message["content"])

    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["sources"] == test_sources

    print("\nMessage and source storage verified.")

    # Clean up only this test conversation
    connection = get_connection()

    connection.execute("""
        DELETE FROM conversations
        WHERE id = ? AND user_id = ?
    """, (conversation_id, user_id))

    connection.commit()
    connection.close()

    print("Test conversation cleaned up.")
    print("\nCHAT HISTORY TEST PASSED!")


if __name__ == "__main__":
    test_chat_history()
