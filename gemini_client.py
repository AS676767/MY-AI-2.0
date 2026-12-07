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


class GeminiBusy(Exception):
    """Every model hit its free-tier limit (HTTP 429)."""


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


def _is_key_error(error):
    text = str(error).upper()
    return (getattr(error, "code", None) in (401, 403)
            or "API_KEY_INVALID" in text or "PERMISSION_DENIED" in text)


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


def stream_gemini(client, contents, system_instruction, models=None,
                  max_output_tokens=GEMINI_MAX_OUTPUT_TOKENS):
    """Yield the answer piece by piece.

    Raises GeminiBusy or GeminiUnavailable (only before anything was yielded,
    or GeminiUnavailable if the stream breaks half way).
    """
    quota_hit = False
    for model in list(models or GEMINI_MODELS):
        started = False
        try:
            config = _config(system_instruction, max_output_tokens)
            stream = client.models.generate_content_stream(
                model=model, contents=contents, config=config)
            for chunk in stream:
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
        except Exception as error:
            if started:
                logger.warning("Gemini stream broke on %s: %s", model, error)
                raise GeminiUnavailable("The answer was cut off.") from error
            if _is_quota_error(error):
                logger.info("Gemini model %s is over its free limit", model)
                quota_hit = True
            elif _is_key_error(error):
                logger.warning("Gemini key problem: %s", error)
                raise GeminiUnavailable("The Gemini key was refused.") from error
            else:
                logger.warning("Gemini model %s failed: %s", model, error)
    if quota_hit:
        raise GeminiBusy()
    raise GeminiUnavailable("No Gemini model could answer.")
