from unittest.mock import MagicMock, patch

import pytest
import requests

import web_reader
from safety import REFUSAL_UNCHECKED, REFUSAL_UNSUITABLE_WEBSITE
from web_reader import (
    NOT_APPROVED_NOTE,
    Page,
    WebReadError,
    extract_urls,
    fetch_page,
    open_page_for_students,
    page_header,
    stream_with_page_notes,
    typed_web_address,
)

ARTICLE = (
    "<html><head><title>All about volcanoes</title></head><body>"
    "<nav>Home | About | Contact</nav><article><h1>All about volcanoes</h1>"
    + "".join(
        f"<p>Volcanoes form where hot rock from inside the Earth reaches the "
        f"surface. This is fact number {i}, written for curious students.</p>"
        for i in range(8)
    )
    + "</article><footer>Copyright</footer></body></html>"
)


class FakeResponse:
    def __init__(self, status=200, body=b"", headers=None):
        self.status_code = status
        self.headers = headers or {}
        self._body = body
        self.closed = False

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self._body), chunk_size):
            yield self._body[i:i + chunk_size]

    def close(self):
        self.closed = True


def html_response(body=ARTICLE, status=200, content_type="text/html; charset=utf-8"):
    return FakeResponse(status, body.encode(), {"Content-Type": content_type})


def robots(text="User-agent: *\nAllow: /"):
    return FakeResponse(200, text.encode(), {"Content-Type": "text/plain"})


def fake_web(routes):
    """Patch the session's get() and the public-host check, using a dict of routes.

    A route value is a response, or a list of responses used in turn.
    Returns the list of URLs that were requested.
    """
    seen = []

    def fake_get(url, **kwargs):
        seen.append(url)
        assert kwargs["allow_redirects"] is False
        assert kwargs["timeout"]
        value = routes[url]
        if isinstance(value, list):
            value = value.pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    patches = (
        patch("web_reader._new_session",
              side_effect=lambda: MagicMock(get=fake_get)),
        patch("web_reader._host_is_public", return_value=True),
    )
    return patches, seen


class Web:
    def __init__(self, routes):
        self.patches, self.seen = fake_web(routes)

    def __enter__(self):
        for p in self.patches:
            p.start()
        return self.seen

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()


# ---------- finding links ----------

def test_extract_urls_finds_links_and_trims_punctuation():
    text = "Look at https://example.com/a?b=1, and (http://foo.org/page). Thanks!"
    assert extract_urls(text) == ["https://example.com/a?b=1",
                                  "http://foo.org/page"]


def test_extract_urls_keeps_a_closing_bracket_that_belongs_to_the_address():
    wiki = "https://en.wikipedia.org/wiki/Mercury_(planet)"
    assert extract_urls(f"see {wiki}") == [wiki]
    assert extract_urls(f"read {wiki}, please") == [wiki]
    assert extract_urls(f"Is this right? {wiki}.") == [wiki]
    assert extract_urls(f"({wiki})") == [wiki]
    assert extract_urls(f"[Mercury]({wiki})") == [wiki]


def test_extract_urls_still_cuts_an_extra_closing_bracket():
    assert extract_urls("(see https://example.com/a)") == ["https://example.com/a"]
    assert extract_urls("(https://example.com/a).") == ["https://example.com/a"]
    assert extract_urls("[https://example.com/a]") == ["https://example.com/a"]


def test_extract_urls_none_and_duplicates():
    assert extract_urls("no links here") == []
    assert extract_urls("") == []
    assert extract_urls("https://a.org https://a.org") == ["https://a.org"]


# ---------- keeping the fetch safe ----------

@pytest.mark.parametrize("host", [
    "127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1",
    "172.16.0.1", "0.0.0.0",
])
def test_private_addresses_are_not_public(host):
    assert web_reader._host_is_public(host) is False


def test_public_address_is_public():
    assert web_reader._host_is_public("8.8.8.8") is True


@pytest.mark.parametrize("host", [
    "::ffff:127.0.0.1",        # IPv4 inside IPv6 (mapped)
    "::ffff:169.254.169.254",
    "64:ff9b::7f00:1",         # 127.0.0.1 through a NAT64 gateway
    "64:ff9b::a9fe:a9fe",      # 169.254.169.254 through NAT64
    "64:ff9b::a00:1",          # 10.0.0.1 through NAT64
    "::127.0.0.1",             # old IPv4-compatible form
    "2002:7f00:1::",           # 6to4 wrapper around 127.0.0.1
    "fec0::1",                 # old site-local private range
    "[64:ff9b::7f00:1]",       # same, written the way a web address does
])
def test_internal_addresses_hidden_inside_ipv6_are_not_public(host):
    assert web_reader._host_is_public(host) is False


def test_public_address_hidden_inside_ipv6_is_still_public():
    assert web_reader._host_is_public("::ffff:8.8.8.8") is True
    assert web_reader._host_is_public("64:ff9b::808:808") is True
    assert web_reader._host_is_public("2606:4700:4700::1111") is True


def test_hostname_resolving_to_hidden_internal_address_is_not_public():
    with patch("web_reader.socket.getaddrinfo",
               return_value=[(10, 1, 6, "", ("64:ff9b::7f00:1", 0, 0, 0))]):
        assert web_reader._host_is_public("sneaky.example.com") is False


def test_hostname_pointing_inside_is_not_public():
    with patch("web_reader.socket.getaddrinfo",
               return_value=[(2, 1, 6, "", ("10.1.2.3", 0))]):
        assert web_reader._host_is_public("sneaky.example.com") is False


def test_hostname_that_does_not_resolve_is_not_public():
    with patch("web_reader.socket.getaddrinfo", side_effect=OSError):
        assert web_reader._host_is_public("nope.invalid") is False


@pytest.mark.parametrize("url", [
    "ftp://example.com/file",
    "file:///etc/passwd",
    "javascript:alert(1)",
    "https://user:pass@example.com/",
    "https://example.com:8080/",
    "http://127.0.0.1/admin",
    "http://localhost/",
    "https://",
    "not a url",
])
def test_bad_addresses_are_refused_without_any_request(url):
    with patch("web_reader._new_session") as new_session:
        with pytest.raises(WebReadError):
            fetch_page(url)
    new_session.assert_not_called()


def test_redirect_to_a_private_address_is_blocked():
    def public(host):
        return host != "169.254.169.254"

    routes = {
        "https://example.com/robots.txt": robots(),
        "https://example.com/start": FakeResponse(
            302, b"", {"Location": "http://169.254.169.254/latest/meta-data"}),
    }
    patches, seen = fake_web(routes)
    patches = (patches[0], patch("web_reader._host_is_public", side_effect=public))
    for p in patches:
        p.start()
    try:
        with pytest.raises(WebReadError) as error:
            fetch_page("https://example.com/start")
    finally:
        for p in patches:
            p.stop()
    assert "169.254.169.254" not in " ".join(seen)
    assert error.value.kind == "invalid"


def test_too_many_redirects_gives_up():
    routes = {
        "https://example.com/robots.txt": [robots() for _ in range(10)],
        "https://example.com/loop": [
            FakeResponse(302, b"", {"Location": "https://example.com/loop"})
            for _ in range(10)
        ],
    }
    with Web(routes):
        with pytest.raises(WebReadError):
            fetch_page("https://example.com/loop")


# ---------- robots.txt ----------

def test_robots_txt_disallow_is_respected():
    routes = {
        "https://example.com/robots.txt": robots("User-agent: *\nDisallow: /"),
        "https://example.com/page": html_response(),
    }
    with Web(routes) as seen:
        with pytest.raises(WebReadError) as error:
            fetch_page("https://example.com/page")
    assert error.value.kind == "robots"
    assert "https://example.com/page" not in seen


def test_robots_txt_can_block_just_one_folder():
    routes = {
        "https://example.com/robots.txt": [
            robots("User-agent: *\nDisallow: /private/"),
            robots("User-agent: *\nDisallow: /private/"),
        ],
        "https://example.com/private/a": html_response(),
        "https://example.com/public/b": html_response(),
    }
    with Web(routes):
        with pytest.raises(WebReadError):
            fetch_page("https://example.com/private/a")
        assert fetch_page("https://example.com/public/b").title


def test_missing_robots_txt_means_allowed():
    routes = {
        "https://example.com/robots.txt": FakeResponse(404),
        "https://example.com/page": html_response(),
    }
    with Web(routes):
        assert "volcanoes" in fetch_page("https://example.com/page").text


@pytest.mark.parametrize("status", [401, 403, 500, 503])
def test_robots_txt_access_denied_or_broken_means_not_allowed(status):
    routes = {
        "https://example.com/robots.txt": FakeResponse(status),
        "https://example.com/page": html_response(),
    }
    with Web(routes):
        with pytest.raises(WebReadError) as error:
            fetch_page("https://example.com/page")
    assert error.value.kind == "robots"


def test_unreachable_robots_txt_means_not_allowed():
    routes = {
        "https://example.com/robots.txt": requests.ConnectTimeout("slow"),
        "https://example.com/page": html_response(),
    }
    with Web(routes):
        with pytest.raises(WebReadError):
            fetch_page("https://example.com/page")


# ---------- reading the page ----------

def test_page_text_and_title_are_extracted():
    routes = {
        "https://example.com/volcano": html_response(),
        "https://example.com/robots.txt": robots(),
    }
    with Web(routes):
        page = fetch_page("https://example.com/volcano")
    assert page.title == "All about volcanoes"
    assert "hot rock from inside the Earth" in page.text
    assert "Copyright" not in page.text
    assert page.approved is False


def test_site_on_the_approved_list_is_marked_approved():
    routes = {
        "https://www.nasa.gov/robots.txt": robots(),
        "https://www.nasa.gov/moon": html_response(),
    }
    with Web(routes):
        assert fetch_page("https://www.nasa.gov/moon").approved is True


def test_redirect_is_followed_and_final_address_is_used():
    routes = {
        "https://example.com/robots.txt": [robots(), robots()],
        "https://example.com/old": FakeResponse(
            301, b"", {"Location": "/new"}),
        "https://example.com/new": html_response(),
    }
    with Web(routes):
        page = fetch_page("https://example.com/old")
    assert page.url == "https://example.com/new"


def test_pdf_and_other_non_html_are_refused():
    routes = {
        "https://example.com/robots.txt": robots(),
        "https://example.com/doc.pdf": FakeResponse(
            200, b"%PDF-1.4", {"Content-Type": "application/pdf"}),
    }
    with Web(routes):
        with pytest.raises(WebReadError) as error:
            fetch_page("https://example.com/doc.pdf")
    assert error.value.kind == "not_html"


def test_error_status_gives_friendly_message():
    routes = {
        "https://example.com/robots.txt": robots(),
        "https://example.com/gone": FakeResponse(404, b"",
                                                  {"Content-Type": "text/html"}),
    }
    with Web(routes):
        with pytest.raises(WebReadError) as error:
            fetch_page("https://example.com/gone")
    assert "404" in error.value.message


def test_network_error_gives_friendly_message():
    routes = {
        "https://example.com/robots.txt": robots(),
        "https://example.com/slow": requests.ReadTimeout("slow"),
    }
    with Web(routes):
        with pytest.raises(WebReadError) as error:
            fetch_page("https://example.com/slow")
    assert error.value.kind == "unreachable"
    assert "Traceback" not in error.value.message


def test_page_with_no_readable_text_is_refused():
    empty = "<html><body><script>load()</script></body></html>"
    routes = {
        "https://example.com/robots.txt": robots(),
        "https://example.com/js": html_response(empty),
    }
    with Web(routes):
        with pytest.raises(WebReadError) as error:
            fetch_page("https://example.com/js")
    assert error.value.kind == "empty"


def test_download_is_cut_off_at_the_size_limit():
    big = "<html><body><article>" + "<p>word " * 400_000 + "</article></body></html>"
    response = html_response(big)
    routes = {
        "https://example.com/robots.txt": robots(),
        "https://example.com/big": response,
    }
    with Web(routes), patch.object(web_reader, "MAX_DOWNLOAD_BYTES", 50_000):
        status, headers, body = web_reader._get_once(
            "https://example.com/big", 50_000)
    assert len(body) == 50_000
    assert response.closed


def test_text_sent_to_the_model_is_limited():
    long_article = "<html><body><article>" + "".join(
        f"<p>Sentence number {i} is about volcanoes and the Earth.</p>"
        for i in range(2000)
    ) + "</article></body></html>"
    routes = {
        "https://example.com/robots.txt": robots(),
        "https://example.com/long": html_response(long_article),
    }
    with Web(routes):
        page = fetch_page("https://example.com/long")
    assert len(page.text) <= web_reader.PAGE_TEXT_CHARS + 5


# ---------- age check in front of everything ----------

def good_page():
    return Page(url="https://example.com/volcano", title="Volcanoes",
                text="Volcanoes are cool. " * 10, approved=False)


def test_suitable_page_is_returned():
    with patch("web_reader.fetch_page", return_value=good_page()), \
         patch("web_reader.check_text_age_appropriate", return_value="ok"):
        outcome = open_page_for_students(MagicMock(), "https://example.com/volcano")
    assert outcome.status == "ok"
    assert outcome.page.title == "Volcanoes"


def test_unsuitable_page_is_refused_politely_with_no_page_text():
    with patch("web_reader.fetch_page", return_value=good_page()), \
         patch("web_reader.check_text_age_appropriate", return_value="unsuitable"):
        outcome = open_page_for_students(MagicMock(), "https://example.com/x")
    assert outcome.status == "refused"
    assert outcome.message == REFUSAL_UNSUITABLE_WEBSITE
    assert outcome.page is None


def test_failed_age_check_is_treated_as_refused():
    with patch("web_reader.fetch_page", return_value=good_page()), \
         patch("web_reader.check_text_age_appropriate", return_value="unchecked"):
        outcome = open_page_for_students(MagicMock(), "https://example.com/x")
    assert outcome.status == "refused"
    assert outcome.message == REFUSAL_UNCHECKED


def test_fetch_problem_is_an_error_message_not_a_crash():
    with patch("web_reader.fetch_page",
               side_effect=WebReadError("I couldn't reach that website.")), \
         patch("web_reader.check_text_age_appropriate") as check:
        outcome = open_page_for_students(MagicMock(), "https://example.com/x")
    assert outcome.status == "error"
    assert "couldn't reach" in outcome.message
    check.assert_not_called()


def test_surprise_exception_is_handled():
    with patch("web_reader.fetch_page", side_effect=ValueError("boom")):
        outcome = open_page_for_students(MagicMock(), "https://example.com/x")
    assert outcome.status == "error"
    assert "boom" not in outcome.message


# ---------- link and note around the answer ----------

def test_header_links_the_page():
    page = Page("https://example.com/v", "Volcanoes [intro]", "text" * 20, False)
    assert page_header(page) == (
        "🔗 **Page:** [Volcanoes intro](https://example.com/v)\n\n")


def test_header_link_survives_brackets_in_the_address():
    page = Page("https://en.wikipedia.org/wiki/Etna_(volcano)", "Etna", "x" * 60, False)
    assert "(https://en.wikipedia.org/wiki/Etna_%28volcano%29)" in page_header(page)


def test_header_uses_site_name_when_there_is_no_title():
    page = Page("https://example.com/v", "", "text" * 20, False)
    assert "[example.com](https://example.com/v)" in page_header(page)


def test_header_title_is_plain_text():
    page = Page("https://example.com/v",
                "Save $5 and $10 *today* [free](https://evil.example)", "x" * 60, False)
    header = page_header(page)
    assert "$" not in header and "*today*" not in header
    assert "[free]" not in header
    assert header.count("](") == 1 and header.count("https://") == 1


def test_header_address_cannot_end_the_link_early():
    page = Page("https://example.com/a b\"hover\"\n(x)", "T", "x" * 60, False)
    header = page_header(page)
    assert "(https://example.com/a%20b%22hover%22%0A%28x%29)" in header


def test_unapproved_site_gets_note_and_approved_site_does_not():
    unapproved = Page("https://example.com/v", "T", "x", approved=False)
    approved = Page("https://www.nasa.gov/v", "T", "x", approved=True)
    out = "".join(stream_with_page_notes(iter(["Hello", " there"]), unapproved))
    assert out.startswith("🔗") and "Hello there" in out
    assert out.endswith(NOT_APPROVED_NOTE)
    out = "".join(stream_with_page_notes(iter(["Hello"]), approved))
    assert NOT_APPROVED_NOTE not in out and "nasa.gov" in out


def test_empty_model_answer_yields_nothing():
    page = Page("https://example.com/v", "T", "x", approved=False)
    assert list(stream_with_page_notes(iter([]), page)) == []


# ---------- connections only go to public addresses (DNS rebinding) ----------

import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


def _addrinfo(address, port=0):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    return [(family, socket.SOCK_STREAM, 6, "", (address, port))]


@pytest.fixture
def local_server():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"secret internal page")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def test_a_name_that_changes_to_an_internal_address_is_refused(
        local_server, monkeypatch):
    """The first lookup (the safety check) says public; the second, made
    when connecting, says 127.0.0.1. The connection must be refused."""
    monkeypatch.setenv("NO_PROXY", "*")    # a direct connection, whatever the machine's proxy
    monkeypatch.setenv("no_proxy", "*")
    answers = iter([_addrinfo("93.184.216.34")])

    def lookup(host, port=None, *args, **kwargs):
        return next(answers, None) or _addrinfo("127.0.0.1", port or 0)

    with patch("web_reader.socket.getaddrinfo", side_effect=lookup):
        assert web_reader._host_is_public("rebind.example") is True
        session = web_reader._new_session()
        with pytest.raises(requests.ConnectionError):
            session.get(f"http://rebind.example:{local_server}/", timeout=3)


def test_get_once_reports_a_rebinding_attempt_as_unreachable(
        local_server, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")
    with patch("web_reader._validate_url"), \
            patch("web_reader.socket.getaddrinfo",
                  return_value=_addrinfo("127.0.0.1", local_server)):
        with pytest.raises(WebReadError) as error:
            web_reader._get_once(f"http://rebind.example:{local_server}/", 1000)
    assert error.value.kind == "unreachable"


def test_connection_goes_to_the_address_that_was_just_checked():
    connect = MagicMock(return_value=MagicMock())
    session = web_reader._new_session()
    with patch("web_reader.socket.getaddrinfo",
               return_value=_addrinfo("93.184.216.34")), \
            patch("urllib3.util.connection.create_connection", connect):
        conn = web_reader._PublicOnlyHTTPConnection("example.com", 80)
        conn._new_conn()
    session.close()
    assert connect.call_args[0][0] == ("93.184.216.34", 80)


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.0.0.5", "192.168.1.9", "169.254.169.254", "::1", "fd00::1",
])
def test_internal_addresses_are_never_connected_to(address):
    connect = MagicMock()
    with patch("web_reader.socket.getaddrinfo", return_value=_addrinfo(address)), \
            patch("urllib3.util.connection.create_connection", connect):
        conn = web_reader._PublicOnlyHTTPSConnection("evil.example", 443)
        with pytest.raises(Exception):
            conn._new_conn()
    connect.assert_not_called()


def test_one_internal_answer_among_public_ones_is_refused():
    infos = _addrinfo("93.184.216.34") + _addrinfo("10.0.0.1")
    with patch("web_reader.socket.getaddrinfo", return_value=infos):
        assert web_reader._public_addresses("mixed.example") == []


def test_sessions_do_not_share_cookies():
    first, second = web_reader._new_session(), web_reader._new_session()
    first.cookies.set("sid", "abc")
    assert "sid" not in second.cookies


def test_extract_urls_ignores_curly_quotes_and_other_ending_marks():
    # Phones and word processors turn "..." into curly quotes; they must not
    # stick to the end of the address (that made the page "unreachable").
    address = "https://example.com/a"
    for text in (f"read \u201c{address}\u201d please",
                 f"it is \u2018{address}\u2019 ok",
                 f"{address}\u2026 and more",
                 f"{address}\u2014it is good",
                 f"\u00ab{address}\u00bb",
                 f"{address}\u3002\u6b21",
                 f"{address}\uff0c next"):
        assert extract_urls(text) == [address], text


def test_extract_urls_understands_www_addresses_without_a_scheme():
    assert extract_urls("summarize www.bbc.co.uk/news/science please") == [
        "https://www.bbc.co.uk/news/science"]
    assert extract_urls("Is this true? WWW.Example.com.") == [
        "https://WWW.Example.com"]
    # The same page written two ways is listed once, with its https:// form.
    assert extract_urls("https://www.example.com and www.example.com") == [
        "https://www.example.com"]


def test_extract_urls_does_not_invent_addresses_from_other_text():
    for text in ("awww.cool.com", "mail me@www.example.com", "go to www. now",
                 "www.localhost", "see https://x.org/www.example.com",
                 "just a sentence. No link."):
        found = extract_urls(text)
        assert all("www.example.com" not in u or u.startswith("https://x.org")
                   for u in found), text
    assert extract_urls("awww.cool.com") == []
    assert extract_urls("mail me@www.example.com") == []
    assert extract_urls("go to www. now") == []
    assert extract_urls("www.localhost") == []


@pytest.mark.parametrize("typed, expected", [
    ("https://example.com/a?b=1", "https://example.com/a?b=1"),
    ("www.bbc.co.uk/news", "https://www.bbc.co.uk/news"),
    ("nasa.gov", "https://nasa.gov"),
    ("  NASA.gov/history.  ", "https://NASA.gov/history"),
    ("bbc.co.uk/news/science", "https://bbc.co.uk/news/science"),
    ("<kids.nationalgeographic.com>", "https://kids.nationalgeographic.com"),
    ("example.com:8080/page", "https://example.com:8080/page"),
])
def test_typed_web_address_accepts_plain_addresses(typed, expected):
    assert typed_web_address(typed) == expected


@pytest.mark.parametrize("typed", [
    "", "   ", None, "just words", "volcano", "localhost", "my notes.txt",
    "notes.txt", "homework.docx", "main.py", "name@example.com",
    "1.2.3.4", "what is nasa.gov", "hello.", "nasa .gov",
])
def test_typed_web_address_rejects_things_that_are_not_websites(typed):
    assert typed_web_address(typed) is None
