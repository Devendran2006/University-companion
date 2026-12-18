import base64
import shutil
import logging
from pathlib import Path

import streamlit as st

from database.db import get_connection
from auth.authorization import require_admin

from document_processing.indexing_service import (
    index_all_approved_documents
)


logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent

PENDING_DIR = BASE_DIR / "uploads" / "pending"
APPROVED_DIR = BASE_DIR / "uploads" / "approved"
REJECTED_DIR = BASE_DIR / "uploads" / "rejected"

ASSETS_DIR = BASE_DIR / "assets"


# --------------------------------------------------
# ADMIN UI STYLING
# (Global theme lives in app.py; only admin-specific rules here)
# --------------------------------------------------

def apply_admin_styles():

    st.markdown("""
    <style>
    .admin-doc-title {
        color: #0f2a5c;
        font-size: 18px;
        font-weight: 800;
        margin-bottom: 6px;
    }

    .admin-section-title {
        color: #0f2a5c;
        font-size: 19px;
        font-weight: 800;
        margin: 22px 0 10px;
    }
    </style>
    """, unsafe_allow_html=True)


def admin_heading(title, subtitle):
    st.markdown(
        f'<div class="admin-heading">{title}</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        f'<div class="admin-subheading">{subtitle}</div>',
        unsafe_allow_html=True
    )


def sidebar_logo_html():
    logo_path = ASSETS_DIR / "bdu_logo.png"

    if logo_path.exists():
        encoded = base64.b64encode(logo_path.read_bytes()).decode()
        return f'<img src="data:image/png;base64,{encoded}" alt="BDU">'

    return '<div class="sb-emoji">🎓</div>'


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
# DATABASE QUERIES
# --------------------------------------------------

def get_pending_documents(user_id):

    require_admin(user_id)

    with get_connection() as conn:

        documents = conn.execute("""
            SELECT
                d.id,
                d.user_id,
                d.original_name,
                d.stored_name,
                d.file_type,
                d.file_size,
                d.uploaded_at,
                u.name,
                u.email,
                u.department
            FROM documents d
            JOIN users u ON d.user_id = u.id
            WHERE d.status = 'pending'
            ORDER BY d.uploaded_at ASC
        """).fetchall()

    return documents


def get_approved_documents(user_id):

    require_admin(user_id)

    with get_connection() as conn:

        documents = conn.execute("""
            SELECT
                d.id,
                d.original_name,
                d.file_type,
                d.status,
                d.index_status,
                d.indexed_at,
                d.index_error,
                u.name,
                u.email
            FROM documents d
            JOIN users u ON d.user_id = u.id
            WHERE d.status = 'approved'
            ORDER BY d.uploaded_at DESC
        """).fetchall()

    return documents


def get_rejected_count(user_id):

    require_admin(user_id)

    with get_connection() as conn:

        result = conn.execute("""
            SELECT COUNT(*)
            FROM documents
            WHERE status = 'rejected'
        """).fetchone()

    return result[0]


# --------------------------------------------------
# APPROVE / REJECT DOCUMENT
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
                PENDING_DIR,
                owner_id,
                stored_name
            )

            if not source_path.is_file():
                return False, "Uploaded file could not be found."

            destination_dir = (
                APPROVED_DIR
                if new_status == "approved"
                else REJECTED_DIR
            )

            destination_path = get_safe_document_path(
                destination_dir,
                owner_id,
                stored_name
            )

            destination_path.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            if destination_path.exists():
                return False, "Destination file already exists."

            shutil.move(
                str(source_path),
                str(destination_path)
            )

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
                raise RuntimeError(
                    "Document status could not be updated."
                )

        return True, f"Document {new_status} successfully."

    except Exception:

        logger.exception(
            "Document status update failed for document ID %s",
            document_id
        )

        if (
            file_moved
            and destination_path is not None
            and source_path is not None
        ):

            try:

                if destination_path.exists() and not source_path.exists():

                    source_path.parent.mkdir(
                        parents=True,
                        exist_ok=True
                    )

                    shutil.move(
                        str(destination_path),
                        str(source_path)
                    )

            except Exception:

                logger.exception(
                    "Unable to restore document file after failure."
                )

        return False, "Unable to update document status."


# --------------------------------------------------
# ADMIN SIDEBAR
# --------------------------------------------------

def render_admin_sidebar(user):

    with st.sidebar:

        st.markdown(
            f"""
            <div class="sb-brand">
                {sidebar_logo_html()}
                <div class="sb-title">University Companion</div>
                <div class="sb-sub">ADMINISTRATION PANEL</div>
            </div>
            """,
            unsafe_allow_html=True
        )

        st.divider()

        pages = [
            ("📊", "Overview"),
            ("📥", "Pending Review"),
            ("📚", "Approved Documents"),
            ("⚙️", "Document Indexing")
        ]

        current_page = st.session_state.get("admin_page", "Overview")

        for icon, page in pages:

            if st.button(
                f"{icon}  {page}",
                key=f"admin_nav_{page}",
                use_container_width=True,
                type="primary" if page == current_page else "secondary"
            ):
                st.session_state.admin_page = page
                st.rerun()

        st.divider()

        admin_name = user.get("name", "Admin")
        initial = (admin_name[:1] or "A").upper()

        st.markdown(
            f"""
            <div class="sb-user">
                <div class="sb-avatar">{initial}</div>
                <div>
                    <div class="sb-name">{admin_name}</div>
                    <div class="sb-mail">Administrator<br>
                    {user.get("email", "")}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

        if st.button(
            "↪ Logout",
            key="admin_logout",
            use_container_width=True
        ):
            st.session_state.user = None
            st.session_state.admin_page = "Overview"
            st.rerun()


# --------------------------------------------------
# LOAD ADMIN DASHBOARD DATA
# --------------------------------------------------

def load_dashboard_data(user_id):

    pending_documents = get_pending_documents(user_id)
    approved_documents = get_approved_documents(user_id)
    rejected_count = get_rejected_count(user_id)

    indexed_count = sum(
        1 for document in approved_documents
        if document["index_status"] == "indexed"
    )

    processing_count = sum(
        1 for document in approved_documents
        if document["index_status"] == "processing"
    )

    failed_count = sum(
        1 for document in approved_documents
        if document["index_status"] == "failed"
    )

    return {
        "pending": pending_documents,
        "approved": approved_documents,
        "rejected_count": rejected_count,
        "indexed_count": indexed_count,
        "processing_count": processing_count,
        "failed_count": failed_count
    }


# --------------------------------------------------
# OVERVIEW PAGE
# --------------------------------------------------

def show_overview_page(user, data):

    admin_heading(
        "🛡️ Admin Dashboard",
        "Manage university documents, student contributions and indexing."
    )

    st.markdown(
        """
        <div class="admin-banner">
            <div>
                <h2>Welcome to the Administration Panel 👋</h2>
                <p>Review student uploads, manage approved resources and
                maintain the university knowledge base.</p>
            </div>
            <div class="banner-bot"><div class="bot">🤖</div></div>
        </div>
        """,
        unsafe_allow_html=True
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Pending Review", len(data["pending"]))
    col2.metric("Approved", len(data["approved"]))
    col3.metric("Rejected", data["rejected_count"])
    col4.metric("Indexed", data["indexed_count"])

    st.markdown(
        '<div class="admin-section-title">Indexing Overview</div>',
        unsafe_allow_html=True
    )

    index1, index2, index3 = st.columns(3)

    index1.metric("Indexed", data["indexed_count"])
    index2.metric("Processing", data["processing_count"])
    index3.metric("Failed", data["failed_count"])

    st.markdown(
        '<div class="admin-section-title">Recent Student Uploads</div>',
        unsafe_allow_html=True
    )

    if not data["pending"]:
        st.success("There are no pending student uploads.")
    else:

        for document in data["pending"][:5]:

            with st.container(border=True):

                info_col, action_col = st.columns([4, 1])

                with info_col:
                    st.markdown(f"**📄 {document['original_name']}**")
                    st.caption(
                        f"Uploaded by {document['name']} · "
                        f"{document['department']}"
                    )
                    st.caption(
                        f"Submitted: {document['uploaded_at']}"
                    )

                with action_col:
                    if st.button(
                        "Review Document",
                        key=f"overview_review_{document['id']}",
                        use_container_width=True
                    ):
                        st.session_state.admin_page = "Pending Review"
                        st.rerun()


# --------------------------------------------------
# PENDING REVIEW PAGE
# --------------------------------------------------

def show_pending_page(user, pending_documents):

    user_id = user["id"]

    admin_heading(
        "📥 Pending Student Documents",
        "Review student-submitted documents before adding them to the shared knowledge base."
    )

    st.metric("Waiting for Review", len(pending_documents))

    if not pending_documents:
        st.success("All student uploads have been reviewed.")
        return

    for document in pending_documents:

        document_id = document["id"]
        owner_id = document["user_id"]
        original_name = document["original_name"]
        stored_name = document["stored_name"]

        with st.container(border=True):

            st.markdown(
                f'<div class="admin-doc-title">📄 {original_name}</div>',
                unsafe_allow_html=True
            )

            info1, info2 = st.columns(2)

            with info1:
                st.write(f"**Student:** {document['name']}")
                st.write(f"**Email:** {document['email']}")
                st.write(f"**Department:** {document['department']}")

            with info2:
                st.write(f"**File type:** {document['file_type']}")
                st.write(
                    f"**File size:** "
                    f"{document['file_size'] / (1024 * 1024):.2f} MB"
                )
                st.write(f"**Uploaded:** {document['uploaded_at']}")
                st.write(f"**Document ID:** {document_id}")

            try:

                source_path = get_safe_document_path(
                    PENDING_DIR,
                    owner_id,
                    stored_name
                )

                if source_path.is_file():

                    with open(source_path, "rb") as file:
                        file_data = file.read()

                    st.download_button(
                        label="⬇ Download Document for Review",
                        data=file_data,
                        file_name=original_name,
                        key=f"download_{document_id}",
                        use_container_width=True
                    )

                else:
                    st.warning("Uploaded file is missing.")

            except ValueError:

                logger.warning(
                    "Unsafe stored path for document ID %s",
                    document_id
                )

                st.error("Document path validation failed.")

            approve_col, reject_col = st.columns(2)

            with approve_col:

                if st.button(
                    "✅ Approve Document",
                    key=f"approve_{document_id}",
                    use_container_width=True,
                    type="primary"
                ):

                    try:
                        success, message = update_document_status(
                            user_id,
                            document_id,
                            "approved"
                        )

                        if success:
                            st.success(message)
                            st.rerun()
                        else:
                            st.error(message)

                    except Exception:
                        logger.exception("Document approval failed.")
                        st.error("Unable to approve this document.")

            with reject_col:

                if st.button(
                    "❌ Reject Document",
                    key=f"reject_{document_id}",
                    use_container_width=True
                ):

                    try:
                        success, message = update_document_status(
                            user_id,
                            document_id,
                            "rejected"
                        )

                        if success:
                            st.warning(message)
                            st.rerun()
                        else:
                            st.error(message)

                    except Exception:
                        logger.exception("Document rejection failed.")
                        st.error("Unable to reject this document.")


# --------------------------------------------------
# APPROVED DOCUMENTS PAGE
# --------------------------------------------------

def show_approved_page(approved_documents):

    admin_heading(
        "📚 Approved Documents",
        "View approved university resources and their indexing status."
    )

    if not approved_documents:
        st.info("No approved documents available.")
        return

    for document in approved_documents:

        with st.container(border=True):

            st.markdown(
                f'<div class="admin-doc-title">📄 '
                f'{document["original_name"]}</div>',
                unsafe_allow_html=True
            )

            col1, col2 = st.columns(2)

            with col1:
                st.caption(f"Document ID: {document['id']}")
                st.write(f"**Uploader:** {document['name']}")
                st.write(f"**Email:** {document['email']}")

            with col2:
                st.write(f"**File type:** {document['file_type']}")

                status = document["index_status"]

                if status == "indexed":
                    st.success("Index Status: Indexed")

                elif status == "processing":
                    st.info("Index Status: Processing")

                elif status == "failed":
                    st.error("Index Status: Failed")

                else:
                    st.warning("Index Status: Not Indexed")

            if document["index_error"]:
                st.caption(
                    f"Indexing error: {document['index_error']}"
                )

            if document["indexed_at"]:
                st.caption(
                    f"Indexed at: {document['indexed_at']}"
                )


# --------------------------------------------------
# DOCUMENT INDEXING PAGE
# --------------------------------------------------

def show_indexing_page(user, approved_documents):

    user_id = user["id"]

    admin_heading(
        "⚙️ Document Indexing",
        "Extract text, generate embeddings and add approved documents to the RAG knowledge base."
    )

    eligible_documents = [
        document for document in approved_documents
        if document["index_status"] in ("not_indexed", "failed")
    ]

    indexed_documents = [
        document for document in approved_documents
        if document["index_status"] == "indexed"
    ]

    col1, col2, col3 = st.columns(3)

    col1.metric("Ready for Indexing", len(eligible_documents))
    col2.metric("Already Indexed", len(indexed_documents))
    col3.metric("Total Approved", len(approved_documents))

    st.markdown(
        '<div class="admin-section-title">'
        'Documents waiting for indexing</div>',
        unsafe_allow_html=True
    )

    if eligible_documents:

        for document in eligible_documents:

            with st.container(border=True):
                st.markdown(f"**📄 {document['original_name']}**")
                st.caption(
                    f"Document ID: {document['id']} · "
                    f"Uploader: {document['name']}"
                )

                if document["index_status"] == "failed":
                    st.error("Previous indexing attempt failed.")

                    if document["index_error"]:
                        st.caption(document["index_error"])

    else:
        st.success("All approved documents are already indexed.")

    if eligible_documents:

        st.warning(
            "Indexing will process eligible approved documents "
            "and update the shared RAG knowledge base."
        )

        if st.button(
            "🚀 Process Approved Documents",
            type="primary",
            use_container_width=True
        ):

            try:
                # Verify administrator permission again before indexing.
                require_admin(user_id)

                with st.spinner(
                    "Extracting text, generating embeddings and indexing..."
                ):

                    results = index_all_approved_documents(user_id)

                st.markdown(
                    '<div class="admin-section-title">'
                    'Indexing Results</div>',
                    unsafe_allow_html=True
                )

                success_count = 0
                failure_count = 0

                for result in results:

                    if result["success"]:
                        success_count += 1

                        st.success(
                            f"Document ID {result['document_id']}: "
                            f"{result['message']} "
                            f"Chunks: {result.get('chunks_indexed', 0)}"
                        )

                    else:
                        failure_count += 1

                        st.error(
                            f"Document ID {result.get('document_id')}: "
                            f"{result['message']}"
                        )

                result_col1, result_col2 = st.columns(2)

                result_col1.metric("Successfully Indexed", success_count)
                result_col2.metric("Failed", failure_count)

                st.info(
                    "Refresh the dashboard to view the latest indexing statuses."
                )

            except Exception:
                logger.exception("Document indexing failed.")
                st.error("Document indexing failed. Please try again.")


# --------------------------------------------------
# MAIN ADMIN DASHBOARD
# --------------------------------------------------

def show_admin_dashboard(user):

    if not isinstance(user, dict):
        st.error("Access denied.")
        return

    user_id = user.get("id")

    try:
        require_admin(user_id)

    except PermissionError:
        st.error("Access denied. Admin permission required.")
        return

    if "admin_page" not in st.session_state:
        st.session_state.admin_page = "Overview"

    apply_admin_styles()
    render_admin_sidebar(user)

    try:
        data = load_dashboard_data(user_id)

    except Exception:
        logger.exception("Unable to load admin dashboard.")
        st.error("Unable to load dashboard information.")
        return

    current_page = st.session_state.admin_page

    if current_page == "Overview":
        show_overview_page(user, data)

    elif current_page == "Pending Review":
        show_pending_page(
            user,
            data["pending"]
        )

    elif current_page == "Approved Documents":
        show_approved_page(
            data["approved"]
        )

    elif current_page == "Document Indexing":
        show_indexing_page(
            user,
            data["approved"]
        )

    else:
        st.session_state.admin_page = "Overview"
        st.rerun()
