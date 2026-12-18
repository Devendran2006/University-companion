
import sys
from pathlib import Path
from collections import Counter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.db import get_connection, initialize_database
from vector_store.vector_store import get_collection


def run_consistency_audit():
    print("\n===== DATABASE & CHROMADB CONSISTENCY AUDIT =====")

    initialize_database()

    connection = get_connection()
    collection = get_collection()

    try:
        # Read SQLite document records
        documents = connection.execute("""
            SELECT id, original_name, status, index_status
            FROM documents
        """).fetchall()

        document_map = {
            int(row["id"]): {
                "name": row["original_name"],
                "status": row["status"],
                "index_status": row["index_status"]
            }
            for row in documents
        }

        # Read all ChromaDB chunk metadata
        chroma_data = collection.get(
            include=["metadatas"]
        )

        chroma_ids = chroma_data.get("ids", [])
        chroma_metadatas = chroma_data.get("metadatas", [])

        chroma_counts = Counter()
        invalid_chunks = []

        for chunk_id, metadata in zip(chroma_ids, chroma_metadatas):
            if not metadata or "document_id" not in metadata:
                invalid_chunks.append(chunk_id)
                continue

            document_id = int(metadata["document_id"])
            chroma_counts[document_id] += 1

        print("\n===== SQLITE DOCUMENTS =====")
        print("Total documents:", len(document_map))

        expected_documents = {
            doc_id
            for doc_id, data in document_map.items()
            if data["status"] == "approved"
            and data["index_status"] == "indexed"
        }

        print("Approved and indexed:", len(expected_documents))

        print("\n===== CHROMADB DETAILS =====")
        print("Total chunks:", len(chroma_ids))
        print("Documents with chunks:", len(chroma_counts))

        missing_documents = []
        missing_chunks = []

        for doc_id in sorted(expected_documents):
            count = chroma_counts.get(doc_id, 0)

            if count == 0:
                missing_documents.append(doc_id)

            print(
                f"Document ID {doc_id}: "
                f"{count} chunks in ChromaDB"
            )

        # Find ChromaDB records without a matching SQLite document
        orphan_documents = sorted(
            doc_id
            for doc_id in chroma_counts
            if doc_id not in document_map
        )

        # Find chunks belonging to documents not marked
        # approved and indexed in SQLite
        unexpected_documents = sorted(
            doc_id
            for doc_id in chroma_counts
            if doc_id in document_map
            and doc_id not in expected_documents
        )

        print("\n===== CONSISTENCY RESULTS =====")
        print("Documents missing from ChromaDB:", missing_documents)
        print("Orphan ChromaDB document IDs:", orphan_documents)
        print("Unexpected document IDs:", unexpected_documents)
        print("Chunks with invalid metadata:", invalid_chunks)

        if (
            not missing_documents
            and not invalid_chunks
            and not orphan_documents
            and not unexpected_documents
        ):
            print("\nCONSISTENCY AUDIT PASSED!")
        else:
            print("\nCONSISTENCY ISSUES FOUND.")
            print("Review the results before making any changes.")

    finally:
        connection.close()


if __name__ == "__main__":
    run_consistency_audit()

