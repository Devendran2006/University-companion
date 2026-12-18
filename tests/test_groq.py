import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from llm.groq_service import generate_answer


def test_groq():

    print("\n===== GROQ API TEST =====")

    prompt = (
        "Explain Bharathidasan University "
        "in two simple sentences."
    )

    print("\nSending prompt to Groq...")

    answer = generate_answer(prompt)

    print("\n===== GROQ RESPONSE =====")
    print(answer)

    print("\nGROQ API TEST SUCCESSFUL!")


if __name__ == "__main__":
    test_groq()