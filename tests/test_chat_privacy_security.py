
import sys
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.db import get_connection
from auth.auth import register_user
from chat.chat_history_service import (
    create_conversation,
    save_message,
    get_user_conversations,
    get_conversation_messages
)


def expect_permission_error(function):

    try:
        function()

    except PermissionError:
        return True

    return False


def run_tests():

    print("\n===== CHAT HISTORY PRIVACY SECURITY TEST =====\n")

    # Get existing student and admin
    with get_connection() as conn:

        student = conn.execute("""
            SELECT id
            FROM users
            WHERE role = 'student'
            ORDER BY id
            LIMIT 1
        """).fetchone()

        admin = conn.execute("""
            SELECT id
            FROM users
            WHERE role = 'admin'
            LIMIT 1
        """).fetchone()

    assert student is not None, "Student account not found."
    assert admin is not None, "Admin account not found."

    student_a = student["id"]
    admin_id = admin["id"]

    # Create temporary second student
    student_email = (
        f"privacy_{uuid.uuid4().hex[:8]}@test.com"
    )

    success, message = register_user(
        "Privacy Test Student",
        student_email,
        "Computer Science",
        "SecureTest@123"
    )

    assert success, message

    with get_connection() as conn:

        student = conn.execute("""
            SELECT id
            FROM users
            WHERE email = ?
        """, (student_email,)).fetchone()

    assert student is not None

    student_b = student["id"]

    conversation_a = None
    conversation_b = None

    try:

        print("Two student accounts verified.")

        # Create separate conversations
        conversation_a = create_conversation(
            student_a,
            "Privacy Test A"
        )

        conversation_b = create_conversation(
            student_b,
            "Privacy Test B"
        )

        print("TEST 1 PASSED: Separate conversations created")

        # Save private messages
        save_message(
            conversation_a,
            student_a,
            "user",
            "Private message belonging to Student A"
        )

        save_message(
            conversation_b,
            student_b,
            "user",
            "Private message belonging to Student B"
        )

        print("TEST 2 PASSED: Private messages saved")

        # Verify ownership isolation
        messages_a = get_conversation_messages(
            conversation_a,
            student_a
        )

        messages_b = get_conversation_messages(
            conversation_b,
            student_b
        )

        assert len(messages_a) == 1
        assert len(messages_b) == 1

        assert "Student A" in messages_a[0]["content"]
        assert "Student B" in messages_b[0]["content"]

        print("TEST 3 PASSED: Each student sees own messages")

        # Cross-student access denied
        assert expect_permission_error(
            lambda: get_conversation_messages(
                conversation_b,
                student_a
            )
        )

        print("TEST 4 PASSED: Cross-student message access denied")

        # Cross-student message insertion denied
        assert expect_permission_error(
            lambda: save_message(
                conversation_b,
                student_a,
                "user",
                "Unauthorized message"
            )
        )

        print("TEST 5 PASSED: Cross-student message insertion denied")

        # Conversation lists remain isolated
        conversations_a = get_user_conversations(student_a)
        conversations_b = get_user_conversations(student_b)

        ids_a = [item["id"] for item in conversations_a]
        ids_b = [item["id"] for item in conversations_b]

        assert conversation_a in ids_a
        assert conversation_b not in ids_a

        assert conversation_b in ids_b
        assert conversation_a not in ids_b

        print("TEST 6 PASSED: Conversation lists isolated")

        # Admin cannot use student chat APIs
        assert expect_permission_error(
            lambda: get_user_conversations(admin_id)
        )

        assert expect_permission_error(
            lambda: create_conversation(admin_id)
        )

        print("TEST 7 PASSED: Admin student-history access denied")

        # Invalid conversation ID
        try:

            get_conversation_messages(-1, student_a)

        except ValueError:
            pass

        else:
            raise AssertionError(
                "Invalid conversation ID was accepted."
            )

        print("TEST 8 PASSED: Invalid conversation ID rejected")

        # Invalid message role
        try:

            save_message(
                conversation_a,
                student_a,
                "admin",
                "Invalid role test"
            )

        except ValueError:
            pass

        else:
            raise AssertionError(
                "Invalid message role was accepted."
            )

        print("TEST 9 PASSED: Invalid message role rejected")

        print("\nALL CHAT PRIVACY SECURITY TESTS PASSED!")

    finally:

        # Delete only temporary conversations
        with get_connection() as conn:

            for conversation_id in (
                conversation_a,
                conversation_b
            ):

                if conversation_id is not None:

                    conn.execute("""
                        DELETE FROM conversations
                        WHERE id = ?
                    """, (conversation_id,))

            # Delete temporary student account
            conn.execute("""
                DELETE FROM users
                WHERE id = ?
            """, (student_b,))

        print("Temporary chat test data cleaned up.")


if __name__ == "__main__":
    run_tests()
