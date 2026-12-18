
import chromadb
from pathlib import Path

# Persistent ChromaDB storage location
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHROMA_DB_PATH = PROJECT_ROOT / "chroma_db"

COLLECTION_NAME = "bdu_university_documents"

_client = None
_collection = None


def get_chroma_client():
    """Create or reuse persistent ChromaDB client."""
    global _client

    if _client is None:
        CHROMA_DB_PATH.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(
            path=str(CHROMA_DB_PATH)
        )

    return _client


def get_collection():
    """Create or retrieve the BDU document collection."""
    global _collection

    if _collection is None:
        client = get_chroma_client()

        _collection = client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"}
        )

    return _collection


def add_chunks_to_vector_store(chunks, embeddings):
    """Store approved document chunks and their embeddings."""

    if len(chunks) != len(embeddings):
        raise ValueError("Chunks and embeddings count must match.")

    if not chunks:
        return 0

    collection = get_collection()

    ids = []
    documents = []
    metadatas = []
    vectors = []

    for index, chunk in enumerate(chunks):
        chunk_id = str(chunk["chunk_id"])

        metadata = {
            "document_id": int(chunk["document_id"]),
            "user_id": int(chunk["user_id"]),
            "document_name": str(chunk["document_name"]),
            "file_type": str(chunk["file_type"]),
            "page_number": (
                int(chunk["page_number"])
                if chunk.get("page_number") is not None
                else -1
            ),
            "sheet_name": str(chunk.get("sheet_name") or ""),
            "chunk_index": int(chunk["chunk_index"])
        }

        ids.append(chunk_id)
        documents.append(chunk["text"])
        metadatas.append(metadata)
        vectors.append(embeddings[index].tolist())

    collection.upsert(
        ids=ids,
        documents=documents,
        metadatas=metadatas,
        embeddings=vectors
    )

    return len(ids)


def search_similar_chunks(query_embedding, top_k=3):
    """Retrieve the most relevant document chunks."""

    collection = get_collection()

    if collection.count() == 0:
        return []

    results = collection.query(
        query_embeddings=[query_embedding.tolist()],
        n_results=min(top_k, collection.count()),
        include=["documents", "metadatas", "distances"]
    )

    retrieved_chunks = []

    if results["ids"]:
        for index, chunk_id in enumerate(results["ids"][0]):
            retrieved_chunks.append({
                "chunk_id": chunk_id,
                "text": results["documents"][0][index],
                "metadata": results["metadatas"][0][index],
                "distance": results["distances"][0][index]
            })

    return retrieved_chunks


def delete_document_from_vector_store(document_id):
    """Delete all indexed chunks belonging to a document."""

    collection = get_collection()

    collection.delete(
        where={"document_id": int(document_id)}
    )
