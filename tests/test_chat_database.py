
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.db import initialize_database, get_connection


def test_chat_database():

    print("\n===== CHAT DATABASE TEST =====")

    # Initialize database
    initialize_database()

    connection = get_connection()

    # Check tables
    tables = [
        row["name"]
        for row in connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
        """).fetchall()
    ]

    print("\nAvailable tables:")

    for table in tables:
        print("-", table)

    required_tables = [
        "users",
        "documents",
        "conversations",
        "messages"
    ]

    for table in required_tables:
        assert table in tables, f"{table} table missing!"

    # Check conversations columns
    conversation_columns = [
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(conversations)"
        ).fetchall()
    ]

    # Check messages columns
    message_columns = [
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(messages)"
        ).fetchall()
    ]

    assert "user_id" in conversation_columns
    assert "title" in conversation_columns
    assert "conversation_id" in message_columns
    assert "content" in message_columns
    assert "sources_json" in message_columns

    connection.close()

    print("\nAll required tables and columns exist.")
    print("CHAT DATABASE TEST PASSED!")


if __name__ == "__main__":
    test_chat_database()
