
import sys
import uuid
from pathlib import Path
from io import BytesIO

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.db import get_connection
from document_processing.upload_service import (
    save_student_uploads,
    get_upload_count,
    PENDING_DIR,
    MAX_FILE_SIZE
)


class MockUploadedFile:
    """Simulate a Streamlit uploaded file."""

    def __init__(self, name, content):
        self.name = name
        self.content = content

    def getvalue(self):
        return self.content


def create_test_user(role):

    unique_id = uuid.uuid4().hex[:12]

    with get_connection() as conn:

        cursor = conn.execute(
            """
            INSERT INTO users (
                name,
                email,
                department,
                password_hash,
                role
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                f"Upload Test {role}",
                f"{role}_{unique_id}@test.example",
                "Testing",
                "test_hash",
                role
            )
        )

        return cursor.lastrowid


def run_upload_security_tests():

    print("\n===== FILE UPLOAD SECURITY TESTING =====\n")

    student_id = None
    admin_id = None

    test_file_paths = []

    try:

        student_id = create_test_user("student")
        admin_id = create_test_user("admin")

        # ------------------------------------------
        # TEST 1: Empty upload
        # ------------------------------------------

        success, messages = save_student_uploads(
            student_id,
            []
        )

        assert success is False

        print("TEST 1 PASSED: Empty upload rejected")

        # ------------------------------------------
        # TEST 2: Unsupported extension
        # ------------------------------------------

        file = MockUploadedFile(
            "malicious.exe",
            b"MZ test content"
        )

        success, messages = save_student_uploads(
            student_id,
            [file]
        )

        assert success is False
        assert "Unsupported file type" in messages[0]

        print("TEST 2 PASSED: Unsupported extension rejected")

        # ------------------------------------------
        # TEST 3: Invalid PDF content
        # ------------------------------------------

        file = MockUploadedFile(
            "fake.pdf",
            b"This is not a PDF file"
        )

        success, messages = save_student_uploads(
            student_id,
            [file]
        )

        assert success is False
        assert "Invalid PDF" in messages[0]

        print("TEST 3 PASSED: File extension spoofing rejected")

        # ------------------------------------------
        # TEST 4: Empty file
        # ------------------------------------------

        file = MockUploadedFile(
            "empty.txt",
            b""
        )

        success, messages = save_student_uploads(
            student_id,
            [file]
        )

        assert success is False
        assert "Empty file" in messages[0]

        print("TEST 4 PASSED: Empty file rejected")

        # ------------------------------------------
        # TEST 5: File size restriction
        # ------------------------------------------

        file = MockUploadedFile(
            "large.txt",
            b"A" * (MAX_FILE_SIZE + 1)
        )

        success, messages = save_student_uploads(
            student_id,
            [file]
        )

        assert success is False
        assert "Maximum file size" in messages[0]

        print("TEST 5 PASSED: Files exceeding 10 MB rejected")

        # ------------------------------------------
        # TEST 6: Valid TXT upload
        # ------------------------------------------

        file = MockUploadedFile(
            "notice1.txt",
            b"BDU examination notification test one."
        )

        success, messages = save_student_uploads(
            student_id,
            [file]
        )

        assert success is True
        assert get_upload_count(student_id) == 1

        print("TEST 6 PASSED: Valid student upload accepted")

        # ------------------------------------------
        # TEST 7: Duplicate detection
        # ------------------------------------------

        duplicate_file = MockUploadedFile(
            "duplicate.txt",
            b"BDU examination notification test one."
        )

        success, messages = save_student_uploads(
            student_id,
            [duplicate_file]
        )

        assert success is False
        assert "Duplicate file detected" in messages[0]

        print("TEST 7 PASSED: Duplicate file rejected")

        # ------------------------------------------
        # TEST 8: Filename path traversal protection
        # ------------------------------------------

        file = MockUploadedFile(
            "../../safe_notice.txt",
            b"Safe filename validation test."
        )

        success, messages = save_student_uploads(
            student_id,
            [file]
        )

        assert success is True

        with get_connection() as conn:

            record = conn.execute(
                """
                SELECT original_name, stored_name
                FROM documents
                WHERE user_id = ?
                AND original_name = ?
                """,
                (student_id, "safe_notice.txt")
            ).fetchone()

        assert record is not None
        assert "/" not in record["stored_name"]
        assert "\\" not in record["stored_name"]

        print("TEST 8 PASSED: Path traversal filename sanitized")

        # ------------------------------------------
        # TEST 9: Maximum five-file restriction
        # ------------------------------------------

        for number in range(3, 7):

            file = MockUploadedFile(
                f"notice{number}.txt",
                f"Unique BDU notice test {number}.".encode("utf-8")
            )

            save_student_uploads(
                student_id,
                [file]
            )

        assert get_upload_count(student_id) == 5

        print("TEST 9 PASSED: Five-file student quota enforced")

        # ------------------------------------------
        # TEST 10: Sixth file rejected
        # ------------------------------------------

        sixth_file = MockUploadedFile(
            "notice6.txt",
            b"Sixth unique BDU notice test."
        )

        success, messages = save_student_uploads(
            student_id,
            [sixth_file]
        )

        assert success is False
        assert get_upload_count(student_id) == 5

        print("TEST 10 PASSED: Sixth upload rejected")

        # ------------------------------------------
        # TEST 11: Admin cannot use student upload
        # ------------------------------------------

        file = MockUploadedFile(
            "admin_upload.txt",
            b"Admin upload should not be accepted."
        )

        success, messages = save_student_uploads(
            admin_id,
            [file]
        )

        assert success is False
        assert "Access denied" in messages[0]

        print("TEST 11 PASSED: Admin rejected from student upload")

        # ------------------------------------------
        # TEST 12: Invalid user ID rejected
        # ------------------------------------------

        success, messages = save_student_uploads(
            -1,
            [MockUploadedFile("test.txt", b"test")]
        )

        assert success is False

        print("TEST 12 PASSED: Invalid user ID rejected")

        print("\nALL FILE UPLOAD SECURITY TESTS PASSED!")

    finally:

        # ------------------------------------------
        # CLEANUP TEST FILES AND RECORDS
        # ------------------------------------------

        if student_id is not None:

            with get_connection() as conn:

                records = conn.execute(
                    """
                    SELECT stored_name
                    FROM documents
                    WHERE user_id = ?
                    """,
                    (student_id,)
                ).fetchall()

                for record in records:

                    file_path = (
                        PENDING_DIR
                        / str(student_id)
                        / record["stored_name"]
                    )

                    if file_path.exists():
                        file_path.unlink()

                conn.execute(
                    "DELETE FROM documents WHERE user_id = ?",
                    (student_id,)
                )

                conn.execute(
                    "DELETE FROM users WHERE id = ?",
                    (student_id,)
                )

        if admin_id is not None:

            with get_connection() as conn:

                conn.execute(
                    "DELETE FROM users WHERE id = ?",
                    (admin_id,)
                )

        if student_id is not None:

            student_dir = PENDING_DIR / str(student_id)

            if student_dir.exists() and not any(student_dir.iterdir()):
                student_dir.rmdir()

        print("\nTemporary upload test data cleaned up.")


if __name__ == "__main__":
    run_upload_security_tests()
