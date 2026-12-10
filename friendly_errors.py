"""Turns a technical error into a short, kind message for students.

The technical details (which can include internal addresses or other things
a student should not see) go to the log instead of the screen.
"""

import logging
import re

logger = logging.getLogger(__name__)

GENERIC_ERROR_MESSAGE = "Sorry, something went wrong. Please try again."
BUSY_ERROR_MESSAGE = (
    "MY AI is busy right now. Please try again in a minute."
)
TOO_LARGE_ERROR_MESSAGE = (
    "That was too much for me to read at once. Please try a shorter question, "
    "or wait a minute and ask again."
)


# "429" only counts as a whole number: "Error code: 429" yes, but not the
# 429 inside "Requested 14290 tokens" or a request id like "req_01k429x".
HTTP_429 = re.compile(r"\b429\b")


def _looks_like_rate_limit(error):
    """True for an HTTP 429 / quota / 'too many requests' error."""
    if getattr(error, "status_code", None) == 429:
        return True
    name = type(error).__name__.lower()
    text = str(error).lower()
    return (
        "ratelimit" in name
        or HTTP_429.search(text) is not None
        or "rate limit" in text
        or "too many requests" in text
    )


def is_request_too_large(error):
    """True when Groq refused a request because it was too big (HTTP 413).

    On the free plan this happens when the question, the chat so far, the web
    pages and the room kept for the answer add up to more than the allowance
    for one minute ("Request too large ... tokens per minute").
    """
    if getattr(error, "status_code", None) == 413:
        return True
    text = str(error).lower()
    return ("request too large" in text
            or "reduce your message size" in text
            or "request_too_large" in text)


def friendly_error_message(error):
    """The message a student sees for `error`. Never includes error details."""
    if is_request_too_large(error):
        return TOO_LARGE_ERROR_MESSAGE
    if _looks_like_rate_limit(error):
        return BUSY_ERROR_MESSAGE
    return GENERIC_ERROR_MESSAGE


def report_error(error):
    """Log the technical details and return the friendly message."""
    logger.error(
        "Chat request failed: %s: %s", type(error).__name__, error,
        exc_info=(type(error), error, error.__traceback__),
    )
    return friendly_error_message(error)
