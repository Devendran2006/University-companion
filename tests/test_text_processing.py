
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from document_processing.text_processing import (
    clean_text,
    split_text_into_chunks,
    process_extracted_documents
)


# Test 1: Text cleaning
sample_text = """
    Bharathidasan    University


    Examination       Notification


    Important Dates
"""

cleaned = clean_text(sample_text)

print("\n===== TEXT CLEANING TEST =====")
print(cleaned)


# Test 2: Chunking
long_text = (
    "Bharathidasan University examination notification. "
    "Students should check the examination schedule. "
) * 30

chunks = split_text_into_chunks(long_text)

print("\n===== CHUNKING TEST =====")
print("Total characters:", len(long_text))
print("Total chunks:", len(chunks))

for index, chunk in enumerate(chunks):
    print(f"\nChunk {index + 1}")
    print("Length:", len(chunk))
    print("Text:", chunk[:100])


# Test 3: Metadata preservation
sample_documents = [
    {
        "document_id": 101,
        "user_id": 5,
        "document_name": "BDU Exam Notice.pdf",
        "file_type": ".pdf",
        "page_number": 2,
        "text": long_text
    }
]

processed = process_extracted_documents(sample_documents)

print("\n===== METADATA TEST =====")
print("Total processed chunks:", len(processed))

if processed:
    print("First chunk metadata:")
    print(processed[0])

    print("\nDocument name:", processed[0]["document_name"])
    print("Page number:", processed[0]["page_number"])
    print("Document ID:", processed[0]["document_id"])


# Final checks
assert cleaned
assert chunks
assert processed
assert processed[0]["document_id"] == 101
assert processed[0]["page_number"] == 2

print("\nALL TEXT PROCESSING TESTS PASSED!")
