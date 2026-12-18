
import os
import time

from dotenv import load_dotenv
from groq import (
    Groq,
    APIConnectionError,
    APITimeoutError,
    APIStatusError,
    AuthenticationError,
    RateLimitError
)

load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")

if not API_KEY:
    raise ValueError("GROQ_API_KEY is missing in .env file.")

MODEL_NAME = "openai/gpt-oss-20b"

MAX_RETRIES = 2
TIMEOUT_SECONDS = 30

client = Groq(
    api_key=API_KEY,
    timeout=TIMEOUT_SECONDS,
    max_retries=0
)


def generate_answer(prompt):

    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt cannot be empty.")

    for attempt in range(MAX_RETRIES + 1):

        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.2,
                max_tokens=1024
            )

            answer = response.choices[0].message.content

            if not answer or not answer.strip():
                raise RuntimeError(
                    "Groq returned an empty response."
                )

            return answer.strip()

        except AuthenticationError as error:
            raise RuntimeError(
                "Groq API authentication failed. "
                "Please check the API key."
            ) from error

        except RateLimitError as error:
            raise RuntimeError(
                "Groq API rate limit reached. "
                "Please wait before trying again."
            ) from error

        except (APIConnectionError, APITimeoutError) as error:

            if attempt == MAX_RETRIES:
                raise RuntimeError(
                    "Unable to connect to Groq API. "
                    "Please check your internet connection."
                ) from error

            wait_time = 2 ** (attempt + 1)

            print(
                f"Groq connection issue. "
                f"Retrying in {wait_time} seconds..."
            )

            time.sleep(wait_time)

        except APIStatusError as error:

            status_code = error.status_code

            if status_code in (500, 502, 503, 504):

                if attempt == MAX_RETRIES:
                    raise RuntimeError(
                        "Groq server is temporarily unavailable. "
                        "Please try again later."
                    ) from error

                wait_time = 2 ** (attempt + 1)

                print(
                    f"Groq server error ({status_code}). "
                    f"Retrying in {wait_time} seconds..."
                )

                time.sleep(wait_time)

            else:
                raise RuntimeError(
                    f"Groq API request failed (HTTP {status_code})."
                ) from error
