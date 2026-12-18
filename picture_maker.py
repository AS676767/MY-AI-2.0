"""Create a picture from a student's description (free, with safety checks).

Google's free Gemini tier does not include image generation, so pictures are
made with Cloudflare Workers AI (FLUX.1 schnell), which has a free daily
allowance. No Streamlit code here, so it can be tested on its own.

Safety, in three layers (Cloudflare's model has no safety setting of its own,
so MY AI adds its own, and every layer "fails closed"):
  1. The description is checked BEFORE anything is made: a separate model call
     decides whether it is suitable for students.
  2. The description is wrapped in a family-friendly instruction.
  3. The finished picture is checked again by a vision model (Groq first,
     Gemini as backup) before the student sees it.

Needs two secrets: CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN. Without
them the feature is hidden/switched off, and nothing crashes.
"""

import base64
import binascii
import logging
import re
from dataclasses import dataclass
from typing import Optional

import requests

from ai_config import (
    IMAGE_GEN_MAX_REQUEST_CHARS,
    IMAGE_GEN_MODEL,
    IMAGE_GEN_STEPS,
    IMAGE_GEN_TIMEOUT_SECONDS,
)
from safety import (
    OK,
    REFUSAL_UNCHECKED,
    REFUSAL_UNSUITABLE_REQUEST,
    REFUSAL_UNSUITABLE_RESULT,
    UNSUITABLE,
    check_picture_request_age_appropriate,
)
from vision_analysis import (
    Picture,
    PictureError,
    check_picture_age_appropriate,
    prepare_picture,
)

logger = logging.getLogger(__name__)

API_URL = ("https://api.cloudflare.com/client/v4/accounts/"
           "{account_id}/ai/run/{model}")
MAX_RESPONSE_BYTES = 12 * 1024 * 1024
MAX_PROMPT_CHARS = 2000            # the model's own limit is 2048

# What the picture is "wrapped" in, so the result stays friendly.
PROMPT_TEMPLATE = (
    "A friendly, colourful, family-friendly illustration for school "
    "students, with no text: {description}"
)

CAPTION = "🎨 Picture created by AI. It can make mistakes, so look closely!"
SUCCESS_MESSAGE = ("Here's the picture I made for you! 🎨 If you'd like "
                   "something different, just describe a new picture.")

OFF_MESSAGE = (
    "Creating pictures isn't switched on yet, so I can't draw that right "
    "now. 🎨 I'm still happy to explain it in words, or to look at a "
    "picture you upload!"
)
BUSY_MESSAGE = (
    "⏳ My picture helper is busy or has used up its free pictures for "
    "today. Please try again in a few minutes (or tomorrow)."
)
FAILED_MESSAGE = (
    "Sorry, I couldn't make that picture right now. Please try again in a "
    "minute."
)
EMPTY_MESSAGE = "Tell me what you'd like a picture of, for example: *a friendly dragon reading a book*."
LIMIT_MESSAGE = (
    "You've made quite a few pictures already! 🎨 To share the free picture "
    "helper fairly with everyone, please try again a little later."
)


class PictureBusy(Exception):
    """Cloudflare says too many requests, or today's free allowance is used."""


class PictureUnavailable(Exception):
    """Cloudflare could not make the picture (bad key, outage, odd reply...)."""


@dataclass
class CreateResult:
    status: str                       # ok, empty, no_key, unsuitable, unchecked, busy, failed
    message: str                      # safe to show to a student
    picture: Optional[Picture] = None
    generated: bool = False           # True if the free allowance was used


# ---------- recognizing a request in the chat ----------

_LEAD = (r"^(?:(?:hey|hi|hello|ok|okay|so|please|pls|plz|can you|could you|"
         r"would you|will you|can u|i want you to|i'd like you to|"
         r"i would like you to|i want|i'd like|i would like|i need|"
         r"let's|lets|go ahead and)[,\s]+)*")
_VERBS = r"(?:draw|paint|sketch|illustrate|generate|create|make|design|produce|render)"
_NOUNS = (r"(?:picture|image|drawing|illustration|painting|sketch|poster|"
          r"cartoon|artwork|photo|photograph|portrait|wallpaper|logo)")
_GIVE = r"(?:show|give|get)\s+(?:me|us)"

_WITH_NOUN = re.compile(
    _LEAD + r"(?:" + _VERBS + r"|" + _GIVE + r")\s+(?:(?:me|us)\s+)?"
    r"(?:(?P<art>a|an|the|some|one|another|new)\s+)?"
    r"(?P<adj>(?:[\w'-]+\s+){0,3}?)"
    r"(?P<noun>" + _NOUNS + r"s?)\s+"
    r"(?P<link>of|showing|with|about|for)\s+(?P<what>.+)$",
    re.IGNORECASE | re.DOTALL)

# What KIND of picture was asked for matters: "a logo for my club" is not the
# same as "my club". For these the kind (and any words just before it, such as
# "funny" or "school") stays in the idea. A plain "picture", "image", "drawing"
# or "photo" says nothing more than "draw", so those are left out.
_STYLE_NOUNS = {"logo", "poster", "wallpaper", "cartoon", "portrait", "painting"}

_DRAW_THING = re.compile(
    _LEAD + r"(?P<verb>draw|paint|sketch|illustrate)\s+(?:(?:me|us)\s+)?"
    r"(?P<what>(?:a|an|the|some)\s+.+)$",
    re.IGNORECASE | re.DOTALL)

# "draw a conclusion" and friends are not requests for a picture.
_NOT_A_PICTURE = re.compile(
    r"^(?:a|an|the|some)\s+(?:conclusions?|inferences?|comparisons?|"
    r"parallels?|distinctions?|breath|attention|cards?|blood|graphs?|"
    r"tables?|charts?|truth table|number line|lines?\b.*\bbetween)\b",
    re.IGNORECASE)

# More things students "draw" or "sketch" with words, not with a pencil:
# "draw an analogy between...", "sketch an outline of my essay", "draw a
# random number". These are writing or maths help, and drawing a picture for
# them would be wrong (and would use up the free picture allowance).
_WRITING_TASK = re.compile(
    r"^(?:a|an|the|some)\s+(?:"
    r"analog(?:y|ies)|connections?|contrasts?|similarit(?:y|ies)|"
    r"lessons?|morals?|"
    r"(?:rough\s+)?drafts?\b|"
    r"(?:random|lucky)\b|samples?\b|raffle\b|winners?\b|"
    r"numbers?\b(?!\s+line)|names?\b|"
    r"plans?\s+for\s+(?:my|our)\b|"
    r"outlines?\s+(?:of|for)\s+(?:my|your|our|the|a|an)?\s*(?:\w+\s+)?"
    r"(?:essay|paper|report|story|speech|presentation|project|argument|"
    r"chapter|lesson|talk|paragraph|book|novel|poem|article|thesis|"
    r"assignment|homework)\b)",
    re.IGNORECASE)

# "Illustrate" also means "explain with an example": "illustrate the idea of
# gravity" asks for words. A picture of a thing ("illustrate a cat") is fine.
_ILLUSTRATE_EXPLAIN = re.compile(
    r"^(?:a|an|the|some)\s+(?:points?|examples?|ideas?|concepts?|"
    r"differences?|meanings?|themes?|importance|principles?|processes|"
    r"how|why|what|that)\b",
    re.IGNORECASE)

# Figures of speech: "paint a picture with words", "...in the reader's mind".
_WITH_WORDS = re.compile(
    r"\b(?:with|in|using|through)\s+(?:only\s+|just\s+)?"
    r"(?:(?:your|my|our|the|some)\s+)?words\b"
    r"|\bin\s+(?:the\s+reader'?s?|(?:my|your|our|their)|someone'?s)\s+"
    r"(?:mind|imagination|head)\b"
    r"|^words\b",
    re.IGNORECASE)

# A drawing request that also asks for an answer: "draw a triangle with sides
# 3, 4 and 5 and find its area", "draw a cat and tell me its name", "draw the
# water cycle, then explain each step". The part after "and" is not something
# to draw: sent to the picture maker it would be drawn (or ignored) and the
# student would never get the answer. Such a message goes to the normal chat.
_ALSO_ASKS = re.compile(
    r"(?:\band\b|\bthen\b|[,;]|[.!?]\s)\s*(?:(?:then|also|please|pls)\s+)*"
    r"(?:explain|describe|tell\s+(?:me|us)|find|calculate|compute|"
    r"work\s+out|solve|summari[sz]e|list|write|answer)\b",
    re.IGNORECASE)

_URL = re.compile(r"https?://|www\.", re.IGNORECASE)

# Polite words at the very end of a request ("draw a cat for me please"). They
# are not part of the picture, so they are cut off before the idea is checked
# and sent to the picture maker (which could otherwise try to draw them, or
# write "please" on the picture).
_POLITE_TAIL = re.compile(
    r"[\s,;:.!?\-]+(?:please|pls|plz|thanks|thank\s+you|thank\s+u|thx|"
    r"for\s+me|for\s+us|if\s+you\s+can|if\s+possible|"
    r"if\s+you\s+don'?t\s+mind|when\s+you\s+can)[\s.!?]*$",
    re.IGNORECASE)


def _without_polite_tail(text):
    """`text` without "please", "for me", "thanks", "now"... at its end.

    Only the end is touched, and never so far that nothing is left."""
    while True:
        shorter = _POLITE_TAIL.sub("", text)
        if shorter == text or not shorter.strip():
            return text
        text = shorter


def clean_description(text):
    """Tidy a description: one line, no stray punctuation, not too long."""
    text = re.sub(r"\s+", " ", text or "").strip()
    text = text.strip(" \t.!?,;:\"'")
    return text[:IMAGE_GEN_MAX_REQUEST_CHARS].strip()


def find_picture_request(prompt):
    """What the student wants drawn, or None if this isn't a drawing request.

    Matches things like "draw a cat", "create a picture of a volcano" or
    "please make an image of a friendly robot". The message must START with
    the request, so questions like "how do I draw a cat?" are left to the
    normal chat.
    """
    text = (prompt or "").strip()
    if not text or len(text) > 600 or _URL.search(text):
        return None
    match = _WITH_NOUN.match(text)
    if match is None:
        match = _DRAW_THING.match(text)
        if match is not None:
            wanted = match.group("what").strip()
            if (_NOT_A_PICTURE.match(wanted) or _WRITING_TASK.match(wanted)
                    or (match.group("verb").lower() == "illustrate"
                        and _ILLUSTRATE_EXPLAIN.match(wanted))):
                return None
    if match is None:
        return None
    if _WITH_WORDS.search(match.group("what").strip()):
        return None
    if _ALSO_ASKS.search(match.group("what")):
        return None
    what = clean_description(_without_polite_tail(match.group("what")))
    if not what:
        return None
    if "noun" in match.groupdict() and match.group("noun"):
        idea = _with_picture_kind(match, what)
        return clean_description(idea) or None
    return what


def _with_picture_kind(match, what):
    """`what`, with "a logo for", "a poster about"... in front if it was asked for."""
    noun = match.group("noun").lower()
    if noun not in _STYLE_NOUNS and noun.rstrip("s") not in _STYLE_NOUNS:
        return what
    adjectives = " ".join((match.group("adj") or "").split())
    kind = (adjectives + " " + noun).strip()
    article = (match.group("art") or "").lower()
    plural = noun.endswith("s") and noun not in _STYLE_NOUNS
    if article == "the" or (plural and article == "some"):
        start = article
    elif plural:
        start = ""
    else:
        start = "an" if kind[:1] in "aeiou" else "a"
    return " ".join(part for part in (
        start, kind, match.group("link").lower(), what) if part)


# ---------- the key ----------

def is_configured(account_id, api_token):
    """True if both Cloudflare secrets look usable."""
    return bool(
        isinstance(account_id, str) and re.fullmatch(r"[0-9a-fA-F]{32}", account_id.strip())
        and isinstance(api_token, str) and api_token.strip()
    )


# ---------- making the picture ----------

def _generate(description, account_id, api_token):
    """Ask Cloudflare for a picture. Returns image bytes. Raises on failure."""
    prompt = PROMPT_TEMPLATE.format(description=description)[:MAX_PROMPT_CHARS]
    url = API_URL.format(account_id=account_id.strip(), model=IMAGE_GEN_MODEL)
    try:
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_token.strip()}"},
            json={"prompt": prompt, "steps": IMAGE_GEN_STEPS},
            timeout=(5, IMAGE_GEN_TIMEOUT_SECONDS),
        )
    except requests.RequestException as error:
        # Never log the request itself: it holds the key.
        logger.warning("Picture request failed: %s", type(error).__name__)
        raise PictureUnavailable("could not reach the picture service") from error

    if response.status_code == 429:
        raise PictureBusy("HTTP 429")
    try:
        body = response.json()
    except ValueError:
        body = None

    if response.status_code >= 400 or not isinstance(body, dict) or not body.get("success", True):
        codes = []
        if isinstance(body, dict):
            codes = [e.get("code") for e in body.get("errors") or [] if isinstance(e, dict)]
        logger.warning("Picture service error: HTTP %s, codes %s", response.status_code, codes)
        # 4006 = "daily free allowance used up".
        if 4006 in codes:
            raise PictureBusy("daily allowance used")
        raise PictureUnavailable(f"HTTP {response.status_code}")

    encoded = ((body.get("result") or {}).get("image")) if isinstance(body, dict) else None
    if not isinstance(encoded, str) or not encoded:
        raise PictureUnavailable("no picture in the reply")
    if len(encoded) > MAX_RESPONSE_BYTES:
        raise PictureUnavailable("picture too large")
    try:
        return base64.b64decode(encoded, validate=False)
    except (binascii.Error, ValueError) as error:
        raise PictureUnavailable("unreadable picture") from error


def create_picture(groq_client, gemini_client, description, account_id, api_token):
    """Check the idea, make the picture, check the picture. Never raises."""
    description = clean_description(description)
    if not description:
        return CreateResult("empty", EMPTY_MESSAGE)
    if not is_configured(account_id, api_token):
        return CreateResult("no_key", OFF_MESSAGE)

    # 1. Is the idea suitable? (nothing is generated unless it is)
    try:
        verdict = check_picture_request_age_appropriate(groq_client, description)
    except Exception as error:
        logger.warning("Picture request check failed: %s", error)
        verdict = "unchecked"
    if verdict == UNSUITABLE:
        return CreateResult("unsuitable", REFUSAL_UNSUITABLE_REQUEST)
    if verdict != OK:
        return CreateResult("unchecked", REFUSAL_UNCHECKED)

    # 2. Make it.
    try:
        raw = _generate(description, account_id, api_token)
    except PictureBusy:
        return CreateResult("busy", BUSY_MESSAGE)
    except PictureUnavailable as error:
        logger.info("Picture could not be made: %s", error)
        return CreateResult("failed", FAILED_MESSAGE)
    except Exception as error:          # a surprise must never crash the app
        logger.warning("Unexpected picture problem: %s", type(error).__name__)
        return CreateResult("failed", FAILED_MESSAGE)

    # 3. Is it a real picture, and is it suitable? Same check as uploads.
    try:
        picture = prepare_picture("created-picture.jpg", raw)
    except PictureError:
        return CreateResult("failed", FAILED_MESSAGE, generated=True)
    try:
        verdict = check_picture_age_appropriate(
            gemini_client, groq_client, picture, groq_first=True)
    except Exception as error:
        logger.warning("Picture check failed: %s", error)
        verdict = "unchecked"
    if verdict == UNSUITABLE:
        return CreateResult("unsuitable", REFUSAL_UNSUITABLE_RESULT, generated=True)
    if verdict != OK:
        return CreateResult("unchecked", REFUSAL_UNCHECKED, generated=True)
    return CreateResult("ok", SUCCESS_MESSAGE, picture=picture, generated=True)
