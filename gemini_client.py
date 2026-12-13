"""A small, careful wrapper around the Gemini API (google-genai package).

No Streamlit code here, so it can be tested on its own. It:
  * tries each model in ai_config.GEMINI_MODELS in turn;
  * turns "too many requests" (HTTP 429 / quota) into GeminiBusy, so the app
    can say "busy, try again in a minute";
  * turns every other failure into GeminiUnavailable, so the app can fall
    back to Groq instead of crashing;
  * uses Google's stricter safety filters (block medium and above).
"""

import logging
import re
import threading
import time

from ai_config import (
    GEMINI_MAX_OUTPUT_TOKENS,
    GEMINI_MODELS,
    GEMINI_TIMEOUT_SECONDS,
)

logger = logging.getLogger(__name__)

BUSY_MESSAGE = (
    "⏳ MY AI's Gemini helper is busy right now (lots of people are using the "
    "free version). Please try again in a minute."
)
DAILY_MESSAGE = (
    "⏳ MY AI's Gemini helper has used up its free allowance for today. "
    "Please try again later: it starts fresh each day."
)

# The free tier allows only a few requests per minute and per day, per model.
# After a model says "too many requests", MY AI stops asking it for a while
# instead of asking again on every question (each try is slow and wasted).
MINUTE_PAUSE_SECONDS = 30       # when Google doesn't say how long to wait
MINUTE_PAUSE_MIN_SECONDS = 5
MINUTE_PAUSE_MAX_SECONDS = 120
DAILY_PAUSE_SECONDS = 1800      # a per-day limit won't clear within minutes


class GeminiBusy(Exception):
    """Every model hit its free-tier limit (HTTP 429).

    `daily` is True when the limit is a per-day one, so the message can say
    "used up for today" instead of "try again in a minute".
    """

    def __init__(self, daily=False):
        super().__init__("Gemini is out of free requests")
        self.daily = bool(daily)

    @property
    def message(self):
        """What to show a student."""
        return DAILY_MESSAGE if self.daily else BUSY_MESSAGE


class GeminiUnavailable(Exception):
    """Gemini could not answer (bad key, outage, blocked, empty reply...)."""


def make_client(api_key):
    """A Gemini client, or None if there is no key or the package is missing."""
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=GEMINI_TIMEOUT_SECONDS * 1000),
        )
    except Exception as error:
        logger.warning("Could not start the Gemini client: %s", error)
        return None


def _is_quota_error(error):
    text = str(error).upper()
    # "429" must be a whole number: not the 429 inside "14290 tokens" or an id.
    return (getattr(error, "code", None) == 429
            or "RESOURCE_EXHAUSTED" in text
            or re.search(r"\b429\b", text) is not None)


def _is_daily_quota_error(error):
    """True when the 429 is about a per-DAY limit (e.g. "RequestsPerDay")."""
    return "PERDAY" in str(error).upper().replace("_", "").replace(" ", "")


_RETRY_DELAY = re.compile(r"retry_?delay\W+(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)


def _pause_seconds(error):
    """How long to leave a model alone after it ran out of free requests."""
    if _is_daily_quota_error(error):
        return DAILY_PAUSE_SECONDS
    match = _RETRY_DELAY.search(str(error))
    if match:
        seconds = float(match.group(1))
        return max(MINUTE_PAUSE_MIN_SECONDS,
                   min(MINUTE_PAUSE_MAX_SECONDS, seconds))
    return MINUTE_PAUSE_SECONDS


_paused = {}                # model -> (time to try again, is a daily limit)
_paused_lock = threading.Lock()


def _pause_model(model, error):
    with _paused_lock:
        _paused[model] = (time.monotonic() + _pause_seconds(error),
                          _is_daily_quota_error(error))


def _pause_of(model):
    """None if the model may be tried, else True (daily limit) / False."""
    with _paused_lock:
        saved = _paused.get(model)
        if saved is None:
            return None
        if time.monotonic() >= saved[0]:
            del _paused[model]
            return None
        return saved[1]


def reset_pauses():
    """Forget every pause (used by the tests)."""
    with _paused_lock:
        _paused.clear()


def _is_key_error(error):
    text = str(error).upper()
    return (getattr(error, "code", None) in (401, 403)
            or "API_KEY_INVALID" in text or "PERMISSION_DENIED" in text)


def _prompt_blocked(chunk):
    """True when Google refused the request itself (its safety filters).

    The same request is refused by every model, so asking the next model would
    only use up more of the free allowance.
    """
    reason = getattr(getattr(chunk, "prompt_feedback", None),
                     "block_reason", None)
    # Only a real value counts (a plain name such as "SAFETY"); "unspecified"
    # is what Google sends when nothing was blocked.
    if not isinstance(reason, str):
        return False
    reason = str(getattr(reason, "value", reason)).upper()
    return bool(reason) and not reason.endswith("UNSPECIFIED")


def _config(system_instruction, max_output_tokens):
    from google.genai import types
    categories = [
        types.HarmCategory.HARM_CATEGORY_HARASSMENT,
        types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
        types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
        types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
    ]
    return types.GenerateContentConfig(
        system_instruction=system_instruction,
        max_output_tokens=max_output_tokens,
        safety_settings=[
            types.SafetySetting(
                category=category,
                threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            )
            for category in categories
        ],
    )


class _PromptBlocked(Exception):
    """Inside stream_gemini only: Google's filters refused the request."""


def stream_gemini(client, contents, system_instruction, models=None,
                  max_output_tokens=GEMINI_MAX_OUTPUT_TOKENS):
    """Yield the answer piece by piece.

    Raises GeminiBusy or GeminiUnavailable (only before anything was yielded,
    or GeminiUnavailable if the stream breaks half way).
    """
    quota_hit = False
    limits = []         # for each model that was out of requests: daily or not
    for model in list(models or GEMINI_MODELS):
        paused = _pause_of(model)
        if paused is not None:
            # It said "too many requests" a moment ago: don't ask again yet.
            logger.info("Gemini model %s is paused (out of free requests)", model)
            quota_hit = True
            limits.append(paused)
            continue
        started = False
        try:
            config = _config(system_instruction, max_output_tokens)
            stream = client.models.generate_content_stream(
                model=model, contents=contents, config=config)
            for chunk in stream:
                if not started and _prompt_blocked(chunk):
                    logger.info("Gemini refused the request itself on %s", model)
                    raise _PromptBlocked()
                try:
                    piece = chunk.text
                except Exception:
                    piece = None
                if piece:
                    started = True
                    yield piece
            if started:
                return
            logger.info("Gemini model %s gave an empty reply", model)
        except _PromptBlocked:
            raise GeminiUnavailable("Gemini's safety filters refused it.")
        except Exception as error:
            if started:
                logger.warning("Gemini stream broke on %s: %s", model, error)
                raise GeminiUnavailable("The answer was cut off.") from error
            if _is_quota_error(error):
                logger.info("Gemini model %s is over its free limit", model)
                quota_hit = True
                limits.append(_is_daily_quota_error(error))
                _pause_model(model, error)
            elif _is_key_error(error):
                logger.warning("Gemini key problem: %s", error)
                raise GeminiUnavailable("The Gemini key was refused.") from error
            else:
                logger.warning("Gemini model %s failed: %s", model, error)
    if quota_hit:
        # "Used up for today" only when every model that was tried says so.
        raise GeminiBusy(daily=bool(limits) and all(limits))
    raise GeminiUnavailable("No Gemini model could answer.")
