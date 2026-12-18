
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.db import get_connection
from document_processing.indexing_service import (
    index_approved_document,
    index_all_approved_documents
)
from vector_store.vector_store import get_collection


print("\n===== DOCUMENT INDEXING SERVICE TEST =====")

# Get configured admin account
with get_connection() as connection:

    admin = connection.execute("""
        SELECT id
        FROM users
        WHERE role = 'admin'
        LIMIT 1
    """).fetchone()

if not admin:

    print("Admin account not found.")
    sys.exit(1)

admin_user_id = admin["id"]

print("Admin identity verified.")

# Get approved documents
with get_connection() as connection:

    documents = connection.execute("""
        SELECT id, original_name, status, index_status
        FROM documents
        WHERE status = 'approved'
        ORDER BY id
    """).fetchall()


if not documents:

    print("No approved documents available for testing.")
    print("Please approve a test document first.")

else:

    print("\n===== APPROVED DOCUMENTS =====")

    for document in documents:

        print(
            f"ID: {document['id']} | "
            f"Name: {document['original_name']} | "
            f"Index Status: {document['index_status']}"
        )

    print("\n===== INDEXING ONE DOCUMENT =====")

    test_document = documents[0]

    result = index_approved_document(
        admin_user_id,
        test_document["id"]
    )

    print("Result:", result)

    print("\n===== CHROMADB RECORD COUNT =====")

    collection = get_collection()

    print("Total indexed chunks:", collection.count())

    print("\n===== DATABASE STATUS =====")

    with get_connection() as connection:

        updated_document = connection.execute("""
            SELECT id, original_name, status,
                   index_status, indexed_at, index_error
            FROM documents
            WHERE id = ?
        """, (test_document["id"],)).fetchone()

    if updated_document:
        print(dict(updated_document))

    if result["success"]:
        print("\nDOCUMENT INDEXING TEST PASSED!")

    else:
        print("\nDOCUMENT INDEXING FAILED!")
        print("Error:", result["message"])


print("\n===== BULK INDEXING FUNCTION CHECK =====")

# Check function import and admin authorization.
# Do not run bulk indexing here because it may process
# every eligible approved document.

print("Bulk indexing function imported successfully.")

try:

    index_all_approved_documents(-1)

except PermissionError:

    print(
        "Bulk indexing authorization check passed."
    )

else:

    raise AssertionError(
        "Invalid administrator ID was accepted."
    )

print("\nINDEXING SERVICE SECURITY CHECK PASSED!")
