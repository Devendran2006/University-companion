
import sys
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.db import get_connection
from admin.admin_dashboard import update_document_status
from auth.authorization import require_admin
from document_processing.indexing_service import (
    index_approved_document
)

PENDING_DIR = PROJECT_ROOT / "uploads" / "pending"
APPROVED_DIR = PROJECT_ROOT / "uploads" / "approved"
REJECTED_DIR = PROJECT_ROOT / "uploads" / "rejected"


def run_tests():

    print("\n===== APPROVAL WORKFLOW SECURITY TEST =====\n")

    with get_connection() as conn:

        admin = conn.execute("""
            SELECT id FROM users
            WHERE role = 'admin'
            LIMIT 1
        """).fetchone()

        student = conn.execute("""
            SELECT id FROM users
            WHERE role = 'student'
            LIMIT 1
        """).fetchone()

    assert admin is not None, "Admin account missing."
    assert student is not None, "Student account missing."

    admin_id = admin["id"]
    student_id = student["id"]

    print("Admin and student identities verified.")

    document_id = None
    stored_name = f"approval_test_{uuid.uuid4().hex}.txt"

    pending_path = PENDING_DIR / str(student_id) / stored_name
    approved_path = APPROVED_DIR / str(student_id) / stored_name
    rejected_path = REJECTED_DIR / str(student_id) / stored_name

    try:

        # Create temporary pending document
        pending_path.parent.mkdir(parents=True, exist_ok=True)
        pending_path.write_text(
            "Temporary approval security test document.",
            encoding="utf-8"
        )

        with get_connection() as conn:

            cursor = conn.execute("""
                INSERT INTO documents (
                    user_id,
                    original_name,
                    stored_name,
                    file_hash,
                    file_type,
                    file_size,
                    status,
                    index_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                student_id,
                "approval_test.txt",
                stored_name,
                uuid.uuid4().hex,
                ".txt",
                pending_path.stat().st_size,
                "pending",
                "not_indexed"
            ))

            document_id = cursor.lastrowid

        print("TEST 1 PASSED: Temporary pending document created")

        # Student cannot approve
        try:
            update_document_status(
                student_id, document_id, "approved"
            )
        except PermissionError:
            print("TEST 2 PASSED: Student approval denied")
        else:
            raise AssertionError("Student approval was allowed.")

        # Student cannot reject
        try:
            update_document_status(
                student_id, document_id, "rejected"
            )
        except PermissionError:
            print("TEST 3 PASSED: Student rejection denied")
        else:
            raise AssertionError("Student rejection was allowed.")

        # Admin approves document
        success, message = update_document_status(
            admin_id, document_id, "approved"
        )

        assert success, message
        assert approved_path.is_file()
        assert not pending_path.exists()

        print("TEST 4 PASSED: Admin approval successful")

        # Already reviewed document cannot be approved again
        success, message = update_document_status(
            admin_id, document_id, "approved"
        )

        assert not success

        print("TEST 5 PASSED: Duplicate approval rejected")

        # Rejected document cannot be indexed.
        # Create a second temporary pending document.
        rejected_name = f"rejection_test_{uuid.uuid4().hex}.txt"
        rejected_pending = PENDING_DIR / str(student_id) / rejected_name
        rejected_file = REJECTED_DIR / str(student_id) / rejected_name

        rejected_pending.parent.mkdir(parents=True, exist_ok=True)
        rejected_pending.write_text(
            "Temporary rejection security test document.",
            encoding="utf-8"
        )

        with get_connection() as conn:

            cursor = conn.execute("""
                INSERT INTO documents (
                    user_id,
                    original_name,
                    stored_name,
                    file_hash,
                    file_type,
                    file_size,
                    status,
                    index_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                student_id,
                "rejection_test.txt",
                rejected_name,
                uuid.uuid4().hex,
                ".txt",
                rejected_pending.stat().st_size,
                "pending",
                "not_indexed"
            ))

            rejected_document_id = cursor.lastrowid

        success, message = update_document_status(
            admin_id, rejected_document_id, "rejected"
        )

        assert success, message
        assert rejected_file.is_file()

        result = index_approved_document(
            admin_id, rejected_document_id
        )

        assert not result["success"]

        print("TEST 6 PASSED: Admin rejection successful")
        print("TEST 7 PASSED: Rejected document cannot be indexed")

        print("\nALL APPROVAL WORKFLOW TESTS PASSED!")

    finally:

        # Remove temporary ChromaDB entries if any
        from vector_store.vector_store import delete_document_from_vector_store

        if document_id is not None:
            delete_document_from_vector_store(document_id)

        if "rejected_document_id" in locals():
            delete_document_from_vector_store(rejected_document_id)

        # Remove temporary files
        for path in (
            pending_path,
            approved_path,
            rejected_path,
            rejected_pending if "rejected_pending" in locals() else None,
            rejected_file if "rejected_file" in locals() else None
        ):

            if path is not None and path.exists():
                path.unlink()

        # Remove temporary database records
        with get_connection() as conn:

            if document_id is not None:
                conn.execute(
                    "DELETE FROM documents WHERE id = ?",
                    (document_id,)
                )

            if "rejected_document_id" in locals():
                conn.execute(
                    "DELETE FROM documents WHERE id = ?",
                    (rejected_document_id,)
                )

        print("Temporary approval test data cleaned up.")


if __name__ == "__main__":
    run_tests()
