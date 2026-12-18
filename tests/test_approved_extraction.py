
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.db import get_connection
from document_processing.extraction_service import extract_document


def main():

    with get_connection() as conn:
        documents = conn.execute("""
            SELECT id, user_id, stored_name, original_name
            FROM documents
            WHERE status = 'approved'
            ORDER BY id DESC
        """).fetchall()

    if not documents:
        print("No approved documents found.")
        print("Upload a document and approve it through Admin Dashboard.")
        return

    print("\n===== APPROVED DOCUMENT EXTRACTION =====")

    for doc in documents:

        document_id, user_id, stored_name, original_name = doc

        print(f"\nDocument: {original_name}")
        print(f"Document ID: {document_id}")

        try:
            results = extract_document(
                document_id=document_id,
                user_id=user_id,
                stored_name=stored_name,
                file_type=Path(stored_name).suffix.lower()
            )

            if not results:
                print("No text extracted.")
                continue

            for item in results:
                print("\nPage / Sheet:", item.get(
                    "page_number",
                    item.get("sheet_name", "N/A")
                ))
                print("Extracted text:")
                print(item["text"][:1000])

            print("STATUS: SUCCESS")

        except Exception as error:
            print("STATUS: FAILED")
            print("Reason:", error)

    print("\n===== EXTRACTION FINISHED =====")


if __name__ == "__main__":
    main()
