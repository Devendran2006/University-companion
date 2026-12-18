
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from document_processing.retrieval_service import (
    retrieve_relevant_chunks
)


# ==========================================
# TEST QUESTIONS
# ==========================================

TEST_QUESTIONS = [

    "When is the BDU examination?",

    "What is the last date to apply without late fee?",

    "What is the late fee application deadline?",

    "What is the LaTeX training programme about?",

    "Who organized the LaTeX training programme?"

]


# ==========================================
# SINGLE QUESTION TEST
# ==========================================

def test_single_question(question):

    print("\n" + "=" * 65)

    print("\nStudent Question:", question)

    try:

        results = retrieve_relevant_chunks(
            question=question,
            top_k=3
        )

        if not results:

            print("\nNo relevant documents found.")

            return

        print("\n===== RETRIEVED DOCUMENT CHUNKS =====")

        for index, result in enumerate(results, start=1):

            print(f"\nResult {index}")

            print("Document:", result["document_name"])

            print("Page:", result["page_number"])

            print(
                "Similarity:",
                round(result["similarity"], 4)
            )

            print("Text:", result["text"][:500])

        print("\nRETRIEVAL SUCCESS!")

    except Exception as error:

        print("\nRETRIEVAL FAILED:", error)


# ==========================================
# MULTIPLE QUESTION TEST
# ==========================================

def test_retrieval():

    print("\n===== BDU MULTIPLE QUESTION RETRIEVAL TEST =====")

    for index, question in enumerate(
        TEST_QUESTIONS,
        start=1
    ):

        print(f"\n\nTEST QUESTION {index}/{len(TEST_QUESTIONS)}")

        test_single_question(question)

    print("\n\n" + "=" * 65)

    print("\nALL RETRIEVAL TESTS COMPLETED!")


# ==========================================
# RUN TEST
# ==========================================

if __name__ == "__main__":

    test_retrieval()
