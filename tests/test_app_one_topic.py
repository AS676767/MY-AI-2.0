"""A shared page, a found book and a loaded picture replace each other, so the
banner on screen always matches what the next question is answered from."""

from tests.test_app_book import BOOK_TEXT
from tests.test_app_book_finder import full_book, run as run_finder
from book_finder import FindOutcome
from tests.test_app_website import PAGE, run as run_page
from tests.test_app_fallback import fake_groq


def test_page_shared_while_book_loaded_is_the_new_topic():
    groq = fake_groq("Volcanoes are openings in the Earth.")
    app, fetch, check, _ = run_page(
        "Summarize https://example.com/volcano please", groq,
        preset={"book": {"title": "Dragon Book", "kind": "txt",
                         "text": BOOK_TEXT, "pages": None},
                "book_intro_pending": True,
                "picture": {"id": "x", "name": "sky.png", "mime": "image/jpeg",
                            "data": b"x", "width": 1, "height": 1,
                            "shown": True}})
    assert not app.exception
    assert app.session_state["page_context"]["url"] == PAGE.url
    assert "book" not in app.session_state
    assert "book_intro_pending" not in app.session_state
    assert "picture" not in app.session_state


def test_refused_page_keeps_the_book():
    groq = fake_groq("unused")
    app, fetch, check, _ = run_page(
        "Summarize https://example.com/volcano please", groq, verdict="unsuitable",
        preset={"book": {"title": "Dragon Book", "kind": "txt",
                         "text": BOOK_TEXT, "pages": None}})
    assert "page_context" not in app.session_state
    assert app.session_state["book"]["title"] == "Dragon Book"


def test_finding_a_book_in_chat_replaces_the_loaded_picture():
    outcome = FindOutcome("ok", book=full_book())
    app, groq, gemini, finder = run_finder(
        outcome, question="Analyze the book Frankenstein",
        preset={"picture": {"id": "x", "name": "sky.png", "mime": "image/jpeg",
                            "data": b"x", "width": 1, "height": 1,
                            "shown": True}})
    assert not app.exception
    assert app.session_state["book"]["title"] == "Frankenstein"
    assert "picture" not in app.session_state
