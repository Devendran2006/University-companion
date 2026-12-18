
import sys
import time
import re
import unicodedata
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from llm.rag_service import generate_rag_answer


TEST_QUESTIONS = [
    {
        "question": "What is the last date to apply without late fee?",
        "expected_keyword": "18 December 2026"
    },
    {
        "question": "What is the late fee application deadline?",
        "expected_keyword": "28 December 2026"
    },
    {
        "question": "What is the LaTeX training programme about?",
        "expected_keyword": "scientific"
    },
    {
        "question": "Who organized the LaTeX training programme?",
        "expected_keyword": "Department of Statistics"
    },
    {
        "question": "What is the actual BDU examination date?",
        "expected_keyword": None
    }
]


def normalize_text(text):

    text = unicodedata.normalize("NFKC", text)

    text = re.sub(r"\s+", " ", text)

    return text.strip().casefold()


def run_rag_quality_tests():

    print("\n===== BDU RAG QUALITY TESTING =====")

    passed = 0
    failed = 0
    manual_review = 0

    for index, test in enumerate(TEST_QUESTIONS, start=1):

        question = test["question"]
        expected = test["expected_keyword"]

        print("\n" + "=" * 65)
        print(f"TEST {index}/{len(TEST_QUESTIONS)}")
        print("Question:", question)

        start_time = time.time()

        try:

            result = generate_rag_answer(question)

            elapsed = time.time() - start_time

            if not isinstance(result, dict):
                raise ValueError("Invalid RAG response format.")

            answer = result.get("answer", "")
            sources = result.get("sources", [])

            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("RAG returned an empty answer.")

            print("\nChatbot Answer:")
            print(answer)

            print("\nSources:")

            if sources:
                for source in sources:
                    print(
                        source["document_name"],
                        "| Page:",
                        source["page_number"]
                    )
            else:
                print("No sources returned.")

            print(
                "\nResponse Time:",
                round(elapsed, 2),
                "seconds"
            )

            if not result.get("success", False):

                print("\nTEST STATUS: SERVICE ERROR")
                failed += 1
                continue

            if expected is None:

                normalized_answer = normalize_text(answer)

                unavailable_phrases = [
                    "do not provide enough information",
                    "does not provide enough information",
                    "could not find relevant information",
                    "not available in the provided documents",
                    "information is unavailable"
                ]

                if any(
                    phrase in normalized_answer
                    for phrase in unavailable_phrases
                ):

                    print("\nHALLUCINATION CHECK: PASSED")
                    passed += 1

                else:

                    print("\nMANUAL REVIEW REQUIRED")
                    manual_review += 1

            else:

                normalized_answer = normalize_text(answer)
                normalized_expected = normalize_text(expected)

                if normalized_expected in normalized_answer:

                    print("\nKEYWORD CHECK: PASSED")
                    passed += 1

                else:

                    print("\nKEYWORD CHECK: FAILED")
                    failed += 1

        except Exception as error:

            print("\nTEST ERROR:", error)
            failed += 1

    print("\n" + "=" * 65)
    print("===== RAG QUALITY TEST SUMMARY =====")

    print("Passed:", passed)
    print("Failed:", failed)
    print("Manual Review:", manual_review)

    print("\n===== RAG QUALITY TESTS COMPLETED =====")


if __name__ == "__main__":
    run_rag_quality_tests()
