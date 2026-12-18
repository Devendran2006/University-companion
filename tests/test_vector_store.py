
import sys
from pathlib import Path
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from vector_store.vector_store import (
    get_collection,
    add_chunks_to_vector_store,
    search_similar_chunks,
    delete_document_from_vector_store
)

from embeddings.embedding_service import generate_embeddings, generate_embedding


print("\n===== CHROMADB CONNECTION TEST =====")

collection = get_collection()
print("Collection name:", collection.name)
print("Existing records:", collection.count())


print("\n===== ADD DOCUMENT CHUNKS TEST =====")

chunks = [
    {
        "chunk_id": "test_doc_101_chunk_0",
        "document_id": 101,
        "user_id": 1,
        "document_name": "BDU Exam Notice",
        "file_type": "pdf",
        "page_number": 1,
        "sheet_name": None,
        "chunk_index": 0,
        "text": "The Bharathidasan University examination application deadline is December 18."
    },
    {
        "chunk_id": "test_doc_101_chunk_1",
        "document_id": 101,
        "user_id": 1,
        "document_name": "BDU Exam Notice",
        "file_type": "pdf",
        "page_number": 2,
        "sheet_name": None,
        "chunk_index": 1,
        "text": "Students should check the examination timetable before attending examinations."
    },
    {
        "chunk_id": "test_doc_102_chunk_0",
        "document_id": 102,
        "user_id": 1,
        "document_name": "BDU CS Syllabus",
        "file_type": "pdf",
        "page_number": 1,
        "sheet_name": None,
        "chunk_index": 0,
        "text": "Computer science students study Python programming and database management."
    }
]

texts = [chunk["text"] for chunk in chunks]
embeddings = generate_embeddings(texts)

added_count = add_chunks_to_vector_store(chunks, embeddings)

print("Chunks added:", added_count)
print("Total records:", collection.count())

assert added_count == 3


print("\n===== SEMANTIC SEARCH TEST =====")

question = "When is the examination application deadline?"
question_embedding = generate_embedding(question)

results = search_similar_chunks(question_embedding, top_k=3)

for result in results:
    print("\nChunk ID:", result["chunk_id"])
    print("Text:", result["text"])
    print("Metadata:", result["metadata"])
    print("Distance:", result["distance"])

assert len(results) > 0
assert results[0]["metadata"]["document_id"] == 101


print("\n===== DELETE DOCUMENT TEST =====")

delete_document_from_vector_store(101)

remaining_count = collection.count()

print("Records after deletion:", remaining_count)

assert remaining_count == 1

print("\nALL CHROMADB TESTS PASSED!")

