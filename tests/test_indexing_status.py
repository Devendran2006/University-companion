
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from database.db import get_connection, initialize_database

initialize_database()

connection = get_connection()

columns = connection.execute(
    "PRAGMA table_info(documents)"
).fetchall()

column_names = [column[1] for column in columns]

print("===== DOCUMENT INDEXING STATUS TEST =====")

required_columns = [
    "index_status",
    "indexed_at",
    "index_error"
]

for column in required_columns:
    assert column in column_names, f"Missing column: {column}"
    print(f"{column}: Available")

print("\n===== EXISTING DOCUMENT STATUS =====")

documents = connection.execute("""
    SELECT id, original_name, status, index_status
    FROM documents
""").fetchall()

for document in documents:
    print(document)

connection.close()

print("\nALL INDEXING STATUS TESTS PASSED!")
