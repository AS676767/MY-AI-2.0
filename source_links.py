"""The small "Sources" list shown under an answer.

The answer text already cites addresses, but a student has to copy them to
open them. This file works out which approved pages the answer really used
(the ones it cites) so the app can list them as clickable links.

No Streamlit code here, so it can be tested on its own.
"""

from chat_logic import domain_of
from link_guard import normalize_url, urls_in_text

MAX_LISTED_SOURCES = 6

# Approved sites that anyone can edit. They are useful (games, TV, books,
# hobbies) but not checked like an encyclopedia, so students are told when
# an answer used one. {site: (name shown, what to tell the student)}.
COMMUNITY_SITES = {
    "fandom.com": (
        "Fandom",
        "Fandom is a community-written wiki: fans write and edit its pages, "
        "so it can contain mistakes. Check important facts in a second "
        "source.",
    ),
}


def community_note(url):
    """The disclosure text if `url` is on a community-edited site, else ''."""
    host = domain_of(url)
    for site, (_name, note) in COMMUNITY_SITES.items():
        if host == site or host.endswith("." + site):
            return note
    return ""


def community_notes(sources):
    """Disclosure notes (each once) for the community sites in `sources`."""
    notes = []
    for source in sources or []:
        note = community_note(source.get("url", ""))
        if note and note not in notes:
            notes.append(note)
    return notes


def source_label(url):
    """A short, readable name for a page: its site and path, e.g. nasa.gov/moon."""
    host = domain_of(url)
    path = normalize_url(url)[len(host):]
    label = f"{host}{path}"
    if len(label) > 60:
        label = label[:57].rstrip("/-_.") + "…"
    return label or url


def cited_sources(answer, matches):
    """The approved pages (from `matches`) that the answer cites.

    `matches` is the list of {"url", "content"} that was sent to the model.
    Only pages the answer actually links to are returned, in the order they
    first appear in the answer, so an answer from general knowledge (which
    cites nothing) gets no list. Returns [{"url", "label"}].
    """
    available = {}
    for match in matches or []:
        url = match.get("url", "") if isinstance(match, dict) else ""
        key = normalize_url(url)
        if key and key not in available:
            available[key] = url

    sources = []
    for cited in urls_in_text(answer):
        key = normalize_url(cited)
        url = available.pop(key, None)
        if url:
            sources.append({"url": url, "label": source_label(url)})
        if len(sources) >= MAX_LISTED_SOURCES:
            break
    return sources


def _safe_link_target(url):
    """The address with characters that would break a markdown link escaped."""
    return (url.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
            .replace("<", "%3C").replace(">", "%3E"))


def sources_markdown(sources):
    """The "Sources" list as markdown with clickable links ('' if none)."""
    if not sources:
        return ""
    lines = ["**Sources**"]
    for source in sources:
        label = source["label"].replace("[", "(").replace("]", ")")
        lines.append(f"- [{label}]({_safe_link_target(source['url'])})")
    for note in community_notes(sources):
        lines.append(f"\n*Note: {note}*")
    return "\n".join(lines)
