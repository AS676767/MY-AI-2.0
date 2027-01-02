"""Find a book on the internet and get it ready to analyze (P6).

When a student names a book, MY AI looks for a LEGAL full text:
  * Project Gutenberg (through the free Gutendex catalogue), only books the
    catalogue says are NOT under copyright;
  * Internet Archive items that Open Library marks as free to read for
    everyone ("public").
(Standard Ebooks only polishes texts that are already on Project Gutenberg,
so those books are found through Gutenberg.)

If the book is still under copyright, nothing is downloaded. MY AI instead
uses the publisher's description (from Open Library) and reputable reviews
and summaries (found with Tavily), says that is what the answer is based on,
and invites the student to upload their own copy.

Either way the material goes through the same age-appropriateness check as an
uploaded book. No Streamlit code here, so it can be tested on its own.
"""

import difflib
import json
import logging
import re
from dataclasses import dataclass, field
from urllib.parse import urlencode, urljoin, urlparse

import book_reader
import web_reader
from book_reader import Book, BookError
from chat_logic import get_approved_domains, host_of, is_approved_url
from safety import (
    OK,
    REFUSAL_UNCHECKED,
    REFUSAL_UNSUITABLE_BOOK,
    UNSUITABLE,
    check_text_age_appropriate,
    plain_label,
)

logger = logging.getLogger(__name__)

# ---- Settings in one place (easy to change) ----
GUTENDEX_URL = "https://gutendex.com/books/"
OPEN_LIBRARY_URL = "https://openlibrary.org"
ARCHIVE_URL = "https://archive.org"

# Pages MY AI is allowed to download full book text from. Nothing else.
FULL_TEXT_HOSTS = ("gutenberg.org", "archive.org")
# Services MY AI may ask about books (catalogues, descriptions).
CATALOGUE_HOSTS = ("gutendex.com", "openlibrary.org", "archive.org")

MAX_CATALOGUE_BYTES = 1_000_000         # biggest search answer read
MAX_BOOK_DOWNLOAD_BYTES = 8_000_000     # biggest book file downloaded
MAX_REDIRECTS = 4
MIN_TITLE_SCORE = 0.8                   # how close a title must be to count
MAX_QUERY_CHARS = 150

# For books still under copyright (no full text): description + reviews.
MIN_ABOUT_CHARS = 200
ABOUT_MAX_CHARS = 12000
ABOUT_CHECK_CHARS = 6000
REVIEW_RESULTS = 5
REVIEW_CHARS_EACH = 2500

# Reputable places for book descriptions, reviews and summaries. These are used
# in addition to the approved sources; they are only for book information and
# the approved-sources list itself is not changed.
BOOK_INFO_DOMAINS = [
    "openlibrary.org",
    "kirkusreviews.com",
    "publishersweekly.com",
    "commonsensemedia.org",
    "goodreads.com",
    "sparknotes.com",
    "litcharts.com",
    "bookbrowse.com",
    "npr.org",
    "theguardian.com",
    "readingrockets.org",
    "scholastic.com",
    "teachingbooks.net",
]

NOT_FOUND_MESSAGE = (
    "I couldn't find a book with that name. Please check the spelling, or "
    "add the author's name (for example *Frankenstein by Mary Shelley*). "
    "You can also upload your own copy: tap **＋**, then **Book**."
)
UNAVAILABLE_MESSAGE = (
    "I couldn't reach the free book libraries right now. Please try again in "
    "a minute, or upload your own copy: tap **＋**, then **Book**."
)
DOWNLOAD_FAILED_MESSAGE = (
    "I found that book, but I couldn't download it right now. Please try "
    "again in a minute, or upload your own copy: tap **＋**, then **Book**."
)
NOT_ENOUGH_INFO_MESSAGE = (
    "I couldn't find enough about that book to help. It may be under "
    "copyright, so I can't read it for you. If you have your own copy, "
    "upload it: tap **＋**, then **Book**."
)


class FinderError(Exception):
    """A step failed. `message` is safe to show to a student."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


# ---------- safe downloading ----------

def _host_allowed(url, hosts):
    # host_of gives "" for odd addresses (a backslash, "name@host"), which a
    # browser would read differently from Python.
    host = host_of(url)
    return bool(host) and any(
        host == h or host.endswith("." + h) for h in hosts)


def _fetch(url, hosts, max_bytes):
    """Download `url` (following a few redirects) from allowed hosts only.

    Every address is checked again at every redirect. The download uses the
    safe fetcher from web_reader (public addresses only, timeouts, size cap).
    Returns (bytes, hit_the_size_limit).
    """
    for _ in range(MAX_REDIRECTS + 1):
        if url.startswith("http://"):
            url = "https://" + url[len("http://"):]
        if not url.startswith("https://") or not _host_allowed(url, hosts):
            raise FinderError("That address isn't one I'm allowed to open.")
        try:
            status, headers, body = web_reader._get_once(url, max_bytes)
        except web_reader.WebReadError as error:
            raise FinderError(error.message)
        if 300 <= status < 400:
            location = headers.get("Location")
            if not location:
                raise FinderError("The library sent me nowhere.")
            url = urljoin(url, location)
            continue
        if status != 200:
            raise FinderError(f"The library said no (error {status}).")
        return body, len(body) >= max_bytes
    raise FinderError("The library sent me around in circles.")


def _get_json(url):
    body, _ = _fetch(url, CATALOGUE_HOSTS, MAX_CATALOGUE_BYTES)
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
    except ValueError:
        raise FinderError("The library gave me an answer I couldn't read.")
    return data


# ---------- matching the title the student typed ----------

def _norm(text):
    text = (text or "").lower().replace("’", "").replace("'", "")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _drop_article(norm):
    for article in ("the ", "a ", "an "):
        if norm.startswith(article):
            return norm[len(article):]
    return norm


def _main_title(title):
    """'Frankenstein; Or, The Modern Prometheus' -> 'Frankenstein'."""
    head = re.split(r";|:| or, ", title or "", maxsplit=1, flags=re.I)[0]
    return _drop_article(_norm(head))


def split_query(query):
    """'Frankenstein by Mary Shelley' -> ('Frankenstein', 'Mary Shelley')."""
    query = " ".join((query or "").split())[:MAX_QUERY_CHARS]
    match = re.match(r"^(.+)\s+by\s+(.+)$", query, flags=re.I)
    if match and len(match.group(2).split()) <= 5:
        return match.group(1).strip(), match.group(2).strip()
    return query, ""


_LITTLE_WORDS = {"the", "a", "an", "of", "in", "and", "to", "on", "or"}


def _content_words(norm):
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w
            for w in norm.split() if w not in _LITTLE_WORDS}


def title_score(wanted, candidate):
    """How well a catalogue title matches what the student typed (0 to 1)."""
    want = _drop_article(_norm(wanted))
    if not want:
        return 0.0
    full = _drop_article(_norm(candidate))
    main = _main_title(candidate)
    if want in (full, main):
        return 1.0
    # One title sitting inside the other ("Sherlock Holmes" inside
    # "The Adventures of Sherlock Holmes"), when it is at least two words.
    if len(want.split()) >= 2 and f" {want} " in f" {main} ":
        return 0.9
    if len(main.split()) >= 2 and f" {main} " in f" {want} ":
        return 0.9
    # Same important words ("Alice in Wonderland" and "Alice's Adventures in
    # Wonderland"), ignoring little words and plural/possessive endings.
    wanted_words = _content_words(want)
    if len(wanted_words) >= 2 and wanted_words <= _content_words(main):
        return 0.85
    return max(difflib.SequenceMatcher(None, want, main).ratio(),
               difflib.SequenceMatcher(None, want, full).ratio())


def _surname(author):
    """'Jane Austen' or 'Austen, Jane' -> 'austen' ('' if there's no name)."""
    author = (author or "").strip()
    words = _norm(author.split(",")[0] if "," in author else author).split()
    return words[-1] if words else ""


def author_matches(hint, names):
    """Does one of the catalogue's author names fit the author the student
    typed? Only the surname has to match. No hint means anything goes."""
    surname = _surname(hint)
    if not surname:
        return True
    return any(surname in _norm(name).split() for name in names)


# ---------- the lookup ----------

@dataclass
class Lookup:
    kind: str                 # "public_domain", "copyrighted", "not_found", "unavailable"
    title: str = ""
    author: str = ""
    source_name: str = ""     # "Project Gutenberg" or "Internet Archive"
    source_url: str = ""      # a page about the book there
    downloads: list = field(default_factory=list)   # [("epub" | "txt", url)]
    work_key: str = ""        # Open Library work, e.g. "/works/OL123W"


def _open_library_search(title, author):
    """The best Open Library match, or None. Raises FinderError if it's down."""
    params = {"limit": 8,
              "fields": "key,title,author_name,first_publish_year,"
                        "ebook_access,ia"}
    if author:
        params.update({"title": title, "author": author})
    else:
        params["q"] = title
    data = _get_json(f"{OPEN_LIBRARY_URL}/search.json?{urlencode(params)}")
    best, best_score = None, 0.0
    for doc in (data.get("docs") or []) if isinstance(data, dict) else []:
        if not isinstance(doc, dict) or not doc.get("title"):
            continue
        score = title_score(title, doc["title"])
        if score >= MIN_TITLE_SCORE and score > best_score and \
                author_matches(author, doc.get("author_name") or []):
            best, best_score = doc, score
    return best


def _gutenberg_search(title, author):
    """The best Project Gutenberg match that is NOT under copyright, or None."""
    terms = f"{title} {_surname(author)}".strip()
    params = {"search": terms, "languages": "en", "copyright": "false"}
    data = _get_json(f"{GUTENDEX_URL}?{urlencode(params)}")
    best, best_score = None, 0.0
    for item in (data.get("results") or []) if isinstance(data, dict) else []:
        if not isinstance(item, dict) or item.get("copyright") is not False:
            continue        # only books the catalogue clearly marks as free
        names = [a.get("name", "") for a in item.get("authors") or []
                 if isinstance(a, dict)]
        score = title_score(title, item.get("title", ""))
        formats = item.get("formats") or {}
        if score < MIN_TITLE_SCORE or score <= best_score or \
                not author_matches(author, names) or not _gutenberg_downloads(formats):
            continue
        best, best_score = item, score
    return best


def _gutenberg_downloads(formats):
    """[("epub", url), ("txt", url)] from a Gutendex 'formats' dictionary."""
    found = []
    for mime, url in (formats or {}).items():
        if not isinstance(url, str) or not _host_allowed(url, FULL_TEXT_HOSTS):
            continue
        if mime.startswith("application/epub+zip"):
            found.append(("epub", url))
        elif mime.startswith("text/plain"):
            found.append(("txt", url))
    # EPUB first (it has chapters), plain text second.
    return sorted(found, key=lambda f: f[0] != "epub")


def _gutenberg_author(item):
    names = [a.get("name", "") for a in item.get("authors") or []
             if isinstance(a, dict) and a.get("name")]
    if not names:
        return ""
    last, _, first = names[0].partition(", ")
    return f"{first} {last}".strip()


def _archive_ids(doc):
    """Internet Archive items that Open Library marks as free for everyone."""
    if doc.get("ebook_access") != "public":
        return []
    return [i for i in (doc.get("ia") or [])[:3]
            if isinstance(i, str) and re.fullmatch(r"[A-Za-z0-9._-]{3,100}", i)]


def lookup_book(query):
    """Work out which book the student means and whether a legal full text
    exists. Never raises.

    "Frankenstein by Mary Shelley" is tried as title + author first; if that
    finds nothing, the whole text is tried as a title (a title may contain
    the word "by", like *Stand By Me*)."""
    title, author = split_query(query)
    found = _lookup(title, author)
    if author and found.kind in ("not_found", "unavailable"):
        whole = _lookup(" ".join(query.split())[:MAX_QUERY_CHARS], "")
        if whole.kind not in ("not_found",):
            return whole
    return found


def _lookup(title, author):
    if len(_norm(title)) < 2:
        return Lookup("not_found")

    errors = 0
    open_library = None
    try:
        open_library = _open_library_search(title, author)
    except Exception as error:
        errors += 1
        logger.info("Open Library search failed: %s", error)

    # The author we trust: what the student typed, else what Open Library says.
    author_hint = author
    if not author_hint and open_library:
        names = open_library.get("author_name") or []
        author_hint = names[0] if names else ""

    try:
        gutenberg = _gutenberg_search(title, author_hint)
    except Exception as error:
        gutenberg = None
        errors += 1
        logger.info("Gutenberg search failed: %s", error)

    if gutenberg:
        item_id = gutenberg.get("id")
        return Lookup(
            "public_domain", title=gutenberg.get("title", title),
            author=_gutenberg_author(gutenberg),
            source_name="Project Gutenberg",
            source_url=f"https://www.gutenberg.org/ebooks/{item_id}",
            downloads=_gutenberg_downloads(gutenberg.get("formats")),
            work_key=(open_library or {}).get("key", ""))

    if open_library:
        names = open_library.get("author_name") or []
        found = Lookup(
            "copyrighted", title=open_library.get("title", title),
            author=names[0] if names else "",
            work_key=open_library.get("key", ""))
        identifiers = _archive_ids(open_library)
        if identifiers:
            found.kind = "public_domain"
            found.source_name = "Internet Archive"
            found.source_url = f"{ARCHIVE_URL}/details/{identifiers[0]}"
            found.downloads = [
                ("txt", f"{ARCHIVE_URL}/download/{i}/{i}_djvu.txt")
                for i in identifiers]
        return found

    return Lookup("unavailable" if errors else "not_found")


# ---------- the full text of a public-domain book ----------

_GUTENBERG_START = re.compile(
    r"\*\*\*\s*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*?\*\*\*",
    re.IGNORECASE | re.DOTALL)
_GUTENBERG_END = re.compile(
    r"\*\*\*\s*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK", re.IGNORECASE)
_CHAPTER_LINE = re.compile(
    r"^(?:CHAPTER|Chapter|BOOK|Book|PART|Part|ACT|Act|SCENE|Scene|LETTER|"
    r"Letter|VOLUME|Volume)\s+(?:[IVXLCDM]+|\d+)\b[^\n]{0,80}$",
    re.MULTILINE)


def strip_gutenberg_boilerplate(text):
    """Remove Project Gutenberg's legal header and footer when present."""
    start = _GUTENBERG_START.search(text)
    if start:
        text = text[start.end():]
    end = _GUTENBERG_END.search(text)
    if end:
        text = text[:end.start()]
    return text.strip()


def mark_chapters(text):
    """Turn lines like 'CHAPTER IV. The Storm' into [Chapter: ...] markers so
    answers can point to chapters."""
    def mark(match):
        line = match.group(0).strip().replace("[", "(").replace("]", ")")
        return f"[Chapter: {line}]"
    return _CHAPTER_LINE.sub(mark, text)


def download_book(lookup):
    """Download and read the legal full text. Raises FinderError."""
    for kind, url in lookup.downloads:
        try:
            data, hit_limit = _fetch(url, FULL_TEXT_HOSTS,
                                     MAX_BOOK_DOWNLOAD_BYTES)
        except FinderError as error:
            logger.info("Download failed (%s): %s", url, error)
            continue
        try:
            if kind == "epub":
                if hit_limit:       # a cut-off EPUB can't be opened
                    continue
                book = book_reader.load_book("book.epub", data)
            else:
                text = book_reader.decode_text(data)
                text = mark_chapters(strip_gutenberg_boilerplate(text))
                book = book_reader.book_from_text(text, lookup.title)
                if hit_limit:
                    book.truncated = True
        except BookError as error:
            logger.info("Could not read %s: %s", url, error.message)
            continue
        except Exception as error:
            logger.warning("Unexpected problem reading %s: %s", url, error)
            continue
        book.title = plain_label(lookup.title, 150) or book.title
        book.author = plain_label(lookup.author, 100)
        book.source_name = lookup.source_name
        book.source_url = lookup.source_url
        return book
    raise FinderError(DOWNLOAD_FAILED_MESSAGE)


# ---------- books still under copyright: description and reviews ----------

def _open_library_description(work_key):
    """(description, subjects) from Open Library, or ("", [])."""
    if not re.fullmatch(r"/works/[A-Za-z0-9]+", work_key or ""):
        return "", []
    try:
        data = _get_json(f"{OPEN_LIBRARY_URL}{work_key}.json")
    except FinderError as error:
        logger.info("Open Library description failed: %s", error)
        return "", []
    if not isinstance(data, dict):
        return "", []
    description = data.get("description")
    if isinstance(description, dict):
        description = description.get("value")
    subjects = [s for s in (data.get("subjects") or [])[:12]
                if isinstance(s, str)]
    return (description.strip() if isinstance(description, str) else ""), subjects


def _review_results(tavily_client, title, author):
    """Reviews and summaries from reputable sites: [{"url", "content"}]."""
    if tavily_client is None:
        return []
    domains = sorted(set(get_approved_domains()) | set(BOOK_INFO_DOMAINS))
    query = f'"{title}" {author} book summary review'.replace("  ", " ")
    try:
        results = tavily_client.search(
            query=query, search_depth="advanced",
            max_results=REVIEW_RESULTS, chunks_per_source=3,
            include_domains=domains)
    except Exception as error:
        logger.warning("Tavily book search failed: %s", error)
        return []
    found = []
    for result in (results.get("results") or []) if isinstance(results, dict) else []:
        if not isinstance(result, dict):
            continue
        url, content = result.get("url", ""), (result.get("content") or "").strip()
        if content and is_approved_url(url, domains):
            found.append({"url": url, "title": (result.get("title") or "").strip(),
                          "content": content[:REVIEW_CHARS_EACH]})
    return found


def build_about_book(lookup, tavily_client):
    """A Book made of the publisher's description plus reviews and summaries.
    Raises FinderError when there isn't enough material."""
    parts, links = [], []
    description, subjects = _open_library_description(lookup.work_key)
    if description:
        page = f"{OPEN_LIBRARY_URL}{lookup.work_key}"
        parts.append(f"Source: {page}\nWhat it is: the book's description from "
                     f"Open Library (usually the publisher's text)\n{description}")
        links.append({"title": "Open Library", "url": page})
    if subjects:
        parts.append("Subjects: " + ", ".join(subjects))
    for review in _review_results(tavily_client, lookup.title, lookup.author):
        parts.append(f"Source: {review['url']}\nWhat it is: a review or "
                     f"summary\n{review['content']}")
        links.append({"title": review["title"] or review["url"],
                      "url": review["url"]})

    text = "\n\n".join(parts)[:ABOUT_MAX_CHARS].strip()
    if len(text) < MIN_ABOUT_CHARS:
        raise FinderError(NOT_ENOUGH_INFO_MESSAGE)
    return Book(title=lookup.title[:150] or "Untitled book", text=text,
                kind="about", author=lookup.author, basis="about",
                source_name="description and reviews",
                source_url=links[0]["url"] if links else "", links=links)


# ---------- the one function the app calls ----------

@dataclass
class FindOutcome:
    status: str               # "ok", "refused", "not_found" or "error"
    message: str = ""         # what to tell the student when not "ok"
    book: "Book | None" = None


def _age_check(client, book):
    if book.basis == "about":
        return check_text_age_appropriate(
            client, book.text[:ABOUT_CHECK_CHARS],
            what="book description and reviews", title=book.title)
    return book_reader.check_book_age_appropriate(client, book)


def find_and_load_book(client, tavily_client, query):
    """Find a book by name, get legal material, check it is suitable for
    students. Only a book that passes comes back with status "ok".
    Never raises."""
    try:
        lookup = lookup_book(query)
        if lookup.kind == "not_found":
            return FindOutcome("not_found", NOT_FOUND_MESSAGE)
        if lookup.kind == "unavailable":
            return FindOutcome("error", UNAVAILABLE_MESSAGE)
        if lookup.kind == "public_domain":
            book = download_book(lookup)
        else:
            book = build_about_book(lookup, tavily_client)
    except FinderError as error:
        return FindOutcome("error", error.message)
    except Exception as error:      # a surprise must never crash the app
        logger.warning("Unexpected problem finding a book: %s", error)
        return FindOutcome("error", UNAVAILABLE_MESSAGE)

    verdict = _age_check(client, book)
    if verdict == OK:
        return FindOutcome("ok", book=book)
    if verdict == UNSUITABLE:
        return FindOutcome("refused", REFUSAL_UNSUITABLE_BOOK)
    return FindOutcome("refused", REFUSAL_UNCHECKED)


# ---------- what the student sees ----------

def book_found_intro(book):
    """A short line saying what was found (book is the session dict)."""
    by = f" by {book['author']}" if book.get("author") else ""
    if book.get("basis") == "about":
        return (f"📖 **Found:** *{book['title']}*{by}. It is still under "
                "copyright, so I can't read the whole book. I'll answer from "
                "its description and from reviews and summaries.\n\n")
    link = book.get("source_url")
    where = (f"[{book['source_name']}]({link})" if link and book.get("source_name")
             else book.get("source_name") or "the internet")
    return (f"📖 **Found:** *{book['title']}*{by}, a free public-domain book "
            f"from {where}. Not the book you meant? Try again with the "
            "author's name.\n\n")


def with_intro(intro, pieces):
    """Put `intro` in front of a streamed answer. If the answer is empty,
    nothing is yielded, so the app's empty-answer handling still works."""
    started = False
    for piece in pieces:
        if not started:
            started = True
            yield intro
        yield piece


# ---------- spotting "analyze the book X" in a chat message ----------

_REQUEST = re.compile(
    r"^\s*(?:please\s+|can you\s+|could you\s+|i want you to\s+|i'd like you to\s+)*"
    r"(?:find|get|fetch|look\s*up|search\s+for|open|load|read|analy[sz]e|"
    r"summari[sz]e|study|discuss)\s+(?:me\s+)?(?:the\s+|a\s+)?(?:book|novel)\s+"
    r"(?:called|named|titled|entitled)?\s*[\"“']?(?P<title>[^\"”\n]{2,150}?)"
    r"[\"”']?\s*(?:for me|please)?\s*[.!?]*\s*$",
    re.IGNORECASE)
# More ways students ask about a book by name: "tell me about the book
# Hatchet", "give me a summary of the book The Hobbit", "what happens in the
# book Holes". Only "the book" counts here (not "the novel"), because "tell me
# about the novel coronavirus" is a question about a virus, not about a book.
_ASK_ABOUT = re.compile(
    r"^\s*(?:please\s+|can you\s+|could you\s+|i want you to\s+|i'd like you to\s+)*"
    r"(?:tell\s+me\s+about|what\s+happens\s+in|explain|describe|review"
    r"|give\s+me\s+(?:a\s+|an\s+)?(?:(?:short|quick|brief|simple)\s+)?"
    r"(?:summary|overview|analysis)\s+of)\s+the\s+book\s+"
    r"(?:called|named|titled|entitled)?\s*[\"“']?(?P<title>[^\"”\n]{2,150}?)"
    r"[\"”']?\s*(?:for me|please)?\s*[.!?]*\s*$",
    re.IGNORECASE)
# "What is the book Hatchet about?"
_WHAT_IS_ABOUT = re.compile(
    r"^\s*(?:please\s+|can you\s+|could you\s+|tell me\s+)*"
    r"what(?:'s|\s+is)\s+the\s+book\s+"
    r"(?:called|named|titled|entitled)?\s*[\"“']?(?P<title>[^\"”\n]{2,150}?)"
    r"[\"”']?\s+about\s*[.!?]*\s*$",
    re.IGNORECASE)
_NOT_A_TITLE_START = {"about", "on", "that", "which", "this", "these", "my",
                      "your", "you", "where", "when", "what", "how", "why"}
# Words after "the book" that are not a title but a way of asking: "summarize
# the book please", "analyze the book I uploaded", "...chapter by chapter".
# Real titles such as "To Kill a Mockingbird" or "I Am Malala" do not match.
_NOT_A_TITLE = re.compile(
    r"^(?:please|again|now|today|me|us|it|them|here|there|too|also|once more"
    r"|(?:for|to|with)\s+(?:me|us|my\b.*|our\b.*|the (?:class|test|exam)|"
    r"school|homework|class)"
    r"|(?:more\s+)?(?:deeply|simply|carefully|closely|briefly|quickly|"
    r"thoroughly|further|slowly)"
    r"|(?:chapter|chapters|page|pages|section)\b.*"
    r"|(?:chapter|page|step|line|paragraph)\s+by\s+(?:chapter|page|step|line|"
    r"paragraph)"
    r"|in\s+(?:more\s+)?(?:detail|depth|short|brief|simple|plain|one|two|three"
    r"|a\s+(?:few|simple|short|nutshell)|\d+)\b.*"
    r"|from\s+(?:the\s+)?(?:start|beginning|top|end)\b.*"
    r"|i\s+(?:uploaded|shared|gave|attached|loaded|sent|pasted|just|have|"
    r"am\s+reading|'m\s+reading|'ve|already)\b.*"
    r"|(?:that|which)\s+i\b.*|you\s+(?:have|just|already)\b.*"
    # "the book club", "the book report", "the book fair" are not titles.
    r"|(?:club|clubs|report|reports|fair|store|shop|shelf|bag|cover|list|"
    r"lists)(?:\s+\w+){0,2})$",
    re.IGNORECASE)


# Words a student adds AFTER the title: "... The Hobbit for my homework",
# "... Holes, chapter by chapter", "... Wonder in simple words". They are not
# part of the title, and left in they stop the book from being found.
_TITLE_TAIL = re.compile(
    r"^(?P<title>.+?)\s*,?\s+(?:"
    r"for\s+(?:(?:my|our|the|a|an)\s+)?(?:\w+\s+){0,2}?"
    r"(?:homework|class|school|test|exam|essay|report|project|assignment|quiz"
    r"|reading|lesson|teacher|club|presentation|course)"
    r"|(?:chapter|page|step|line|paragraph)\s+by\s+(?:chapter|page|step|line"
    r"|paragraph)"
    r"|in\s+(?:more\s+)?(?:detail|depth|short|brief|a\s+nutshell|one\s+sentence"
    r"|simple\s+(?:words|terms|language)|plain\s+(?:english|words|language)"
    r"|\d+\s+sentences)"
    r"|(?:more\s+)?(?:briefly|simply|thoroughly|carefully|deeply|closely)"
    r")$",
    re.IGNORECASE)


def _without_request_tail(title):
    """'The Hobbit for my homework' -> 'The Hobbit' (up to three tails)."""
    for _ in range(3):
        match = _TITLE_TAIL.match(title)
        if not match:
            break
        title = match.group("title").strip(" ,")
    return title


def find_book_request(text):
    """The book title if the message clearly asks MY AI to find and analyze a
    book by name (like "Analyze the book Frankenstein"); otherwise None.
    Kept strict on purpose, so normal questions are never taken for this."""
    match = (_REQUEST.match(text or "") or _ASK_ABOUT.match(text or "")
             or _WHAT_IS_ABOUT.match(text or ""))
    if not match:
        return None
    title = match.group("title").strip(" \"'“”")
    if _NOT_A_TITLE.match(" ".join(title.split()).rstrip(".!?,")):
        return None        # "analyze the book more deeply" has no title
    title = _without_request_tail(title).strip(" \"'“”")
    words = title.split()
    if not title or len(words) > 12:
        return None
    if re.sub(r"[^a-z]", "", words[0].lower()) in _NOT_A_TITLE_START:
        return None
    if _NOT_A_TITLE.match(" ".join(title.split()).rstrip(".!?,")):
        return None
    return title
