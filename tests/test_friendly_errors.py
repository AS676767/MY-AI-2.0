import logging
from unittest.mock import MagicMock

from friendly_errors import (
    BUSY_ERROR_MESSAGE,
    GENERIC_ERROR_MESSAGE,
    TOO_LARGE_ERROR_MESSAGE,
    friendly_error_message,
    is_request_too_large,
    report_error,
)
from tests.test_app_fallback import run_app


class FakeRateLimitError(Exception):
    status_code = 429


def test_generic_error_hides_the_details():
    message = friendly_error_message(RuntimeError("secret internal detail"))
    assert message == GENERIC_ERROR_MESSAGE
    assert "secret" not in message


def test_rate_limit_errors_say_busy():
    assert friendly_error_message(FakeRateLimitError("x")) == BUSY_ERROR_MESSAGE
    assert friendly_error_message(
        RuntimeError("Error code: 429 - too many requests")
    ) == BUSY_ERROR_MESSAGE


def test_a_number_that_merely_contains_429_is_not_a_rate_limit():
    for text in ("failed (request id req_01k429xyz)",
                 "Error code: 4290"):
        assert friendly_error_message(RuntimeError(text)) == GENERIC_ERROR_MESSAGE
    assert friendly_error_message(
        RuntimeError("HTTP 429.")) == BUSY_ERROR_MESSAGE


def test_request_too_large_gets_its_own_kind_message():
    class FakeTooLarge(Exception):
        status_code = 413

    assert is_request_too_large(FakeTooLarge("x"))
    for error in (
            FakeTooLarge("anything"),
            RuntimeError("Request too large: requested 14290 tokens"),
            RuntimeError("Error code: 413 - Request too large for model "
                         "`openai/gpt-oss-120b` ... please reduce your "
                         "message size and try again"),
    ):
        message = friendly_error_message(error)
        assert message == TOO_LARGE_ERROR_MESSAGE
        assert "14290" not in message
    assert not is_request_too_large(RuntimeError("Connection refused"))
    assert not is_request_too_large(FakeRateLimitError("slow down"))


def test_app_retries_a_too_large_request_in_a_smaller_form():
    class FakeTooLarge(Exception):
        status_code = 413

    def chunk(text):
        piece = MagicMock()
        piece.choices = [MagicMock()]
        piece.choices[0].delta.content = text
        return piece

    groq_client = MagicMock()
    groq_client.chat.completions.create.side_effect = [
        FakeTooLarge("Request too large ... Requested 14290"),
        iter([chunk("Four.")]),
    ]
    app = run_app("What is 2 + 2?", groq_client, MagicMock(),
                  {"GROQ_API_KEY": "test"})

    assert not app.error
    calls = groq_client.chat.completions.create.call_args_list
    assert calls[1].kwargs["max_tokens"] < calls[0].kwargs["max_tokens"]
    assert app.session_state["messages"][-1]["content"] == "Four."


def test_report_error_logs_the_details(caplog):
    with caplog.at_level(logging.ERROR):
        message = report_error(ValueError("boom details"))
    assert message == GENERIC_ERROR_MESSAGE
    assert "boom details" in caplog.text


def test_app_shows_friendly_message_when_groq_fails():
    groq_client = MagicMock()
    groq_client.chat.completions.create.side_effect = RuntimeError(
        "Connection refused to https://api.groq.com/internal-xyz")
    app = run_app("What is 2 + 2?", groq_client, MagicMock(),
                  {"GROQ_API_KEY": "test"})

    assert [e.value for e in app.error] == [GENERIC_ERROR_MESSAGE]
    assert "internal-xyz" not in " ".join(e.value for e in app.error)
    # The failed question is not kept in the chat.
    assert app.session_state["messages"] == []
