
from database.db import get_connection
from auth.authorization import require_admin

from document_processing.extraction_service import extract_document
from document_processing.text_processing import process_extracted_documents
from embeddings.embedding_service import generate_embeddings

from vector_store.vector_store import (
    add_chunks_to_vector_store,
    delete_document_from_vector_store
)


def _update_index_status(document_id, status, error=None):
    """Internal helper to update indexing status."""

    with get_connection() as conn:

        if status == "indexed":

            conn.execute("""
                UPDATE documents
                SET index_status = ?,
                    indexed_at = CURRENT_TIMESTAMP,
                    index_error = NULL
                WHERE id = ?
                  AND status = 'approved'
            """, (status, document_id))

        else:

            conn.execute("""
                UPDATE documents
                SET index_status = ?,
                    index_error = ?
                WHERE id = ?
            """, (status, error, document_id))


def _claim_document(document_id):
    """
    Atomically claim an approved document for indexing.
    Prevents duplicate concurrent indexing.
    """

    with get_connection() as conn:

        conn.execute("BEGIN IMMEDIATE")

        document = conn.execute("""
            SELECT id, user_id, original_name, stored_name,
                   file_type, status, index_status
            FROM documents
            WHERE id = ?
        """, (document_id,)).fetchone()

        if document is None:
            return None, "Document not found."

        if document["status"] != "approved":
            return None, "Only approved documents can be indexed."

        if document["index_status"] == "indexed":
            return None, "Document is already indexed."

        if document["index_status"] == "processing":
            return None, "Document is already being processed."

        if document["index_status"] not in ("not_indexed", "failed"):
            return None, "Document is not eligible for indexing."

        cursor = conn.execute("""
            UPDATE documents
            SET index_status = 'processing',
                index_error = NULL
            WHERE id = ?
              AND status = 'approved'
              AND index_status IN ('not_indexed', 'failed')
        """, (document_id,))

        if cursor.rowcount != 1:
            return None, "Document could not be claimed for indexing."

        return document, None


def index_approved_document(admin_user_id, document_id):
    """
    Securely extract, chunk, embed and index one approved document.

    Only an authenticated administrator can perform this operation.
    """

    # Verify administrator identity from database
    require_admin(admin_user_id)

    if (
        isinstance(document_id, bool)
        or not isinstance(document_id, int)
        or document_id <= 0
    ):
        return {
            "success": False,
            "message": "Invalid document ID."
        }

    # Atomically claim document
    document, error_message = _claim_document(document_id)

    if document is None:

        already_indexed = (
            error_message == "Document is already indexed."
        )

        return {
            "success": already_indexed,
            "document_id": document_id,
            "message": error_message
        }

    try:

        # 1. Extract text from approved document
        extracted_documents = extract_document(
            document_id=document["id"],
            user_id=document["user_id"],
            stored_name=document["stored_name"],
            file_type=document["file_type"]
        )

        if not extracted_documents:
            raise ValueError(
                "No text could be extracted from the document."
            )

        # 2. Clean text and split into chunks
        chunks = process_extracted_documents(
            extracted_documents
        )

        if not chunks:
            raise ValueError(
                "No text chunks were generated."
            )

        # 3. Generate embeddings
        texts = [
            chunk["text"]
            for chunk in chunks
        ]

        embeddings = generate_embeddings(texts)

        if len(embeddings) != len(chunks):
            raise ValueError(
                "Embedding count does not match chunk count."
            )

        # 4. Store chunks and embeddings in ChromaDB
        added_count = add_chunks_to_vector_store(
            chunks,
            embeddings
        )

        if added_count != len(chunks):
            raise ValueError(
                "Not all chunks were indexed."
            )

        # 5. Mark document as indexed
        _update_index_status(
            document_id,
            "indexed"
        )

        return {
            "success": True,
            "document_id": document_id,
            "chunks_indexed": added_count,
            "message": "Document indexed successfully."
        }

    except Exception as error:

        # Remove partially indexed records
        try:

            delete_document_from_vector_store(
                document_id
            )

        except Exception:

            pass

        # Record failure
        try:

            _update_index_status(
                document_id,
                "failed",
                str(error)[:1000]
            )

        except Exception:

            pass

        return {
            "success": False,
            "document_id": document_id,
            "message": "Document indexing failed. Check server logs."
        }


def index_all_approved_documents(admin_user_id):
    """
    Index all eligible approved documents.

    Administrator authorization is mandatory.
    """

    # Verify administrator before retrieving documents
    require_admin(admin_user_id)

    with get_connection() as conn:

        documents = conn.execute("""
            SELECT id
            FROM documents
            WHERE status = 'approved'
              AND index_status IN ('not_indexed', 'failed')
            ORDER BY id
        """).fetchall()

    results = []

    for document in documents:

        result = index_approved_document(
            admin_user_id,
            document["id"]
        )

        results.append(result)

    return results
