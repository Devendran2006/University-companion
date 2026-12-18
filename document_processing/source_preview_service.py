
from pathlib import Path

import streamlit as st
import pymupdf

from PIL import Image

from database.db import get_connection


# ==========================================
# PROJECT PATHS
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

APPROVED_DIR = PROJECT_ROOT / "uploads" / "approved"


# ==========================================
# GET APPROVED DOCUMENT DETAILS
# ==========================================

def get_approved_document(document_id):

    with get_connection() as conn:

        document = conn.execute(
            """
            SELECT
                id,
                user_id,
                original_name,
                stored_name,
                file_type,
                status
            FROM documents
            WHERE id = ?
            AND status = 'approved'
            """,
            (document_id,)
        ).fetchone()

    if not document:
        return None

    return dict(document)


# ==========================================
# GET DOCUMENT FILE PATH
# ==========================================

def get_document_path(document):

    file_path = (
        APPROVED_DIR
        / str(document["user_id"])
        / document["stored_name"]
    )

    if not file_path.is_file():
        return None

    return file_path


# ==========================================
# PDF PREVIEW
# ==========================================

def show_pdf_preview(file_path, document, source, key_suffix):

    try:

        with pymupdf.open(str(file_path)) as pdf:

            total_pages = len(pdf)

            if total_pages == 0:

                st.warning("This PDF contains no pages.")
                return

            source_page = source.get("page_number")

            if (
                isinstance(source_page, int)
                and 1 <= source_page <= total_pages
            ):
                default_page = source_page
            else:
                default_page = 1

            st.caption(
                f"Total pages: {total_pages}"
            )

            selected_page = st.number_input(
                "Select PDF page",
                min_value=1,
                max_value=total_pages,
                value=default_page,
                step=1,
                key=(
                    f"source_page_"
                    f"{document['id']}_"
                    f"{key_suffix}"
                )
            )

            page = pdf.load_page(
                int(selected_page) - 1
            )

            pixmap = page.get_pixmap(
                matrix=pymupdf.Matrix(1.5, 1.5),
                alpha=False
            )

            image_bytes = pixmap.tobytes("png")

            st.image(
                image_bytes,
                caption=(
                    f"{document['original_name']} "
                    f"- Page {selected_page}"
                ),
                use_container_width=True
            )

    except Exception as error:

        st.error(
            f"Unable to preview PDF: {error}"
        )


# ==========================================
# IMAGE PREVIEW
# ==========================================

def show_image_preview(file_path, document):

    try:

        with Image.open(file_path) as image:

            st.image(
                image.copy(),
                caption=document["original_name"],
                use_container_width=True
            )

    except Exception as error:

        st.error(
            f"Unable to preview image: {error}"
        )


# ==========================================
# TEXT FILE PREVIEW
# ==========================================

def show_text_preview(file_path, document, key_suffix):

    try:

        try:

            content = file_path.read_text(
                encoding="utf-8-sig"
            )

        except UnicodeDecodeError:

            content = file_path.read_text(
                encoding="cp1252"
            )

        st.text_area(
            "Document Content",
            value=content,
            height=300,
            disabled=True,
            key=(
                f"source_text_"
                f"{document['id']}_"
                f"{key_suffix}"
            )
        )

    except Exception as error:

        st.error(
            f"Unable to preview text file: {error}"
        )


# ==========================================
# DOCUMENT DOWNLOAD
# ==========================================

def show_download_option(file_path, document, key_suffix):

    try:

        with open(file_path, "rb") as file:

            file_bytes = file.read()

        st.download_button(
            label="⬇️ Download Original Document",
            data=file_bytes,
            file_name=document["original_name"],
            mime="application/octet-stream",
            key=(
                f"source_download_"
                f"{document['id']}_"
                f"{key_suffix}"
            )
        )

    except Exception as error:

        st.error(
            f"Unable to download document: {error}"
        )


# ==========================================
# MAIN SOURCE PREVIEW FUNCTION
# ==========================================

def show_source_preview(source, key_suffix="default"):

    if not source:

        st.warning("Source information is unavailable.")
        return

    document_id = source.get("document_id")

    if not document_id:

        st.warning(
            "Document ID is missing from source metadata."
        )
        return

    # --------------------------------------
    # GET APPROVED DOCUMENT
    # --------------------------------------

    document = get_approved_document(document_id)

    if not document:

        st.warning(
            "This document is unavailable or not approved."
        )
        return

    # --------------------------------------
    # GET FILE PATH
    # --------------------------------------

    file_path = get_document_path(document)

    if not file_path:

        st.error(
            "Original document file could not be found."
        )
        return

    original_name = document["original_name"]

    extension = Path(original_name).suffix.lower()

    st.caption(
        f"Source document: {original_name}"
    )

    # --------------------------------------
    # PDF
    # --------------------------------------

    if extension == ".pdf":

        show_pdf_preview(
            file_path,
            document,
            source,
            key_suffix
        )

    # --------------------------------------
    # IMAGE
    # --------------------------------------

    elif extension in [".png", ".jpg", ".jpeg"]:

        show_image_preview(
            file_path,
            document
        )

    # --------------------------------------
    # TEXT
    # --------------------------------------

    elif extension == ".txt":

        show_text_preview(
            file_path,
            document,
            key_suffix
        )

    # --------------------------------------
    # DOCX / XLSX / OTHER FILES
    # --------------------------------------

    else:

        st.info(
            "Inline preview is not available for this "
            "file format. You can download the original file."
        )

        show_download_option(
            file_path,
            document,
            key_suffix
        )
