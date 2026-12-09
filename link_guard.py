"""Safety net against made-up links.

The model is told to cite only the web addresses it was given, but a model can
still invent one. This file checks every link in an answer against the
addresses that were really sent to the model (the approved-source pages, and
the page the student shared) and removes any other link before the student
sees it. The words of the answer stay; only the link goes.

No Streamlit code here, so it can be tested on its own.
"""

import re
from urllib.parse import unquote, urlparse

# The start of any address that can become a clickable link or a loaded
# picture: a web address, "www.", "//host" (which the browser reads as
# https://host), or a scheme such as ftp: or mailto:. Letters-and-colon text
# such as a ratio "(3:4)" is not matched, so maths in brackets is left alone.
_SCHEMES = r"(?:ftps?|mailto|tel|sms|javascript|vbscript|data|file|blob|intent)"
_LINK_START = rf"(?:https?://|www\.|{_SCHEMES}:|//)"
# The rest of an address: no spaces, and brackets only when they come in pairs
# (so a page such as .../Mercury_(planet) is read in one piece).
_LINK_REST = r"(?:[^()\s>]|\([^()\s>]*\))*"
_LINK_ADDRESS = _LINK_START + _LINK_REST

# [label](https://address) (also ![label](...) and an optional "title")
_MARKDOWN_LINK = re.compile(
    r"!?\[([^\]\n]*)\]\(\s*<?(" + _LINK_ADDRESS + r")>?"
    r"(?:\s+\"[^\"]*\")?\s*\)",
    re.IGNORECASE,
)
# A reference-style link target on a line of its own:  [1]: https://address
_REFERENCE_TARGET = re.compile(
    r"^[ \t]{0,3}\[[^\]\n]+\]:[ \t]*<?(" + _LINK_ADDRESS + r")>?[^\n]*$",
    re.IGNORECASE | re.MULTILINE,
)
# An automatic link such as <mailto:someone@example.com> or <ftp://host/file>.
_ODD_AUTOLINK = re.compile(rf"<{_SCHEMES}:[^>\s]*>", re.IGNORECASE)
# A plain address in the text.
_BARE_LINK = re.compile(r"(?:https?://|www\.)[^\s<>\[\]]+", re.IGNORECASE)
# A line with nothing left but a list marker.
_EMPTY_LINE = re.compile(r"^\s*(?:[-*•]|\d+[.)])?\s*$")
# A "Sources:" style heading on its own line at the very end of some text.
_TRAILING_HEADING = re.compile(
    r"(?:^|\n)([ \t]*(?:#{1,6}[ \t]*)?[*_]*(?:sources?|references?)[*_]*"
    r":?[*_]*[ \t]*(?:\n[ \t]*)?)$",
    re.IGNORECASE,
)

# The longest piece of text held back while waiting for a link to finish.
MAX_HELD_CHARS = 400


def normalize_url(url):
    """A comparable form of a web address.

    Ignores the scheme (http/https), a leading "www.", capital letters in the
    host, a trailing slash, the query and the #fragment, so the same page
    written slightly differently still counts as the same page.
    """
    url = (url or "").strip()
    if not url:
        return ""
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urlparse(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return ""
    if host.startswith("www."):
        host = host[4:]
    path = unquote(parts.path or "").rstrip("/")
    return f"{host}{path}"


def allowed_source_urls(matches, page=None):
    """Addresses the model may link to: the search matches and the page.

    `matches` is the list of {"url", "content"} sent to the model; `page` is
    the shared-page context (or None).
    """
    urls = [m.get("url", "") for m in matches or [] if isinstance(m, dict)]
    if isinstance(page, dict) and page.get("url"):
        urls.append(page["url"])
    return [u for u in urls if u]


def _clean_address(text):
    """Split a found address from punctuation that merely follows it."""
    core = text
    while core:
        last = core[-1]
        if last in ".,;:!?'\"*_":
            core = core[:-1]
        elif last == ")" and core.count(")") > core.count("("):
            core = core[:-1]
        else:
            break
    return core, text[len(core):]


def remove_unlisted_links(text, allowed):
    """`text` without any web address that is not in `allowed`.

    `allowed` is a set of normalized addresses (see normalize_url). A
    markdown link to an unlisted address keeps its label; a bare address is
    deleted. A line that is left empty by this (such as a "- " list item) is
    dropped.
    """
    if not text or not re.search(r"http|www\.|//|:", text, re.IGNORECASE):
        return text

    def keep_markdown(match):
        if normalize_url(match.group(2)) in allowed:
            return match.group(0)
        return match.group(1)

    def keep_bare(match):
        core, tail = _clean_address(match.group(0))
        if normalize_url(core) in allowed:
            return match.group(0)
        return tail

    def keep_reference(match):
        if normalize_url(match.group(1)) in allowed:
            return match.group(0)
        return ""

    new_text = _MARKDOWN_LINK.sub(keep_markdown, text)
    new_text = _REFERENCE_TARGET.sub(keep_reference, new_text)
    new_text = _ODD_AUTOLINK.sub("", new_text)
    new_text = _BARE_LINK.sub(keep_bare, new_text)
    if new_text == text:
        return text

    result = []
    for old, new in zip(text.splitlines(keepends=True),
                        new_text.splitlines(keepends=True)):
        if old == new:
            result.append(new)
            continue
        ending = "\n" if new.endswith("\n") else ""
        body = new[:len(new) - len(ending)].replace("<>", "")
        body = re.sub(r"\(\s*\)", "", body)
        body = re.sub(r"(?<=\S)[ \t]{2,}", " ", body)
        body = re.sub(r"[ \t]+([.,;:!?)])", r"\1", body).rstrip(" \t")
        if _EMPTY_LINE.match(body):
            # Drop the whole line. Its line break goes with it: the one in
            # front of it (so this gives the same result however the text
            # was cut up while streaming).
            if result and result[-1].endswith("\n"):
                result[-1] = result[-1][:-1]
                result.append(ending)
            continue
        result.append(body + ending)
    return "".join(result)


def _split_ready(buffer):
    """Split streamed text into (safe to check now, held back for later).

    A web address can't contain a space, so everything before the last
    (unfinished) word is complete. The space in front of the unfinished word
    is held with it, so text is always cut at the same places. Text that
    might be the start of a markdown link, or a list marker with nothing
    after it yet, is held back until more arrives.
    """
    unfinished = re.search(r"\s+\S*$", buffer)
    if unfinished:
        ready, held = buffer[:unfinished.start()], buffer[unfinished.start():]
    else:
        ready, held = "", buffer

    open_link = re.search(r"\s*\[[^\[\]\n]*$", ready)
    if open_link:
        held = ready[open_link.start():] + held
        ready = ready[:open_link.start()]
    lone_marker = re.search(r"(?:^|\n)[ \t]*(?:[-*•]|\d+[.)])$", ready)
    if lone_marker:
        held = ready[lone_marker.start():] + held
        ready = ready[:lone_marker.start()]

    if len(held) > MAX_HELD_CHARS:
        ready, held = ready + held, ""
    return ready, held


def stream_without_made_up_links(pieces, allowed_urls):
    """Pass an answer through piece by piece, removing unlisted links.

    Works while the answer is being written: text is released as soon as it
    can't be part of an unfinished link. A "Sources:" heading whose entries
    were all removed is removed too. `allowed_urls` is a list of addresses.
    """
    allowed = {normalize_url(u) for u in allowed_urls or []} - {""}
    buffer = ""
    held_heading = ""
    at_line_start = True   # is the next text the start of a line?

    def release(text):
        """Filter `text`, holding a trailing "Sources:" heading back."""
        nonlocal held_heading, at_line_start
        text = remove_unlisted_links(text, allowed)
        if held_heading and text.strip():
            text = held_heading + text
            held_heading = ""
        elif held_heading:
            return ""
        heading = _TRAILING_HEADING.search(text)
        if heading and (heading.start(1) > 0 or at_line_start):
            held_heading = text[heading.start(1):]
            text = text[:heading.start(1)]
        if text:
            at_line_start = text.endswith("\n")
        return text

    for piece in pieces:
        buffer += piece
        ready, buffer = _split_ready(buffer)
        out = release(ready) if ready else ""
        if out:
            yield out

    out = release(buffer) if buffer else ""
    if out:
        yield out
    # A heading still held here had nothing after it; it is dropped.


def urls_in_text(text):
    """Every web address written in `text`, in order (no duplicates).

    Finds both bare addresses and the address part of markdown links, and
    leaves out punctuation that merely follows an address.
    """
    found = []
    for match in _BARE_LINK.finditer(text or ""):
        core, _ = _clean_address(match.group(0))
        if core and core not in found:
            found.append(core)
    return found
