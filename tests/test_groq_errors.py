
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
from unittest.mock import call
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from groq import (
    AuthenticationError,
    RateLimitError,
    APIConnectionError,
    APITimeoutError,
    APIStatusError
)

from llm.groq_service import generate_answer


def test_empty_prompt():

    print("\nTEST 1: Empty prompt")

    try:
        generate_answer("")

    except ValueError as error:
        print("PASSED:", error)

    else:
        raise AssertionError("Empty prompt test failed")


def test_successful_response():

    print("\nTEST 2: Successful response")

    mock_response = MagicMock()
    mock_response.choices[0].message.content = "Test answer"

    with patch(
        "llm.groq_service.client.chat.completions.create",
        return_value=mock_response
    ):

        answer = generate_answer("Test question")

        assert answer == "Test answer"

        print("PASSED:", answer)


def test_authentication_error():

    print("\nTEST 3: Authentication error")

    error = AuthenticationError(
        message="Invalid API key",
        response=MagicMock(),
        body={"error": "Invalid API key"}
    )

    with patch(
        "llm.groq_service.client.chat.completions.create",
        side_effect=error
    ):

        try:
            generate_answer("Test question")

        except RuntimeError as result:
            assert "authentication failed" in str(result).lower()
            print("PASSED:", result)

        else:
            raise AssertionError("Authentication test failed")


def test_rate_limit_error():

    print("\nTEST 4: Rate limit error")

    error = RateLimitError(
        message="Rate limit reached",
        response=MagicMock(),
        body={"error": "Rate limit reached"}
    )

    with patch(
        "llm.groq_service.client.chat.completions.create",
        side_effect=error
    ) as mock_api:

        try:
            generate_answer("Test question")

        except RuntimeError as result:
            assert "rate limit" in str(result).lower()
            assert mock_api.call_count == 1
            print("PASSED:", result)

        else:
            raise AssertionError("Rate limit test failed")


def test_empty_response():

    print("\nTEST 5: Empty response")

    mock_response = MagicMock()
    mock_response.choices[0].message.content = ""

    with patch(
        "llm.groq_service.client.chat.completions.create",
        return_value=mock_response
    ):

        try:
            generate_answer("Test question")

        except RuntimeError as error:
            assert "empty response" in str(error).lower()
            print("PASSED:", error)

        else:
            raise AssertionError("Empty response test failed")



def test_connection_error():

    print("\nTEST 6: Connection error")

    error = APIConnectionError(
        request=MagicMock()
    )

    with patch(
        "llm.groq_service.client.chat.completions.create",
        side_effect=error
    ) as mock_api:

        with patch("llm.groq_service.time.sleep") as mock_sleep:

            try:
                generate_answer("Test question")

            except RuntimeError as result:
                assert "connect to groq api" in str(result).lower()
                assert mock_api.call_count == 3
                assert mock_sleep.call_count == 2

                print("PASSED:", result)

            else:
                raise AssertionError("Connection error test failed")


def test_timeout_error():

    print("\nTEST 7: Timeout error")

    error = APITimeoutError(
        request=MagicMock()
    )

    with patch(
        "llm.groq_service.client.chat.completions.create",
        side_effect=error
    ) as mock_api:

        with patch("llm.groq_service.time.sleep") as mock_sleep:

            try:
                generate_answer("Test question")

            except RuntimeError as result:
                assert "connect to groq api" in str(result).lower()
                assert mock_api.call_count == 3
                assert mock_sleep.call_count == 2

                print("PASSED:", result)

            else:
                raise AssertionError("Timeout error test failed")


def test_server_retry():

    print("\nTEST 8: Server error and retry")

    server_error = APIStatusError(
        message="Server unavailable",
        response=MagicMock(status_code=503),
        body={"error": "Server unavailable"}
    )

    mock_response = MagicMock()
    mock_response.choices[0].message.content = "Recovered successfully"

    with patch(
        "llm.groq_service.client.chat.completions.create",
        side_effect=[server_error, mock_response]
    ) as mock_api:

        with patch("llm.groq_service.time.sleep") as mock_sleep:

            answer = generate_answer("Test question")

            assert answer == "Recovered successfully"
            assert mock_api.call_count == 2
            assert mock_sleep.call_count == 1

            print("PASSED:", answer)

if __name__ == "__main__":

    print("\n===== GROQ ERROR HANDLING TEST =====")

    test_empty_prompt()
    test_successful_response()
    test_authentication_error()
    test_rate_limit_error()
    test_empty_response()
    test_connection_error()
    test_timeout_error()
    test_server_retry()

    print("\n===== ALL GROQ ERROR TESTS PASSED =====")
