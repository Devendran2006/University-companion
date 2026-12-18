"""
Framework-independent helpers for the web UI.

Admin queries, approve/reject logic and document lookups are copied
unchanged from admin_dashboard.py / source_preview_service.py, minus
every Streamlit call.
"""

import shutil
import logging
from pathlib import Path

from database.db import get_connection
from auth.authorization import require_admin

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent

PENDING_DIR = BASE_DIR / "uploads" / "pending"
APPROVED_DIR = BASE_DIR / "uploads" / "approved"
REJECTED_DIR = BASE_DIR / "uploads" / "rejected"


# --------------------------------------------------
# SAFE DOCUMENT PATH
# --------------------------------------------------

def get_safe_document_path(base_dir, owner_id, stored_name):
    """Resolve a document path while preventing path traversal."""

    if not isinstance(stored_name, str) or not stored_name:
        raise ValueError("Invalid stored filename.")

    filename = Path(stored_name)

    if (
        filename.name != stored_name
        or stored_name in (".", "..")
        or "/" in stored_name
        or "\\" in stored_name
    ):
        raise ValueError("Unsafe document filename.")

    base_path = base_dir.resolve()

    document_path = (
        base_path / str(owner_id) / stored_name
    ).resolve()

    if not document_path.is_relative_to(base_path):
        raise ValueError("Invalid document path.")

    return document_path


# --------------------------------------------------
# ADMIN QUERIES
# --------------------------------------------------

def get_pending_documents(user_id):

    require_admin(user_id)

    with get_connection() as conn:
        rows = conn.execute("""
            SELECT
                d.id, d.user_id, d.original_name, d.stored_name,
                d.file_type, d.file_size, d.uploaded_at,
                u.name, u.email, u.department
            FROM documents d
            JOIN users u ON d.user_id = u.id
            WHERE d.status = 'pending'
            ORDER BY d.uploaded_at ASC
        """).fetchall()

    return [dict(row) for row in rows]


def get_approved_documents(user_id):

    require_admin(user_id)

    with get_connection() as conn:
        rows = conn.execute("""
            SELECT
                d.id, d.original_name, d.file_type, d.status,
                d.index_status, d.indexed_at, d.index_error,
                u.name, u.email
            FROM documents d
            JOIN users u ON d.user_id = u.id
            WHERE d.status = 'approved'
            ORDER BY d.uploaded_at DESC
        """).fetchall()

    return [dict(row) for row in rows]


def get_rejected_count(user_id):

    require_admin(user_id)

    with get_connection() as conn:
        result = conn.execute("""
            SELECT COUNT(*) FROM documents WHERE status = 'rejected'
        """).fetchone()

    return result[0]


def load_dashboard_data(user_id):

    pending = get_pending_documents(user_id)
    approved = get_approved_documents(user_id)
    rejected_count = get_rejected_count(user_id)

    def count(status):
        return sum(1 for d in approved if d["index_status"] == status)

    return {
        "pending": pending,
        "approved": approved,
        "rejected_count": rejected_count,
        "indexed_count": count("indexed"),
        "processing_count": count("processing"),
        "failed_count": count("failed"),
    }


def get_pending_document(admin_user_id, document_id):
    """Return one pending document row (for the admin download)."""

    require_admin(admin_user_id)

    with get_connection() as conn:
        row = conn.execute("""
            SELECT id, user_id, original_name, stored_name
            FROM documents
            WHERE id = ? AND status = 'pending'
        """, (document_id,)).fetchone()

    return dict(row) if row else None


# --------------------------------------------------
# APPROVE / REJECT DOCUMENT (unchanged logic)
# --------------------------------------------------

def update_document_status(user_id, document_id, new_status):
    """Securely approve or reject a pending document."""

    require_admin(user_id)

    if (
        isinstance(document_id, bool)
        or not isinstance(document_id, int)
        or document_id <= 0
    ):
        return False, "Invalid document ID."

    if new_status not in ("approved", "rejected"):
        return False, "Invalid document status."

    source_path = None
    destination_path = None
    file_moved = False

    try:

        with get_connection() as conn:

            conn.execute("BEGIN IMMEDIATE")

            document = conn.execute("""
                SELECT user_id, stored_name, status
                FROM documents
                WHERE id = ?
            """, (document_id,)).fetchone()

            if not document:
                return False, "Document not found."

            owner_id = document["user_id"]
            stored_name = document["stored_name"]

            if document["status"] != "pending":
                return False, "This document has already been reviewed."

            source_path = get_safe_document_path(
                PENDING_DIR, owner_id, stored_name
            )

            if not source_path.is_file():
                return False, "Uploaded file could not be found."

            destination_dir = (
                APPROVED_DIR if new_status == "approved" else REJECTED_DIR
            )

            destination_path = get_safe_document_path(
                destination_dir, owner_id, stored_name
            )

            destination_path.parent.mkdir(parents=True, exist_ok=True)

            if destination_path.exists():
                return False, "Destination file already exists."

            shutil.move(str(source_path), str(destination_path))

            file_moved = True

            cursor = conn.execute("""
                UPDATE documents
                SET status = ?,
                    index_status = 'not_indexed',
                    indexed_at = NULL,
                    index_error = NULL
                WHERE id = ?
                  AND status = 'pending'
            """, (new_status, document_id))

            if cursor.rowcount != 1:
                raise RuntimeError("Document status could not be updated.")

        return True, f"Document {new_status} successfully."

    except Exception:

        logger.exception(
            "Document status update failed for document ID %s", document_id
        )

        if (
            file_moved
            and destination_path is not None
            and source_path is not None
        ):
            try:
                if destination_path.exists() and not source_path.exists():
                    source_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(destination_path), str(source_path))
            except Exception:
                logger.exception(
                    "Unable to restore document file after failure."
                )

        return False, "Unable to update document status."


# --------------------------------------------------
# STUDENT QUERIES
# --------------------------------------------------

def get_user_documents(user_id):
    """Documents uploaded by one student (for the upload page list)."""

    with get_connection() as conn:
        rows = conn.execute("""
            SELECT id, original_name, file_type, file_size,
                   status, uploaded_at
            FROM documents
            WHERE user_id = ?
            ORDER BY uploaded_at DESC, id DESC
        """, (user_id,)).fetchall()

    return [dict(row) for row in rows]


# --------------------------------------------------
# APPROVED DOCUMENT LOOKUP (from source_preview_service)
# --------------------------------------------------

def get_approved_document(document_id):

    with get_connection() as conn:
        document = conn.execute("""
            SELECT id, user_id, original_name, stored_name,
                   file_type, status
            FROM documents
            WHERE id = ? AND status = 'approved'
        """, (document_id,)).fetchone()

    return dict(document) if document else None


def get_approved_file_path(document):
    """Safe path to an approved file, or None if it does not exist."""

    try:
        path = get_safe_document_path(
            APPROVED_DIR, document["user_id"], document["stored_name"]
        )
    except ValueError:
        return None

    return path if path.is_file() else None
