"""Read any public web page for MY AI (Analyze a website).

Safe by design, because a server is opening addresses that students type:
  * only http/https pages on ordinary ports, no passwords in the address;
  * pages on private or internal networks are refused (the check is repeated
    for every redirect);
  * short timeouts, a total time limit and a download size limit;
  * robots.txt is respected;
  * only HTML pages are read, and trafilatura pulls out the readable text.

Before anything is summarized, the page text goes through the
age-appropriateness check in safety.py. This file has no Streamlit code.
"""

import ipaddress
import logging
import re
import socket
import time
from dataclasses import dataclass
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3 import connection as urllib3_connection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import NewConnectionError

from chat_logic import get_approved_domains, is_approved_url
from safety import (
    OK,
    REFUSAL_UNCHECKED,
    REFUSAL_UNSUITABLE_WEBSITE,
    UNSUITABLE,
    check_text_age_appropriate,
    markdown_link,
    plain_label,
)

logger = logging.getLogger(__name__)

# ---- Settings in one place (easy to change) ----
USER_AGENT = "MyAI-StudentHelper/1.0 (+https://github.com/AS676767/MY-AI-2.0)"
CONNECT_TIMEOUT = 5            # seconds to connect
READ_TIMEOUT = 10              # seconds to wait for data
TOTAL_TIMEOUT = 20             # seconds for one whole page download
MAX_DOWNLOAD_BYTES = 2_000_000  # biggest page downloaded (about 2 MB)
MAX_ROBOTS_BYTES = 500_000
MAX_REDIRECTS = 4
PAGE_TEXT_CHARS = 12000        # most page text ever checked or sent to the model
ALLOWED_PORTS = {None, 80, 443}
HTML_TYPES = ("text/html", "application/xhtml+xml")

# Characters that end a pasted address. Besides spaces and plain quotes this
# includes the curly quotes phones and word processors put around a link
# (“ ” ‘ ’ « »), the ellipsis, dashes and the full-width punctuation used in
# other languages, so they never stick to the end of the address.
_ADDRESS_END = "\\s<>\"'`“”„‘’‚«»…–—。，、；：！？（）【】「」『』"
URL_PATTERN = re.compile(
    # "https://..." or a bare "www.example.com/..." (not part of a longer word,
    # an e-mail address or another address).
    r"(?:https?://|(?<![\w.@/:-])www\.(?=[a-z0-9-]+\.[a-z]{2,}))"
    r"[^" + _ADDRESS_END + r"]+",
    re.IGNORECASE)
_TRAILING_PUNCTUATION = ".,;:!?)]}>"


class WebReadError(Exception):
    """A page could not be read. `message` is safe to show to a student."""

    def __init__(self, message, kind="unreachable"):
        super().__init__(message)
        self.message = message
        self.kind = kind


@dataclass
class Page:
    url: str           # the address the page was finally read from
    title: str
    text: str          # readable text, at most PAGE_TEXT_CHARS long
    approved: bool     # is the site on the approved list?

    def as_context(self):
        """A plain dict that is safe to keep in the Streamlit session."""
        return {"url": self.url, "title": self.title,
                "text": self.text, "approved": self.approved}


@dataclass
class WebOutcome:
    status: str                 # "ok", "refused" or "error"
    message: str = ""           # what to tell the student when not "ok"
    page: "Page | None" = None


# ---------- finding links in a message ----------

_CLOSERS = {")": "(", "]": "[", "}": "{"}


def _trim_trailing_punctuation(url):
    """Cut sentence punctuation off the end of a pasted address.

    A closing bracket is part of the address when it matches an opening one
    inside it (Wikipedia's .../Mercury_(planet)); it is cut only when it is
    extra, as in "(see https://example.com/a)".
    """
    while url and url[-1] in _TRAILING_PUNCTUATION:
        last = url[-1]
        opener = _CLOSERS.get(last)
        if opener and url.count(opener) >= url.count(last):
            break
        url = url[:-1]
    return url


def extract_urls(text):
    """All web addresses in `text`, in order, without trailing punctuation."""
    urls = []
    for match in URL_PATTERN.findall(text or ""):
        url = _trim_trailing_punctuation(match)
        if url.lower().startswith("www."):
            url = "https://" + url      # "www.bbc.co.uk/news" has no scheme
        if url and url not in urls:
            urls.append(url)
    return urls


# A typed address with no "https://" or "www.": "nasa.gov", "bbc.co.uk/news".
_TYPED_ADDRESS = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}"
    r"(?::\d{1,5})?(?:[/?#]\S*)?$",
    re.IGNORECASE)
# File names such as "notes.txt" look like addresses but are not websites.
_FILE_ENDINGS = {
    "txt", "pdf", "doc", "docx", "epub", "png", "jpg", "jpeg", "webp", "gif",
    "py", "js", "html", "htm", "css", "csv", "md", "zip", "exe", "json",
}


def typed_web_address(text):
    """The web address a student typed into the "Analyze a website" box.

    A full link or "www..." address is found as in the chat. Because the box is
    only for web addresses, a plain "nasa.gov" or "bbc.co.uk/news" is accepted
    too (it gets "https://"). Anything with spaces, an e-mail address, a file
    name or a word with no dot gives None. The address is still checked
    (public address only, robots.txt, student check) when the page is opened.
    """
    found = extract_urls(text)
    if found:
        return found[0]
    word = (text or "").strip().strip("<>\"'`“”‘’«»")
    word = _trim_trailing_punctuation(word)
    if not word or "@" in word or re.search(r"\s", word):
        return None
    if not _TYPED_ADDRESS.match(word):
        return None
    host = re.split(r"[/:?#]", word, maxsplit=1)[0]
    if host.rsplit(".", 1)[-1].lower() in _FILE_ENDINGS:
        return None
    return "https://" + word


# ---------- keeping the fetch safe ----------

# IPv6 ways of writing an IPv4 address inside an IPv6 one. Python's
# `is_global` calls some of them public even when the IPv4 address inside is
# an internal one (64:ff9b::7f00:1 is "127.0.0.1" seen through a NAT64
# gateway), so they are looked at separately.
_NAT64_PREFIX = ipaddress.ip_network("64:ff9b::/96")
_IPV4_COMPATIBLE = ipaddress.ip_network("::/96")        # old, unused form
_SITE_LOCAL = ipaddress.ip_network("fec0::/10")         # old private range
_SIX_TO_FOUR = ipaddress.ip_network("2002::/16")        # IPv4 hidden inside


def _is_public_ip(address):
    """True only for an ordinary public internet address.

    Stricter than ``is_global`` for IPv6 addresses that hide an IPv4 address
    (IPv4-mapped, NAT64, IPv4-compatible and 6to4) or use old private ranges.
    """
    if address.version == 4:
        return address.is_global
    if address.ipv4_mapped is not None:
        return address.ipv4_mapped.is_global
    if address in _NAT64_PREFIX:
        inner = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
        return inner.is_global
    if (address in _IPV4_COMPATIBLE or address in _SITE_LOCAL
            or address in _SIX_TO_FOUR):
        return False
    return address.is_global


def _public_addresses(host):
    """The addresses `host` points to, or [] unless ALL of them are public."""
    try:
        literal = ipaddress.ip_address(host.strip("[]"))
        return [str(literal)] if _is_public_ip(literal) else []
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return []
    addresses = []
    for info in infos:
        address = info[4][0].split("%")[0]
        try:
            if not _is_public_ip(ipaddress.ip_address(address)):
                return []
        except ValueError:
            return []
        if address not in addresses:
            addresses.append(address)
    return addresses


def _host_is_public(host):
    """True only if every address the host points to is a public one."""
    return bool(_public_addresses(host))


# The check above happens BEFORE the request, but the HTTP library looks the
# name up again when it connects. A hostile site could answer the first
# lookup with a public address and the second with an internal one ("DNS
# rebinding"). So the connection itself is made only to addresses that were
# checked at the moment of connecting.

class _PublicOnlyConnectionMixin:
    def _new_conn(self):
        host = (self.host or "").rstrip(".")
        addresses = _public_addresses(host)
        if not addresses:
            raise NewConnectionError(
                self, "Refused: not a public address.")
        last_error = None
        for address in addresses:
            try:
                return urllib3_connection.connection.create_connection(
                    (address, self.port), self.timeout,
                    source_address=self.source_address,
                    socket_options=self.socket_options)
            except OSError as error:
                last_error = error
        raise NewConnectionError(
            self, f"Failed to establish a new connection: {last_error}")


class _PublicOnlyHTTPConnection(_PublicOnlyConnectionMixin,
                                urllib3_connection.HTTPConnection):
    pass


class _PublicOnlyHTTPSConnection(_PublicOnlyConnectionMixin,
                                 urllib3_connection.HTTPSConnection):
    pass


class _PublicOnlyHTTPPool(HTTPConnectionPool):
    ConnectionCls = _PublicOnlyHTTPConnection


class _PublicOnlyHTTPSPool(HTTPSConnectionPool):
    ConnectionCls = _PublicOnlyHTTPSConnection


class _PublicOnlyAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {
            "http": _PublicOnlyHTTPPool, "https": _PublicOnlyHTTPSPool}


def _new_session():
    """A fresh session (no cookies shared between students' requests) whose
    connections only ever go to public addresses."""
    session = requests.Session()
    adapter = _PublicOnlyAdapter()
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


def _validate_url(url):
    """Raise WebReadError unless `url` is a normal public web address."""
    try:
        parsed = urlparse(url)
        port = parsed.port
    except ValueError:
        raise WebReadError("That doesn't look like a valid web address.",
                           "invalid")
    host = parsed.hostname or ""
    if parsed.scheme not in ("http", "https") or not host:
        raise WebReadError("That doesn't look like a valid web address.",
                           "invalid")
    if parsed.username or parsed.password or port not in ALLOWED_PORTS:
        raise WebReadError("I can only open ordinary public web pages.",
                           "invalid")
    if not _host_is_public(host):
        raise WebReadError("I can only open ordinary public web pages.",
                           "invalid")
    return parsed


HTML_ACCEPT = "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1"


def _get_once(url, max_bytes, accept=HTML_ACCEPT):
    """One request, never following redirects.

    Returns (status_code, headers, body_bytes). The body is cut off at
    `max_bytes` and the whole download must finish within TOTAL_TIMEOUT.
    """
    _validate_url(url)
    session = _new_session()
    try:
        response = session.get(
            url,
            headers={"User-Agent": USER_AGENT,
                     "Accept": accept},
            timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
            stream=True,
            allow_redirects=False,
        )
    except requests.RequestException as error:
        session.close()
        logger.info("Could not reach %s: %s", url, error)
        raise WebReadError("I couldn't reach that website.", "unreachable")

    try:
        status = response.status_code
        headers = response.headers
        if 300 <= status < 400:
            return status, headers, b""
        body = bytearray()
        deadline = time.monotonic() + TOTAL_TIMEOUT
        try:
            for chunk in response.iter_content(chunk_size=16384):
                body.extend(chunk)
                if len(body) >= max_bytes or time.monotonic() > deadline:
                    break
        except requests.RequestException as error:
            logger.info("Download from %s stopped: %s", url, error)
            if not body:
                raise WebReadError("I couldn't finish reading that website.",
                                   "unreachable")
        return status, headers, bytes(body[:max_bytes])
    finally:
        response.close()
        session.close()


def _robots_allows(url):
    """Does the site's robots.txt let MY AI read this page?

    Follows the usual rules: no robots.txt (or any 4xx other than 401/403)
    means allowed; 401/403 and server errors mean not allowed.
    """
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        status, headers, body = _get_once(robots_url, MAX_ROBOTS_BYTES)
        if 300 <= status < 400:
            # Follow one redirect (the address is checked again inside).
            target = urljoin(robots_url, headers.get("Location", ""))
            status, headers, body = _get_once(target, MAX_ROBOTS_BYTES)
    except WebReadError:
        return False
    if status in (401, 403) or status >= 500:
        return False
    if status != 200:
        return True
    parser = robotparser.RobotFileParser()
    parser.parse(body.decode("utf-8", errors="replace").splitlines())
    return parser.can_fetch(USER_AGENT, url)


def _download_html(url):
    """Download a page (following a few safe redirects). Returns (url, bytes)."""
    for _ in range(MAX_REDIRECTS + 1):
        _validate_url(url)
        if not _robots_allows(url):
            raise WebReadError(
                "That website asks automated tools not to read it, "
                "so I can't open it.", "robots")
        status, headers, body = _get_once(url, MAX_DOWNLOAD_BYTES)
        if 300 <= status < 400:
            location = headers.get("Location")
            if not location:
                raise WebReadError("I couldn't open that page.", "unreachable")
            url = urljoin(url, location)
            continue
        if status != 200:
            raise WebReadError(
                f"That website didn't let me open the page (error {status}).",
                "unreachable")
        content_type = (headers.get("Content-Type") or "").split(";")[0]
        if content_type.strip().lower() not in HTML_TYPES:
            raise WebReadError(
                "That link isn't a normal web page, so I can't read it.",
                "not_html")
        return url, body
    raise WebReadError("That link sends me around in circles, "
                       "so I can't open it.", "unreachable")


def _clean_text(text):
    return re.sub(r"\n{3,}", "\n\n", (text or "").strip())


def fetch_page(url):
    """Read a public web page. Raises WebReadError (with a kind message)."""
    import trafilatura  # imported here so tests and startup stay light

    final_url, html = _download_html(url)
    try:
        text = trafilatura.extract(
            html, include_comments=False, include_tables=True, url=final_url
        )
        metadata = trafilatura.extract_metadata(html)
        title = (getattr(metadata, "title", "") or "").strip()
    except Exception as error:
        logger.warning("Could not extract text from %s: %s", final_url, error)
        text, title = None, ""

    text = _clean_text(text)
    if len(text) < 50:
        raise WebReadError(
            "I couldn't find any readable text on that page. It may need "
            "a login or load its words with scripts.", "empty")
    if len(text) > PAGE_TEXT_CHARS:
        text = text[:PAGE_TEXT_CHARS].rsplit(" ", 1)[0].rstrip() + " …"

    approved = is_approved_url(final_url, get_approved_domains())
    return Page(url=final_url, title=title[:200], text=text, approved=approved)


def open_page_for_students(client, url):
    """Read a page, then check it is suitable for students.

    Only a page that passes the check comes back with status "ok". Never raises.
    """
    try:
        page = fetch_page(url)
    except WebReadError as error:
        return WebOutcome("error", error.message)
    except Exception as error:  # a surprise must never crash the app
        logger.warning("Unexpected error reading %s: %s", url, error)
        return WebOutcome("error", "I couldn't open that page.")

    verdict = check_text_age_appropriate(
        client, page.text, what="web page", title=page.title, url=page.url
    )
    if verdict == OK:
        return WebOutcome("ok", page=page)
    if verdict == UNSUITABLE:
        return WebOutcome("refused", REFUSAL_UNSUITABLE_WEBSITE)
    return WebOutcome("refused", REFUSAL_UNCHECKED)


# ---------- showing the page to the model and the student ----------

NOT_APPROVED_NOTE = (
    "ℹ️ *Note: this website isn't on my approved list, so double-check "
    "important facts with a trusted source or a teacher.*"
)


def page_label(page_context):
    """A short, plain-text name for the page being discussed (for the banner).

    The title comes from a web page, so anything that Markdown would turn into
    a link, picture, emphasis or math is turned into a plain space first."""
    title = re.sub(r"[\[\]()<>*_`~$\\|#!\n\r\t]", " ",
                   plain_label((page_context or {}).get("title"), 400))
    title = " ".join(title.split())[:80].strip()
    if title:
        return title
    return "a web page"


def page_header(page):
    """A link to the page, shown above the answer (plain title, safe address)."""
    return f"🔗 **Page:** {markdown_link(page.title, page.url)}\n\n"


def page_footer(page):
    """What to add under the answer (only when the site isn't approved)."""
    return "" if page.approved else f"\n\n{NOT_APPROVED_NOTE}"


def stream_with_page_notes(pieces, page):
    """Wrap a streamed answer: link first, 'not approved' note last.

    If the model writes nothing, nothing is yielded, so the app's
    empty-answer handling still works.
    """
    started = False
    for piece in pieces:
        if not started:
            started = True
            yield page_header(page)
        yield piece
    if started:
        footer = page_footer(page)
        if footer:
            yield footer
