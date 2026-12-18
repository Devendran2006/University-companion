
import sys
from pathlib import Path
import uuid

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.db import get_connection
from auth.auth import register_user
from admin.admin_dashboard import (
    get_pending_documents,
    get_approved_documents,
    get_rejected_count,
    update_document_status
)
from document_processing.indexing_service import (
    index_approved_document,
    index_all_approved_documents
)


def run_tests():

    print("\n===== ADMIN AUTHORIZATION SECURITY TEST =====\n")

    student_email = f"security_{uuid.uuid4().hex[:8]}@test.com"
    student_password = "SecureTest@123"

    student_id = None

    try:

        # Find configured administrator
        with get_connection() as conn:

            admin = conn.execute("""
                SELECT id
                FROM users
                WHERE role = 'admin'
                LIMIT 1
            """).fetchone()

        assert admin is not None, "Admin account not found."

        admin_id = admin["id"]

        # Create temporary student
        success, message = register_user(
            "Security Test Student",
            student_email,
            "Computer Science",
            student_password
        )

        assert success, message

        with get_connection() as conn:

            student = conn.execute("""
                SELECT id
                FROM users
                WHERE email = ?
            """, (student_email,)).fetchone()

        assert student is not None

        student_id = student["id"]

        print("TEST 1 PASSED: Admin account verified")
        print("TEST 2 PASSED: Temporary student created")

        # Student must not access admin document lists
        protected_functions = [
            lambda: get_pending_documents(student_id),
            lambda: get_approved_documents(student_id),
            lambda: get_rejected_count(student_id),
            lambda: update_document_status(
                student_id, 1, "approved"
            ),
            lambda: index_approved_document(
                student_id, 1
            ),
            lambda: index_all_approved_documents(
                student_id
            )
        ]

        for index, function in enumerate(
            protected_functions, start=3
        ):

            try:
                function()

            except PermissionError:
                print(
                    f"TEST {index} PASSED: "
                    "Student admin access denied"
                )

            else:
                raise AssertionError(
                    f"TEST {index} FAILED: "
                    "Student accessed protected operation."
                )

        # Admin identity should be accepted.
        # Use an invalid document ID to avoid modifying real documents.
        result = index_approved_document(
            admin_id,
            -1
        )

        assert result["success"] is False
        assert result["message"] == "Invalid document ID."

        print(
            "TEST 9 PASSED: Admin authorization accepted "
            "by indexing service"
        )

        # Invalid document status must be rejected
        result = update_document_status(
            admin_id,
            1,
            "published"
        )

        assert result == (
            False,
            "Invalid document status."
        )

        print(
            "TEST 10 PASSED: Invalid approval status rejected"
        )

        print("\nALL ADMIN AUTHORIZATION TESTS PASSED!")

    finally:

        if student_id is not None:

            with get_connection() as conn:
                conn.execute(
                    "DELETE FROM users WHERE id = ?",
                    (student_id,)
                )

            print("Temporary student account cleaned up.")


if __name__ == "__main__":
    run_tests()
