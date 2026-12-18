
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from llm.rag_service import generate_rag_answer


def test_rag():
    print("\n===== BDU RAG CHATBOT TEST =====")

    question = "When is the BDU examination?"

    print("\nStudent Question:", question)
    print("\nGenerating RAG answer...")

    result = generate_rag_answer(
        question=question,
        top_k=3
    )

    print("\n===== GENERATED ANSWER =====")
    print(result["answer"])

    print("\n===== SOURCE CITATIONS =====")

    for source in result["sources"]:
        print("Document:", source["document_name"])
        print("Page:", source["page_number"])

    print("\n===== RAG TEST RESULT =====")

    if result["success"]:
        print("RAG TEST COMPLETED!")
    else:
        print("RAG TEST FAILED!")


if __name__ == "__main__":
    test_rag()
