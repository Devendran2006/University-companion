
import re


# Chunk configuration
CHUNK_SIZE = 500
CHUNK_OVERLAP = 100


def clean_text(text):
    """
    Clean extracted text without removing
    important Tamil and English content.
    """

    if not text:
        return ""

    # Normalize line endings
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    # Remove null characters
    text = text.replace("\x00", "")

    # Remove unwanted control characters
    text = re.sub(
        r"[\x01-\x08\x0B\x0C\x0E-\x1F\x7F]",
        "",
        text
    )

    # Replace multiple spaces and tabs
    text = re.sub(r"[ \t]+", " ", text)

    # Remove spaces at beginning and end of lines
    lines = [
        line.strip()
        for line in text.split("\n")
    ]

    text = "\n".join(lines)

    # Reduce excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Remove leading/trailing whitespace
    text = text.strip()

    return text


def split_text_into_chunks(
    text,
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP
):
    """
    Split text into overlapping chunks.

    Example:
    Chunk 1: Characters 0-500
    Chunk 2: Characters 400-900
    Chunk 3: Characters 800-1300
    """

    if not text:
        return []

    if chunk_size <= 0:
        raise ValueError("Chunk size must be greater than zero.")

    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError(
            "Chunk overlap must be non-negative "
            "and smaller than chunk size."
        )

    chunks = []

    start = 0
    text_length = len(text)

    while start < text_length:

        end = min(
            start + chunk_size,
            text_length
        )

        # Try to end at a word boundary
        if end < text_length:

            boundary = text.rfind(" ", start, end)

            if boundary > start:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        # Move forward with overlap
        next_start = end - chunk_overlap

        # Prevent infinite loops
        if next_start <= start:
            next_start = end

        start = next_start

    return chunks


def process_extracted_documents(extracted_documents):
    """
    Clean and chunk extracted document pages/sheets.

    Keeps original document metadata for citations.
    """

    processed_chunks = []

    for document in extracted_documents:

        original_text = document.get("text", "")

        cleaned_text = clean_text(original_text)

        if not cleaned_text:
            continue

        chunks = split_text_into_chunks(cleaned_text)

        for chunk_index, chunk in enumerate(chunks):

            processed_chunks.append({
                "chunk_id": (
                    f"{document.get('document_id', 'unknown')}_"
                    f"{document.get('page_number', 'NA')}_"
                    f"{chunk_index}"
                ),

                "document_id": document.get("document_id"),

                "user_id": document.get("user_id"),

                "document_name": document.get("document_name"),

                "file_type": document.get("file_type"),

                "page_number": document.get("page_number"),

                "sheet_name": document.get("sheet_name"),

                "chunk_index": chunk_index,

                "text": chunk
            })

    return processed_chunks
