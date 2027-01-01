"""Tests for finding a book on the internet (P6). Nothing here uses the real
network: the catalogue, downloads, Groq and Tavily are all faked."""

from unittest.mock import MagicMock, patch

import pytest

import book_analysis
import book_finder
import web_reader
from book_finder import (
    FinderError,
    Lookup,
    author_matches,
    download_book,
    find_and_load_book,
    find_book_request,
    lookup_book,
    mark_chapters,
    split_query,
    strip_gutenberg_boilerplate,
    title_score,
)
from safety import OK, UNCHECKED, UNSUITABLE
from tests.test_book_reader import make_epub

SENTENCE = "The ship sailed on through the long grey storm. "


# ---------- matching what the student typed ----------

def test_split_query_finds_the_author():
    assert split_query("Frankenstein by Mary Shelley") == ("Frankenstein", "Mary Shelley")
    assert split_query("Dracula") == ("Dracula", "")


@pytest.mark.parametrize("wanted,candidate,ok", [
    ("frankenstein", "Frankenstein; Or, The Modern Prometheus", True),
    ("Pride and Prejudice", "Pride and Prejudice", True),
    ("the great gatsby", "The Great Gatsby", True),
    ("Alice in Wonderland", "Alice's Adventures in Wonderland", True),
    ("Sherlock Holmes", "The Adventures of Sherlock Holmes", True),
    ("Dracula", "Treasure Island", False),
    ("Matilda", "Moby Dick", False),
    ("", "Anything", False),
])
def test_title_score(wanted, candidate, ok):
    assert (title_score(wanted, candidate) >= book_finder.MIN_TITLE_SCORE) == ok


def test_author_must_fit_when_given():
    assert author_matches("Mary Shelley", ["Shelley, Mary Wollstonecraft"])
    assert author_matches("Shelley, Mary", ["Shelley, Mary Wollstonecraft"])
    assert not author_matches("Roald Dahl", ["Edgeworth, Maria"])
    assert author_matches("", ["Anybody"])


# ---------- spotting a request in a chat message ----------

@pytest.mark.parametrize("text,title", [
    ("Analyze the book Frankenstein", "Frankenstein"),
    ("please summarize the novel Pride and Prejudice by Jane Austen please",
     "Pride and Prejudice by Jane Austen"),
    ("Can you find the book called 'Treasure Island'?", "Treasure Island"),
    ("read the book \"Dracula\" for me", "Dracula"),
    ("Analyse the book The Hobbit.", "The Hobbit"),
])
def test_book_requests_are_spotted(text, title):
    assert find_book_request(text) == title


@pytest.mark.parametrize("text", [
    "What is the book about?",
    "Summarize the book about dragons",
    "I read a book yesterday",
    "Tell me about photosynthesis",
    "read the book on my desk",
    "analyze this book",
    "",
    # A book is already loaded: these talk about it, they don't name a new one.
    "summarize the book please",
    "Analyze the book for me",
    "read the book to me",
    "summarize the book again",
    "analyze the book more deeply",
    "analyze the book chapter by chapter",
    "analyze the book I uploaded",
    "summarize the book I just shared!",
    "discuss the book in detail",
    "summarize the book in one sentence",
    "analyze the book from the beginning",
    "study the book that I gave you",
    "summarize the book for my homework",
])
def test_normal_messages_are_not_book_requests(text):
    assert find_book_request(text) is None


@pytest.mark.parametrize("text,title", [
    ("Summarize the book To Kill a Mockingbird", "To Kill a Mockingbird"),
    ("analyze the book I Am Malala", "I Am Malala"),
    ("find the book In the Heart of the Sea", "In the Heart of the Sea"),
    ("read the novel Of Mice and Men", "Of Mice and Men"),
    ("analyze the book Frankenstein and its themes",
     "Frankenstein and its themes"),
])
def test_real_titles_that_start_like_filler_are_still_found(text, title):
    # A title that merely starts with a small word is not mistaken for filler.
    assert find_book_request(text) == title


# ---------- cleaning the text ----------

def test_gutenberg_header_and_footer_are_removed():
    raw = ("The Project Gutenberg eBook of X\nlegal words\n"
           "*** START OF THE PROJECT GUTENBERG EBOOK X ***\n"
           "Real story here.\n"
           "*** END OF THE PROJECT GUTENBERG EBOOK X ***\nlicense words")
    assert strip_gutenberg_boilerplate(raw) == "Real story here."
    assert strip_gutenberg_boilerplate("No markers") == "No markers"


def test_chapter_lines_become_markers():
    text = "CHAPTER IV. The Storm\nIt rained.\nChapter 12\nMore rain.\nPart of the plan."
    marked = mark_chapters(text)
    assert "[Chapter: CHAPTER IV. The Storm]" in marked
    assert "[Chapter: Chapter 12]" in marked
    assert "Part of the plan." in marked and "[Chapter: Part of" not in marked


# ---------- downloading only from the legal libraries ----------

def test_fetch_refuses_other_websites():
    with patch.object(web_reader, "_get_once") as get:
        with pytest.raises(FinderError):
            book_finder._fetch("https://evil.example.com/book.txt",
                               book_finder.FULL_TEXT_HOSTS, 1000)
        get.assert_not_called()


def test_fetch_follows_a_redirect_inside_the_allowed_sites():
    calls = []

    def fake_get(url, max_bytes):
        calls.append(url)
        if len(calls) == 1:
            return 302, {"Location": "https://ia800.us.archive.org/f/b.txt"}, b""
        return 200, {}, b"hello"

    with patch.object(web_reader, "_get_once", side_effect=fake_get):
        data, hit = book_finder._fetch("https://archive.org/download/x/x.txt",
                                       book_finder.FULL_TEXT_HOSTS, 1000)
    assert data == b"hello" and not hit
    assert calls[1].startswith("https://ia800.us.archive.org/")


def test_fetch_refuses_a_redirect_to_another_website():
    def fake_get(url, max_bytes):
        return 302, {"Location": "https://evil.example.com/x"}, b""

    with patch.object(web_reader, "_get_once", side_effect=fake_get) as get:
        with pytest.raises(FinderError):
            book_finder._fetch("https://www.gutenberg.org/x",
                               book_finder.FULL_TEXT_HOSTS, 1000)
    assert get.call_count == 1


def test_fetch_upgrades_http_and_reports_the_size_limit():
    with patch.object(web_reader, "_get_once",
                      return_value=(200, {}, b"x" * 10)) as get:
        data, hit = book_finder._fetch("http://www.gutenberg.org/a.txt",
                                       book_finder.FULL_TEXT_HOSTS, 10)
    assert get.call_args.args[0].startswith("https://")
    assert hit


# ---------- the lookup ----------

def gutendex(*items):
    return {"results": list(items)}


def gutenberg_item(title="Frankenstein; Or, The Modern Prometheus",
                   author="Shelley, Mary Wollstonecraft", copyright=False, id=84):
    return {"id": id, "title": title, "copyright": copyright,
            "authors": [{"name": author}],
            "formats": {
                "text/plain; charset=utf-8": f"https://www.gutenberg.org/ebooks/{id}.txt.utf-8",
                "application/epub+zip": f"https://www.gutenberg.org/ebooks/{id}.epub3.images",
                "text/html": f"https://www.gutenberg.org/ebooks/{id}.html.images",
            }}


def open_library(*docs):
    return {"docs": list(docs)}


def catalogue(ol=None, gut=None, ol_error=False, gut_error=False):
    """A fake _get_json that answers Open Library and Gutendex."""
    def fake(url):
        if url.startswith(book_finder.OPEN_LIBRARY_URL) and "search.json" in url:
            if ol_error:
                raise FinderError("down")
            return ol or open_library()
        if url.startswith(book_finder.GUTENDEX_URL):
            if gut_error:
                raise FinderError("down")
            return gut or gutendex()
        raise AssertionError(f"unexpected address {url}")
    return fake


def test_public_domain_book_is_found_on_gutenberg_epub_first():
    fake = catalogue(
        ol=open_library({"key": "/works/OL1W", "title": "Frankenstein",
                         "author_name": ["Mary Shelley"], "ebook_access": "public",
                         "ia": ["frankenstein00shel"]}),
        gut=gutendex(gutenberg_item()))
    with patch.object(book_finder, "_get_json", side_effect=fake):
        found = lookup_book("Frankenstein")
    assert found.kind == "public_domain"
    assert found.source_name == "Project Gutenberg"
    assert found.author == "Mary Wollstonecraft Shelley"
    assert [k for k, _ in found.downloads] == ["epub", "txt"]
    assert all(u.startswith("https://www.gutenberg.org/") for _, u in found.downloads)


def test_gutenberg_alone_is_enough_when_open_library_is_down():
    fake = catalogue(gut=gutendex(gutenberg_item()), ol_error=True)
    with patch.object(book_finder, "_get_json", side_effect=fake):
        assert lookup_book("Frankenstein").kind == "public_domain"


def test_a_book_marked_copyrighted_or_unknown_is_never_treated_as_free():
    for flag in (True, None):
        fake = catalogue(gut=gutendex(gutenberg_item(copyright=flag)))
        with patch.object(book_finder, "_get_json", side_effect=fake):
            assert lookup_book("Frankenstein").kind == "not_found"


def test_same_title_by_another_author_does_not_count():
    """Matilda by Roald Dahl is under copyright, even though an old
    Gutenberg book is also called Matilda."""
    fake = catalogue(
        ol=open_library({"key": "/works/OL2W", "title": "Matilda",
                         "author_name": ["Roald Dahl"], "ebook_access": "borrowable",
                         "ia": ["matilda0000dahl"]}),
        gut=gutendex(gutenberg_item(title="Matilda", author="Edgeworth, Maria", id=5)))
    with patch.object(book_finder, "_get_json", side_effect=fake):
        found = lookup_book("Matilda")
    assert found.kind == "copyrighted"
    assert found.author == "Roald Dahl"
    assert found.downloads == []


def test_typed_author_is_used_to_pick_the_right_book():
    fake = catalogue(gut=gutendex(
        gutenberg_item(title="Matilda", author="Edgeworth, Maria", id=5)))
    with patch.object(book_finder, "_get_json", side_effect=fake):
        assert lookup_book("Matilda by Maria Edgeworth").kind == "public_domain"
        assert lookup_book("Matilda by Roald Dahl").kind == "not_found"


def test_a_title_with_the_word_by_is_still_found():
    fake = catalogue(gut=gutendex(
        gutenberg_item(title="Stand By Me", author="Someone, Old", id=9)))
    with patch.object(book_finder, "_get_json", side_effect=fake):
        found = lookup_book("Stand By Me")
    assert found.kind == "public_domain" and found.title == "Stand By Me"


def test_internet_archive_public_item_is_used_when_not_on_gutenberg():
    fake = catalogue(ol=open_library({
        "key": "/works/OL3W", "title": "An Old Tale", "author_name": ["A. Writer"],
        "ebook_access": "public", "ia": ["oldtale00writ", "bad id!"]}))
    with patch.object(book_finder, "_get_json", side_effect=fake):
        found = lookup_book("An Old Tale")
    assert found.kind == "public_domain" and found.source_name == "Internet Archive"
    assert found.downloads == [
        ("txt", "https://archive.org/download/oldtale00writ/oldtale00writ_djvu.txt")]
    assert found.source_url == "https://archive.org/details/oldtale00writ"


def test_borrow_only_internet_archive_item_is_not_downloaded():
    fake = catalogue(ol=open_library({
        "key": "/works/OL4W", "title": "Modern Hit", "author_name": ["N. Ovelist"],
        "ebook_access": "borrowable", "ia": ["modernhit00ovel"]}))
    with patch.object(book_finder, "_get_json", side_effect=fake):
        found = lookup_book("Modern Hit")
    assert found.kind == "copyrighted" and found.downloads == []


def test_unknown_book_and_unreachable_libraries():
    with patch.object(book_finder, "_get_json", side_effect=catalogue()):
        assert lookup_book("Zzzxq Nonexistent Book").kind == "not_found"
    both_down = catalogue(ol_error=True, gut_error=True)
    with patch.object(book_finder, "_get_json", side_effect=both_down):
        assert lookup_book("Frankenstein").kind == "unavailable"
    assert lookup_book("x").kind == "not_found"


# ---------- reading a public-domain download ----------

def lookup_with(*downloads):
    return Lookup("public_domain", title="Frankenstein", author="Mary Shelley",
                  source_name="Project Gutenberg",
                  source_url="https://www.gutenberg.org/ebooks/84",
                  downloads=list(downloads))


def test_epub_download_keeps_chapters_and_source(tmp_path):
    epub_bytes = make_epub(tmp_path)
    with patch.object(book_finder, "_fetch", return_value=(epub_bytes, False)):
        book = download_book(lookup_with(("epub", "https://www.gutenberg.org/e.epub")))
    assert "[Chapter: The Storm]" in book.text
    assert book.title == "Frankenstein" and book.author == "Mary Shelley"
    assert book.source_name == "Project Gutenberg" and book.basis == "full"


def test_plain_text_download_is_cleaned_and_chaptered():
    body = ("legal\n*** START OF THE PROJECT GUTENBERG EBOOK X ***\n"
            "CHAPTER I\n" + SENTENCE * 20 + "\nCHAPTER II\n" + SENTENCE * 20
            + "\n*** END OF THE PROJECT GUTENBERG EBOOK X ***\nlicense")
    with patch.object(book_finder, "_fetch", return_value=(body.encode(), False)):
        book = download_book(lookup_with(("txt", "https://www.gutenberg.org/b.txt")))
    assert "[Chapter: CHAPTER II]" in book.text
    assert "legal" not in book.text and "license" not in book.text


def test_cut_off_epub_is_skipped_for_the_text_version(tmp_path):
    epub_bytes = make_epub(tmp_path)
    answers = {"https://www.gutenberg.org/e.epub": (epub_bytes, True),
               "https://www.gutenberg.org/b.txt": ((SENTENCE * 20).encode(), False)}
    with patch.object(book_finder, "_fetch", side_effect=lambda url, *a: answers[url]):
        book = download_book(lookup_with(("epub", "https://www.gutenberg.org/e.epub"),
                                         ("txt", "https://www.gutenberg.org/b.txt")))
    assert book.kind == "text"


def test_a_too_big_text_is_marked_as_cut():
    with patch.object(book_finder, "_fetch",
                      return_value=((SENTENCE * 20).encode(), True)):
        book = download_book(lookup_with(("txt", "https://www.gutenberg.org/b.txt")))
    assert book.truncated


def test_every_download_failing_gives_a_friendly_error():
    with patch.object(book_finder, "_fetch", side_effect=FinderError("no")):
        with pytest.raises(FinderError) as error:
            download_book(lookup_with(("txt", "https://www.gutenberg.org/b.txt")))
    assert "try again" in error.value.message


# ---------- books still under copyright ----------

def about_lookup():
    return Lookup("copyrighted", title="Matilda", author="Roald Dahl",
                  work_key="/works/OL2W")


DESCRIPTION = ("Matilda is a gifted girl whose family does not value books. "
               "She finds a love of reading at the library and discovers "
               "she can move things with her mind. " * 2)


def tavily_with(*results):
    client = MagicMock()
    client.search.return_value = {"results": list(results)}
    return client


def test_description_and_reviews_become_the_material():
    tavily = tavily_with(
        {"url": "https://www.commonsensemedia.org/book-reviews/matilda",
         "title": "Matilda review", "content": "A funny, clever story about a bright girl."},
        {"url": "https://random-blog.example.com/matilda", "content": "Ignore me"},
    )
    with patch.object(book_finder, "_get_json",
                      return_value={"description": {"value": DESCRIPTION},
                                    "subjects": ["Reading", "Magic"]}):
        book = book_finder.build_about_book(about_lookup(), tavily)
    assert book.basis == "about" and book.kind == "about"
    assert DESCRIPTION.strip() in book.text and "Subjects: Reading, Magic" in book.text
    assert "funny, clever" in book.text and "Ignore me" not in book.text
    assert [l["url"] for l in book.links] == [
        "https://openlibrary.org/works/OL2W",
        "https://www.commonsensemedia.org/book-reviews/matilda"]
    domains = tavily.search.call_args.kwargs["include_domains"]
    assert "commonsensemedia.org" in domains and "britannica.com" in domains


def test_not_enough_material_gives_a_friendly_error():
    with patch.object(book_finder, "_get_json", side_effect=FinderError("down")):
        with pytest.raises(FinderError) as error:
            book_finder.build_about_book(about_lookup(), None)
    assert "upload it" in error.value.message


def test_a_tavily_failure_does_not_break_the_description_path():
    tavily = MagicMock()
    tavily.search.side_effect = RuntimeError("Tavily is down")
    with patch.object(book_finder, "_get_json",
                      return_value={"description": DESCRIPTION}):
        book = book_finder.build_about_book(about_lookup(), tavily)
    assert DESCRIPTION.strip() in book.text


# ---------- the whole flow, with the age check ----------

def run_flow(lookup, verdict=OK, book_text=SENTENCE * 20, tavily=None):
    groq = MagicMock()
    with patch.object(book_finder, "lookup_book", return_value=lookup), \
         patch.object(book_finder, "_fetch",
                      return_value=(book_text.encode(), False)) as fetch, \
         patch.object(book_finder, "_get_json",
                      return_value={"description": DESCRIPTION}), \
         patch("book_reader.check_text_age_appropriate", return_value=verdict) as full_check, \
         patch.object(book_finder, "check_text_age_appropriate",
                      return_value=verdict) as about_check:
        outcome = find_and_load_book(groq, tavily, "whatever")
    return outcome, fetch, full_check, about_check


def test_public_domain_book_passes_the_check_and_loads():
    outcome, fetch, full_check, _ = run_flow(
        lookup_with(("txt", "https://www.gutenberg.org/b.txt")))
    assert outcome.status == "ok" and outcome.book.title == "Frankenstein"
    full_check.assert_called_once()


@pytest.mark.parametrize("verdict,text", [
    (UNSUITABLE, "can't help with that book"),
    (UNCHECKED, "couldn't check"),
])
def test_unsuitable_or_unchecked_books_are_refused(verdict, text):
    outcome, *_ = run_flow(lookup_with(("txt", "https://www.gutenberg.org/b.txt")),
                           verdict=verdict)
    assert outcome.status == "refused" and outcome.book is None
    assert text in outcome.message


def test_copyrighted_book_downloads_nothing_and_is_checked_too():
    outcome, fetch, full_check, about_check = run_flow(about_lookup())
    assert outcome.status == "ok" and outcome.book.basis == "about"
    fetch.assert_not_called()          # never downloads a copyrighted book
    about_check.assert_called_once()
    assert about_check.call_args.kwargs["what"] == "book description and reviews"


def test_unsuitable_description_is_refused():
    outcome, *_ = run_flow(about_lookup(), verdict=UNSUITABLE)
    assert outcome.status == "refused"


def test_not_found_and_unavailable_messages():
    outcome, *_ = run_flow(Lookup("not_found"))
    assert outcome.status == "not_found" and "author" in outcome.message
    outcome, *_ = run_flow(Lookup("unavailable"))
    assert outcome.status == "error" and "try again" in outcome.message


def test_a_surprise_error_never_escapes():
    with patch.object(book_finder, "lookup_book", side_effect=RuntimeError("boom")):
        outcome = find_and_load_book(MagicMock(), None, "Frankenstein")
    assert outcome.status == "error"


# ---------- answering from a description (no Gemini, copyright note) ----------

def groq_with(answer):
    chunk = MagicMock()
    chunk.choices = [MagicMock()]
    chunk.choices[0].delta.content = answer
    client = MagicMock()
    client.chat.completions.create.side_effect = lambda **kw: iter([chunk])
    return client


def about_state():
    return {"title": "Matilda", "author": "Roald Dahl", "text": DESCRIPTION,
            "kind": "about", "basis": "about", "truncated": False, "id": "x",
            "links": [{"title": "Open Library", "url": "https://openlibrary.org/works/OL2W"}]}


def test_about_answer_uses_groq_only_and_adds_note_and_sources():
    groq, gemini = groq_with("She loves reading."), MagicMock()
    with patch("book_analysis.stream_gemini") as stream:
        out = "".join(book_analysis.stream_book_answer(
            about_state(), "What is it about?", [], gemini, groq))
    stream.assert_not_called()
    assert out.startswith("She loves reading.")
    assert "still under copyright" in out and "upload your own copy" in out
    assert "[Open Library](https://openlibrary.org/works/OL2W)" in out
    system = groq.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert "do NOT have the book's text" in system and DESCRIPTION[:40] in system


def test_about_answer_failure_is_friendly():
    groq = MagicMock()
    groq.chat.completions.create.side_effect = RuntimeError("down")
    out = "".join(book_analysis.stream_book_answer(
        about_state(), "Q", [], None, groq))
    assert "try again" in out and "copyright" not in out


# ---------- intro line ----------

def test_intro_lines():
    full = {"title": "Frankenstein", "author": "Mary Shelley",
            "source_name": "Project Gutenberg",
            "source_url": "https://www.gutenberg.org/ebooks/84", "basis": "full"}
    text = book_finder.book_found_intro(full)
    assert "[Project Gutenberg](https://www.gutenberg.org/ebooks/84)" in text
    assert "public-domain" in text
    assert "still under copyright" in book_finder.book_found_intro(about_state())
    assert list(book_finder.with_intro("Hi ", iter([]))) == []
    assert "".join(book_finder.with_intro("Hi ", iter(["a", "b"]))) == "Hi ab"


def test_odd_addresses_do_not_count_as_allowed_hosts():
    from book_finder import FULL_TEXT_HOSTS, _host_allowed
    assert _host_allowed("https://www.gutenberg.org/ebooks/84", FULL_TEXT_HOSTS)
    assert _host_allowed("https://archive.org/download/x", FULL_TEXT_HOSTS)
    for url in ("https://evil.com\\@www.gutenberg.org/x",
                "https://evil.com\\.gutenberg.org/x",
                "https://www.gutenberg.org@evil.com/x"):
        assert not _host_allowed(url, FULL_TEXT_HOSTS), url


@pytest.mark.parametrize("text,title", [
    ("Tell me about the book The Hobbit", "The Hobbit"),
    ("What is the book Hatchet about?", "Hatchet"),
    ("what's the book Holes about", "Holes"),
    ("give me a summary of the book Holes", "Holes"),
    ("Give me a quick summary of the book The Giver", "The Giver"),
    ("what happens in the book Wonder", "Wonder"),
    ("explain the book Charlotte's Web please", "Charlotte's Web"),
    ("Please tell me about the book called 'Matilda'.", "Matilda"),
])
def test_more_ways_to_ask_about_a_book_by_name(text, title):
    assert find_book_request(text) == title


@pytest.mark.parametrize("text", [
    # Not a book: a virus, a club, a report, or the book that is already loaded.
    "tell me about the novel coronavirus",
    "tell me about the book club",
    "summarize the book club",
    "tell me about the book report",
    "tell me about the book",
    "what is the book about",
    "what is the book I uploaded about",
    "what is the book on volcanoes about",
    "tell me about the book I uploaded",
    "explain the book to me",
    "describe the book in simple words",
    "explain photosynthesis",
    "what is the capital of France",
])
def test_other_messages_are_still_not_book_requests(text):
    assert find_book_request(text) is None


# Words added after the title ("for my homework", "chapter by chapter") are not
# part of the title; left in, they stopped the book from being found.
@pytest.mark.parametrize("text, title", [
    ("summarize the book The Hobbit for my homework", "The Hobbit"),
    ("summarise the book Holes, chapter by chapter", "Holes"),
    ("analyze the book Holes by Louis Sachar for my english class",
     "Holes by Louis Sachar"),
    ("explain the book Wonder in simple words", "Wonder"),
    ("summarize the book Holes briefly for school please", "Holes"),
    ("summarize the book The Hobbit for my homework, in detail", "The Hobbit"),
    ("analyze the book Holes for my class presentation", "Holes"),
    # Real titles that contain the same little words are left alone.
    ("tell me about the book Waiting for Superman", "Waiting for Superman"),
    ("review the book A Letter for My Mother", "A Letter for My Mother"),
    ("analyze the book Brief Answers to the Big Questions",
     "Brief Answers to the Big Questions"),
])
def test_words_after_the_title_are_not_part_of_the_title(text, title):
    assert find_book_request(text) == title


def test_only_a_request_tail_is_not_a_book_request():
    assert find_book_request("analyze the book chapter by chapter") is None
