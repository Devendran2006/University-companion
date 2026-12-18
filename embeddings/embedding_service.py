
from sentence_transformers import SentenceTransformer


# Multilingual embedding model
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# Load model once
_model = None


def get_embedding_model():
    """
    Load the embedding model only once.
    """

    global _model

    if _model is None:
        print("Loading multilingual embedding model...")

        _model = SentenceTransformer(MODEL_NAME)

        print("Embedding model loaded successfully.")

    return _model


def generate_embedding(text):
    """
    Convert a single text into a numerical vector.
    """

    if not text or not text.strip():
        raise ValueError("Input text cannot be empty.")

    model = get_embedding_model()

    embedding = model.encode(
        text,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    return embedding


def generate_embeddings(texts):
    """
    Convert multiple text chunks into numerical vectors.
    """

    if not texts:
        return []

    if any(not text or not text.strip() for text in texts):
        raise ValueError("All input texts must be non-empty.")

    model = get_embedding_model()

    embeddings = model.encode(
        texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=True
    )

    return embeddings


def get_embedding_dimension():
    """
    Return the dimension of the embedding vector.
    """

    model = get_embedding_model()
    return model.get_embedding_dimension()
