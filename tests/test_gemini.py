
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from llm.gemini_service import generate_answer


def test_gemini():
    print("\n===== GEMINI API TEST =====")

    prompt = "Explain Bharathidasan University in two sentences."

    print("\nSending prompt to Gemini...")

    answer = generate_answer(prompt)

    print("\n===== GEMINI RESPONSE =====")
    print(answer)

    print("\nGEMINI API TEST SUCCESSFUL!")


if __name__ == "__main__":
    test_gemini()
