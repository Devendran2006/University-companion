import hashlib
import uuid
import re
import io
import zipfile
import sqlite3

from pathlib import Path

from database.db import get_connection


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

PENDING_DIR = BASE_DIR / "uploads" / "pending"

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".txt",
    ".xlsx",
    ".png",
    ".jpg",
    ".jpeg"
}

MAX_FILES_PER_STUDENT = 5

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


# --------------------------------------------------
# USER VALIDATION
# --------------------------------------------------

def validate_student_id(user_id):
    """Validate student ID and verify student role."""

    if isinstance(user_id, bool) or not isinstance(user_id, int):
        return False

    if user_id <= 0:
        return False

    try:

        with get_connection() as conn:

            user = conn.execute(
                """
                SELECT id, role
                FROM users
                WHERE id = ?
                """,
                (user_id,)
            ).fetchone()

        return user is not None and user["role"] == "student"

    except Exception:

        return False


# --------------------------------------------------
# UPLOAD COUNT
# --------------------------------------------------

def get_upload_count(user_id):
    """Return total number of files uploaded by a student."""

    if isinstance(user_id, bool) or not isinstance(user_id, int):
        raise ValueError("Invalid student ID.")

    if user_id <= 0:
        raise ValueError("Invalid student ID.")

    with get_connection() as conn:

        result = conn.execute(
            """
            SELECT COUNT(*)
            FROM documents
            WHERE user_id = ?
            """,
            (user_id,)
        ).fetchone()

    return result[0]


# --------------------------------------------------
# FILENAME SANITIZATION
# --------------------------------------------------

def sanitize_filename(filename):
    """Remove unsafe path characters from original filename."""

    if not isinstance(filename, str):
        return None

    filename = filename.replace("\\", "/")

    filename = filename.split("/")[-1]

    filename = re.sub(
        r"[\x00-\x1f\x7f]",
        "",
        filename
    )

    filename = filename.strip()

    if not filename or filename in {".", ".."}:
        return None

    if len(filename) > 255:
        return None

    return filename


# --------------------------------------------------
# FILE CONTENT VALIDATION
# --------------------------------------------------

def validate_file_content(extension, file_bytes):
    """Verify file signatures and document structure."""

    if not file_bytes:
        return False, "Empty file."

    # PDF validation
    if extension == ".pdf":

        if not file_bytes.startswith(b"%PDF-"):
            return False, "Invalid PDF file content."

    # PNG validation
    elif extension == ".png":

        if not file_bytes.startswith(
            b"\x89PNG\r\n\x1a\n"
        ):
            return False, "Invalid PNG image."

    # JPEG validation
    elif extension in {".jpg", ".jpeg"}:

        if not file_bytes.startswith(b"\xff\xd8\xff"):
            return False, "Invalid JPEG image."

    # DOCX validation
    elif extension == ".docx":

        try:

            with zipfile.ZipFile(
                io.BytesIO(file_bytes)
            ) as archive:

                names = set(archive.namelist())

                if (
                    "[Content_Types].xml" not in names
                    or "word/document.xml" not in names
                ):
                    return False, "Invalid DOCX document."

                if archive.testzip() is not None:
                    return False, "Corrupted DOCX document."

        except (zipfile.BadZipFile, OSError):

            return False, "Invalid DOCX document."

    # XLSX validation
    elif extension == ".xlsx":

        try:

            with zipfile.ZipFile(
                io.BytesIO(file_bytes)
            ) as archive:

                names = set(archive.namelist())

                if (
                    "[Content_Types].xml" not in names
                    or "xl/workbook.xml" not in names
                ):
                    return False, "Invalid XLSX document."

                if archive.testzip() is not None:
                    return False, "Corrupted XLSX document."

        except (zipfile.BadZipFile, OSError):

            return False, "Invalid XLSX document."

    # TXT validation
    elif extension == ".txt":

        try:

            file_bytes.decode("utf-8-sig")

        except UnicodeDecodeError:

            try:
                file_bytes.decode("utf-16")

            except UnicodeDecodeError:

                return False, "Invalid text file encoding."

    else:

        return False, "Unsupported file type."

    return True, "File content verified."


# --------------------------------------------------
# STUDENT FILE UPLOAD
# --------------------------------------------------

def save_student_uploads(user_id, uploaded_files):
    """
    Securely save student uploads.

    Security:
    - Student identity verification
    - Allowed extension validation
    - File content validation
    - 10 MB file-size restriction
    - Five-file total student limit
    - SHA-256 duplicate detection
    - UUID-based storage filenames
    - Atomic database quota and duplicate checks
    """

    # ----------------------------------------------
    # Validate student identity
    # ----------------------------------------------

    if not validate_student_id(user_id):

        return False, [
            "Access denied. Valid student account required."
        ]

    # ----------------------------------------------
    # Validate uploaded files
    # ----------------------------------------------

    if uploaded_files is None:

        return False, [
            "Please select at least one file."
        ]

    if not isinstance(uploaded_files, (list, tuple)):

        return False, [
            "Invalid upload request."
        ]

    if len(uploaded_files) == 0:

        return False, [
            "Please select at least one file."
        ]

    messages = []

    saved_count = 0

    # ----------------------------------------------
    # Process each file
    # ----------------------------------------------

    for uploaded_file in uploaded_files:

        # Validate filename
        original_name = sanitize_filename(
            getattr(uploaded_file, "name", None)
        )

        if not original_name:

            messages.append(
                "Upload rejected: Invalid filename."
            )

            continue

        extension = Path(original_name).suffix.lower()

        # Validate extension
        if extension not in ALLOWED_EXTENSIONS:

            messages.append(
                f"{original_name}: Unsupported file type."
            )

            continue

        # Read uploaded content
        try:

            file_bytes = uploaded_file.getvalue()

        except Exception:

            messages.append(
                f"{original_name}: Unable to read file."
            )

            continue

        # Validate empty file
        if not file_bytes:

            messages.append(
                f"{original_name}: Empty file."
            )

            continue

        # Validate file size
        if len(file_bytes) > MAX_FILE_SIZE:

            messages.append(
                f"{original_name}: Maximum file size is 10 MB."
            )

            continue

        # Validate actual content
        valid, validation_message = validate_file_content(
            extension,
            file_bytes
        )

        if not valid:

            messages.append(
                f"{original_name}: {validation_message}"
            )

            continue

        # Calculate SHA-256
        file_hash = hashlib.sha256(
            file_bytes
        ).hexdigest()

        # Generate unique storage filename
        stored_name = (
            f"{uuid.uuid4().hex}{extension}"
        )

        user_pending_dir = (
            PENDING_DIR / str(user_id)
        )

        file_path = (
            user_pending_dir / stored_name
        )

        file_saved = False

        # ------------------------------------------
        # Atomic quota and duplicate validation
        # ------------------------------------------

        try:

            with get_connection() as conn:

                # Prevent simultaneous upload race conditions
                conn.execute("BEGIN IMMEDIATE")

                # Recheck student identity
                user = conn.execute(
                    """
                    SELECT id, role
                    FROM users
                    WHERE id = ?
                    """,
                    (user_id,)
                ).fetchone()

                if user is None or user["role"] != "student":

                    raise PermissionError(
                        "Student authorization failed."
                    )

                # Check total uploaded file count
                current_count = conn.execute(
                    """
                    SELECT COUNT(*)
                    FROM documents
                    WHERE user_id = ?
                    """,
                    (user_id,)
                ).fetchone()[0]

                if current_count >= MAX_FILES_PER_STUDENT:

                    messages.append(
                        f"{original_name}: "
                        "Maximum five uploaded files reached."
                    )

                    continue

                # Check duplicate file
                duplicate = conn.execute(
                    """
                    SELECT id
                    FROM documents
                    WHERE file_hash = ?
                    """,
                    (file_hash,)
                ).fetchone()

                if duplicate:

                    messages.append(
                        f"{original_name}: Duplicate file detected."
                    )

                    continue

                # Create student-specific directory
                user_pending_dir.mkdir(
                    parents=True,
                    exist_ok=True
                )

                # Save file
                file_path.write_bytes(file_bytes)

                file_saved = True

                # Insert document record
                conn.execute(
                    """
                    INSERT INTO documents (
                        user_id,
                        original_name,
                        stored_name,
                        file_hash,
                        file_type,
                        file_size,
                        status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 'pending')
                    """,
                    (
                        user_id,
                        original_name,
                        stored_name,
                        file_hash,
                        extension,
                        len(file_bytes)
                    )
                )

                # Commit database transaction
                conn.commit()

                saved_count += 1

                messages.append(
                    f"{original_name}: "
                    "Uploaded successfully for admin review."
                )

        except PermissionError:

            if file_saved and file_path.exists():
                file_path.unlink()

            return False, [
                "Access denied. Student authorization failed."
            ]

        except sqlite3.IntegrityError:

            if file_saved and file_path.exists():
                file_path.unlink()

            messages.append(
                f"{original_name}: Duplicate or database constraint violation."
            )

        except Exception:

            if file_saved and file_path.exists():
                file_path.unlink()

            messages.append(
                f"{original_name}: Upload failed due to a server error."
            )

    return saved_count > 0, messages
