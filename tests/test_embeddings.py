
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from embeddings.embedding_service import (
    generate_embedding,
    generate_embeddings,
    get_embedding_dimension
)


# Test 1: Single sentence embedding
print("\n===== SINGLE EMBEDDING TEST =====")

text = "Bharathidasan University examination schedule"

embedding = generate_embedding(text)

print("Input text:", text)
print("Vector shape:", embedding.shape)
print("Vector sample:", embedding[:10])


# Test 2: Multiple text embeddings
print("\n===== MULTIPLE EMBEDDINGS TEST =====")

documents = [
    "Students should check the examination timetable.",
    "The university examination application deadline is December 18.",
    "The computer science department syllabus."
]

vectors = generate_embeddings(documents)

print("Number of documents:", len(documents))
print("Vector shape:", vectors.shape)


# Test 3: Dimension validation
print("\n===== DIMENSION TEST =====")

dimension = get_embedding_dimension()

print("Embedding dimension:", dimension)

assert dimension == 384
assert embedding.shape == (384,)
assert vectors.shape == (3, 384)


# Test 4: Semantic similarity
print("\n===== SEMANTIC SIMILARITY TEST =====")

import numpy as np

question = "When is the examination application deadline?"

question_vector = generate_embedding(question)

similarities = np.dot(vectors, question_vector)

for index, score in enumerate(similarities):
    print(f"Document {index + 1}: {documents[index]}")
    print(f"Similarity score: {score:.4f}\n")

best_match = int(np.argmax(similarities))

print("Most relevant document:")
print(documents[best_match])

print("\nALL EMBEDDING TESTS PASSED!")
