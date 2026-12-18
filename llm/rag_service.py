
import logging

from document_processing.retrieval_service import (
    retrieve_relevant_chunks
)

from llm.groq_service import generate_answer


logger = logging.getLogger(__name__)

NO_INFORMATION_MESSAGE = (
    "Sorry, I could not find relevant information "
    "in the available BDU documents."
)

RETRIEVAL_ERROR_MESSAGE = (
    "Sorry, I am unable to retrieve university documents "
    "right now. Please try again later."
)

GENERATION_ERROR_MESSAGE = (
    "Sorry, I am unable to generate an answer right now. "
    "Please try again later."
)


def validate_chunks(retrieved_chunks):
    """
    Validate retrieved document chunks and remove
    incomplete or invalid entries.
    """

    if not isinstance(retrieved_chunks, list):
        return []

    valid_chunks = []

    for chunk in retrieved_chunks:

        if not isinstance(chunk, dict):
            logger.warning("Skipping invalid retrieved chunk.")
            continue

        document_id = chunk.get("document_id")
        document_name = chunk.get("document_name")
        text = chunk.get("text")

        if document_id is None:
            logger.warning("Chunk missing document_id.")
            continue

        if not isinstance(document_name, str) or not document_name.strip():
            logger.warning("Chunk missing document_name.")
            continue

        if not isinstance(text, str) or not text.strip():
            logger.warning("Chunk contains empty text.")
            continue

        page_number = chunk.get("page_number")

        if (
            isinstance(page_number, bool)
            or not isinstance(page_number, (int, float))
            or page_number < 1
        ):
            page_number = None

        valid_chunks.append({
            **chunk,
            "document_id": document_id,
            "document_name": document_name.strip(),
            "page_number": page_number,
            "text": text.strip()
        })

    return valid_chunks


def build_context(retrieved_chunks):
    """
    Build document context for the LLM.
    """

    context_parts = []

    for index, chunk in enumerate(retrieved_chunks, start=1):

        document_name = chunk["document_name"]
        page_number = chunk["page_number"]
        text = chunk["text"]

        page_info = (
            f"Page {page_number}"
            if page_number is not None
            else "Page number unavailable"
        )

        context_parts.append(
            f"""
SOURCE {index}
Document: {document_name}
Location: {page_info}
Content:
{text}
"""
        )

    return "\n".join(context_parts)


def generate_rag_answer(question, top_k=3):

    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question cannot be empty.")

    if (
        isinstance(top_k, bool)
        or not isinstance(top_k, int)
        or top_k < 1
    ):
        raise ValueError("top_k must be a positive integer.")

    # Step 1: Retrieve relevant document chunks

    try:

        retrieved_chunks = retrieve_relevant_chunks(
            question=question.strip(),
            top_k=top_k
        )

    except Exception:

        logger.exception("Document retrieval failed.")

        return {
            "success": False,
            "answer": RETRIEVAL_ERROR_MESSAGE,
            "sources": []
        }

    # Step 2: Validate retrieved chunks

    retrieved_chunks = validate_chunks(retrieved_chunks)

    if not retrieved_chunks:

        return {
            "success": True,
            "answer": NO_INFORMATION_MESSAGE,
            "sources": []
        }

    # Step 3: Build context

    context = build_context(retrieved_chunks)

    if not context.strip():

        return {
            "success": True,
            "answer": NO_INFORMATION_MESSAGE,
            "sources": []
        }

    # Step 4: Build RAG prompt

    prompt = f"""
You are University Companion, an assistant for
Bharathidasan University students.

Answer the student's question using ONLY the
provided document context.

STRICT RULES:

1. Do not use outside knowledge.
2. Do not invent dates, names, fees, or information.
3. If the context does not contain the answer,
   clearly say that the available documents do not
   provide enough information.
4. If OCR text is unclear or corrupted, mention it.
5. Give a clear and concise answer.
6. Do not invent document names or page numbers.
7. Answer in the same language as the student's question.
8. Always answer in the exact language used in the student's question.
9. If the student asks in English, respond only in English.
   Never switch to Hindi, Tamil, or another language unless requested.
DOCUMENT CONTEXT:
{context}

STUDENT QUESTION:
{question.strip()}

ANSWER:
"""

    # Step 5: Generate answer using Groq

    try:

        answer = generate_answer(prompt)

        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("LLM returned an invalid answer.")

    except Exception:

        logger.exception("RAG answer generation failed.")

        return {
            "success": False,
            "answer": GENERATION_ERROR_MESSAGE,
            "sources": []
        }

    # Step 6: Build validated source metadata

    sources = []
    seen_sources = set()

    for chunk in retrieved_chunks:

        document_id = chunk["document_id"]
        document_name = chunk["document_name"]
        page_number = chunk["page_number"]

        source_key = (document_id, page_number)

        if source_key not in seen_sources:

            seen_sources.add(source_key)

            sources.append({
                "document_id": document_id,
                "document_name": document_name,
                "page_number": page_number
            })

    # Step 7: Return final response

    return {
        "success": True,
        "answer": answer.strip(),
        "sources": sources
    }
