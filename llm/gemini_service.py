
import os
import time

from dotenv import load_dotenv
from google import genai

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY is missing in .env file.")

client = genai.Client(api_key=API_KEY)

MODEL_NAME = "gemini-3.8-flash"

MAX_RETRIES = 3


def generate_answer(prompt):

    if not prompt or not prompt.strip():
        raise ValueError("Prompt cannot be empty.")

    for attempt in range(MAX_RETRIES):

        try:

            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt
            )

            if not response.text:
                raise ValueError("Gemini returned an empty response.")

            return response.text.strip()

        except Exception as error:

            error_message = str(error).lower()

            retryable_errors = [
                "503",
                "429",
                "500",
                "502",
                "504",
                "unavailable",
                "resource_exhausted",
                "high demand",
                "getaddrinfo failed",
                "connection error",
                "timed out"
            ]

            should_retry = any(
                message in error_message
                for message in retryable_errors
            )

            if not should_retry or attempt == MAX_RETRIES - 1:

                print(
                    f"Gemini API failed after "
                    f"{attempt + 1} attempt(s): {error}"
                )

                raise

            wait_time = 2 ** (attempt + 1)

            print(
                f"Gemini temporary error. "
                f"Retrying in {wait_time} seconds..."
            )

            time.sleep(wait_time)
