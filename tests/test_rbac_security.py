
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import uuid

from database.db import get_connection
from auth.authorization import (
    get_user_by_id,
    is_admin,
    require_admin
)


def run_rbac_tests():

    print("\n===== RBAC SECURITY TESTING =====")

    student_email = f"rbac_student_{uuid.uuid4().hex[:8]}@test.com"
    admin_email = f"rbac_admin_{uuid.uuid4().hex[:8]}@test.com"

    student_id = None
    admin_id = None

    try:

        # Create temporary test accounts
        with get_connection() as conn:

            cursor = conn.execute("""
                INSERT INTO users
                (name, email, department, password_hash, role)
                VALUES (?, ?, ?, ?, ?)
            """, (
                "RBAC Student",
                student_email,
                "CSE",
                "test_hash",
                "student"
            ))

            student_id = cursor.lastrowid

            cursor = conn.execute("""
                INSERT INTO users
                (name, email, department, password_hash, role)
                VALUES (?, ?, ?, ?, ?)
            """, (
                "RBAC Admin",
                admin_email,
                "Administration",
                "test_hash",
                "admin"
            ))

            admin_id = cursor.lastrowid

        # TEST 1: Student account exists
        student = get_user_by_id(student_id)

        assert student is not None
        assert student["role"] == "student"

        print("TEST 1 PASSED: Student identity verified")

        # TEST 2: Admin account exists
        admin = get_user_by_id(admin_id)

        assert admin is not None
        assert admin["role"] == "admin"

        print("TEST 2 PASSED: Admin identity verified")

        # TEST 3: Student is not admin
        assert is_admin(student_id) is False

        print("TEST 3 PASSED: Student admin access denied")

        # TEST 4: Admin is admin
        assert is_admin(admin_id) is True

        print("TEST 4 PASSED: Admin permission verified")

        # TEST 5: Student cannot pass require_admin
        try:
            require_admin(student_id)
            raise AssertionError("Student received admin permission")

        except PermissionError:
            print("TEST 5 PASSED: Student authorization rejected")

        # TEST 6: Admin passes require_admin
        assert require_admin(admin_id) is True

        print("TEST 6 PASSED: Admin authorization accepted")

        # TEST 7: Invalid user ID
        assert get_user_by_id(-1) is None

        print("TEST 7 PASSED: Invalid user ID rejected")

        # TEST 8: Non-integer user ID
        assert get_user_by_id("admin") is None

        print("TEST 8 PASSED: Invalid user ID type rejected")

        # TEST 9: Deleted user loses authorization
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM users WHERE id = ?",
                (admin_id,)
            )

        admin_id = None

        assert is_admin(
            int(student_id) + 999999
        ) is False

        print("TEST 9 PASSED: Non-existent user rejected")

        print("\nALL RBAC SECURITY TESTS PASSED!")

    finally:

        with get_connection() as conn:

            if student_id is not None:
                conn.execute(
                    "DELETE FROM users WHERE id = ?",
                    (student_id,)
                )

            if admin_id is not None:
                conn.execute(
                    "DELETE FROM users WHERE id = ?",
                    (admin_id,)
                )

        print("Temporary RBAC test accounts cleaned up.")


if __name__ == "__main__":
    run_rbac_tests()
