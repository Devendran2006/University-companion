
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from auth.authorization import get_user_by_id, is_admin


def test_session_security():

    print("\n===== SESSION SECURITY TESTING =====\n")

    # Find an existing student and admin
    from database.db import get_connection

    conn = get_connection()

    student = conn.execute(
        "SELECT id, role FROM users WHERE role = 'student' LIMIT 1"
    ).fetchone()

    admin = conn.execute(
        "SELECT id, role FROM users WHERE role = 'admin' LIMIT 1"
    ).fetchone()

    conn.close()

    assert student is not None, "Student account required"
    assert admin is not None, "Admin account required"

    student_id = student["id"]
    admin_id = admin["id"]

    # TEST 1: Student identity from database
    verified_student = get_user_by_id(student_id)

    assert verified_student is not None
    assert verified_student["role"] == "student"

    print("TEST 1 PASSED: Student session identity verified")

    # TEST 2: Admin identity from database
    verified_admin = get_user_by_id(admin_id)

    assert verified_admin is not None
    assert verified_admin["role"] == "admin"

    print("TEST 2 PASSED: Admin session identity verified")

    # TEST 3: Student cannot become admin through session role
    fake_session = {
        "id": student_id,
        "role": "admin"
    }

    actual_user = get_user_by_id(fake_session["id"])

    assert actual_user["role"] == "student"
    assert is_admin(fake_session["id"]) is False

    print("TEST 3 PASSED: Forged student admin role rejected")

    # TEST 4: Admin session role cannot be downgraded
    fake_admin_session = {
        "id": admin_id,
        "role": "student"
    }

    actual_admin = get_user_by_id(fake_admin_session["id"])

    assert actual_admin["role"] == "admin"
    assert is_admin(fake_admin_session["id"]) is True

    print("TEST 4 PASSED: Database admin identity preserved")

    # TEST 5: Invalid user ID
    assert get_user_by_id(-1) is None

    print("TEST 5 PASSED: Invalid session identity rejected")

    # TEST 6: Non-existent user ID
    assert get_user_by_id(999999999) is None

    print("TEST 6 PASSED: Non-existent session rejected")

    print("\nALL SESSION SECURITY TESTS PASSED!")


if __name__ == "__main__":
    test_session_security()
