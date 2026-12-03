"""Turns a technical error into a short, kind message for students.

The technical details (which can include internal addresses or other things
a student should not see) go to the log instead of the screen.
"""

import logging

logger = logging.getLogger(__name__)

GENERIC_ERROR_MESSAGE = "Sorry, something went wrong. Please try again."
BUSY_ERROR_MESSAGE = (
    "MY AI is busy right now. Please try again in a minute."
)


def _looks_like_rate_limit(error):
    """True for an HTTP 429 / quota / 'too many requests' error."""
    if getattr(error, "status_code", None) == 429:
        return True
    name = type(error).__name__.lower()
    text = str(error).lower()
    return (
        "ratelimit" in name
        or "429" in text
        or "rate limit" in text
        or "too many requests" in text
    )


def friendly_error_message(error):
    """The message a student sees for `error`. Never includes error details."""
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
