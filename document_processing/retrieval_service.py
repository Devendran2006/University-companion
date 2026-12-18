
from embeddings.embedding_service import generate_embedding

from vector_store.vector_store import search_similar_chunks


# ==========================================
# RETRIEVAL CONFIGURATION
# ==========================================

DEFAULT_TOP_K = 3

# Initial threshold for testing.
# We will calibrate this using multiple questions.
MIN_SIMILARITY = 0.48


# ==========================================
# RETRIEVE RELEVANT DOCUMENT CHUNKS
# ==========================================

def retrieve_relevant_chunks(
    question,
    top_k=DEFAULT_TOP_K,
    min_similarity=MIN_SIMILARITY
):

    """
    Retrieve relevant approved-document chunks
    from ChromaDB using semantic similarity.
    """

    # --------------------------------------
    # VALIDATION
    # --------------------------------------

    if not question or not question.strip():

        raise ValueError(
            "Question cannot be empty."
        )

    if top_k < 1:

        raise ValueError(
            "top_k must be at least 1."
        )

    if not 0 <= min_similarity <= 1:

        raise ValueError(
            "Minimum similarity must be between 0 and 1."
        )

    # --------------------------------------
    # GENERATE QUESTION EMBEDDING
    # --------------------------------------

    question_embedding = generate_embedding(
        question
    )

    # --------------------------------------
    # SEARCH CHROMADB
    # --------------------------------------

    results = search_similar_chunks(
        query_embedding=question_embedding,
        top_k=top_k
    )

    retrieved_chunks = []

    # --------------------------------------
    # FILTER BY SIMILARITY
    # --------------------------------------

    for result in results:

        distance = float(result["distance"])

        similarity = 1.0 - distance

        # Remove low-relevance chunks
        if similarity < min_similarity:

            continue

        metadata = result["metadata"]

        page_number = metadata.get("page_number")

        if page_number is not None and page_number < 1:

            page_number = None

        retrieved_chunks.append({

            "chunk_id": result["chunk_id"],

            "text": result["text"],

            "document_name": metadata["document_name"],

            "page_number": page_number,

            "document_id": metadata["document_id"],

            "distance": distance,

            "similarity": similarity

        })

    return retrieved_chunks
