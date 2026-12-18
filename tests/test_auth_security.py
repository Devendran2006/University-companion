import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import uuid
import bcrypt

from auth.auth import register_user, login_user
from database.db import get_connection


def run_auth_security_tests():

    print("\n===== AUTHENTICATION SECURITY TESTING =====")

    test_email = f"security_{uuid.uuid4().hex[:10]}@test.com"
    test_password = "SecurePass123!"

    try:

        # TEST 1: Empty fields
        result, message = register_user(
            "", test_email, "CSE", test_password
        )
        assert result is False
        print("TEST 1 PASSED: Empty field validation")

        # TEST 2: Invalid email
        result, message = register_user(
            "Security Test", "invalid-email", "CSE", test_password
        )
        assert result is False
        print("TEST 2 PASSED: Invalid email validation")

        # TEST 3: Weak password
        result, message = register_user(
            "Security Test", test_email, "CSE", "12345"
        )
        assert result is False
        print("TEST 3 PASSED: Weak password rejected")

        # TEST 4: Password exceeds bcrypt limit
        result, message = register_user(
            "Security Test", test_email, "CSE", "A" * 73
        )
        assert result is False
        print("TEST 4 PASSED: Oversized password rejected")

        # TEST 5: Successful registration
        result, message = register_user(
            "Security Test", test_email, "CSE", test_password
        )
        assert result is True
        print("TEST 5 PASSED: Student registration")

        # TEST 6: Verify password is hashed
        with get_connection() as conn:
            user = conn.execute(
                """
                SELECT password_hash, role
                FROM users
                WHERE email = ?
                """,
                (test_email,)
            ).fetchone()

        assert user is not None
        assert user[0] != test_password
        assert bcrypt.checkpw(
            test_password.encode("utf-8"),
            user[0].encode("utf-8")
        )
        print("TEST 6 PASSED: Password hashing verified")

        # TEST 7: Public registration cannot create admin
        assert user[1] == "student"
        print("TEST 7 PASSED: Student role enforced")

        # TEST 8: Correct password login
        logged_in_user = login_user(test_email, test_password)
        assert logged_in_user is not None
        assert logged_in_user["email"] == test_email
        print("TEST 8 PASSED: Valid login")

        # TEST 9: Incorrect password
        logged_in_user = login_user(test_email, "WrongPassword123!")
        assert logged_in_user is None
        print("TEST 9 PASSED: Invalid password rejected")

        # TEST 10: Empty login
        logged_in_user = login_user(test_email, "")
        assert logged_in_user is None
        print("TEST 10 PASSED: Empty login rejected")

        # TEST 11: Invalid email login
        logged_in_user = login_user("invalid-email", test_password)
        assert logged_in_user is None
        print("TEST 11 PASSED: Invalid email login rejected")

        print("\nALL AUTHENTICATION SECURITY TESTS PASSED!")

    finally:

        # Remove only the temporary test account
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM users WHERE email = ?",
                (test_email,)
            )

        print("Temporary test account cleaned up.")


if __name__ == "__main__":
    run_auth_security_tests()
