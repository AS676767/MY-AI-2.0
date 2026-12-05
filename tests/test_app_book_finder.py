"""Runs the real app.py for 'find a book on the internet' (P6) with fakes."""

import os
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from book_finder import FindOutcome
from book_reader import Book, book_from_text
from tests.test_app_fallback import APP_PATH, fake_groq
from tests.test_book_finder import DESCRIPTION, SENTENCE


def full_book():
    book = book_from_text("[Chapter: One]\n" + SENTENCE * 30, "Frankenstein")
    book.author, book.source_name = "Mary Shelley", "Project Gutenberg"
    book.source_url = "https://www.gutenberg.org/ebooks/84"
    return book


def about_book():
    return Book(title="Matilda", text=DESCRIPTION, kind="about", basis="about",
                author="Roald Dahl", source_name="description and reviews",
                links=[{"title": "Open Library",
                        "url": "https://openlibrary.org/works/OL2W"}])


def run(outcome, *, question=None, menu_title=None, gemini_pieces=("Gem", "ini"),
        preset=None):
    groq = fake_groq("Groq answer")
    tavily = MagicMock()
    tavily.search.return_value = {"results": []}
    env = {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test",
           "GEMINI_API_KEY": "test-gemini"}
    with patch.dict(os.environ, env, clear=False), \
         patch("groq.Groq", return_value=groq), \
         patch("tavily.TavilyClient", return_value=tavily), \
         patch("gemini_client.make_client", return_value=MagicMock()), \
         patch("book_analysis.stream_gemini",
               side_effect=lambda *a, **k: iter(gemini_pieces)) as gemini, \
         patch("book_finder.find_and_load_book", return_value=outcome) as finder:
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        for key, value in (preset or {}).items():
            app.session_state[key] = value
        if menu_title:
            app.text_input(key="find_book_title").set_value(menu_title)
            [b for b in app.button if b.label == "Find this book"][0].click().run()
        if question:
            app.chat_input[0].set_value(question).run()
    return app, groq, gemini, finder


def text(app):
    return "\n".join(m.value for m in app.markdown)


def test_chat_request_finds_the_book_and_answers_with_gemini():
    outcome = FindOutcome("ok", book=full_book())
    app, groq, gemini, finder = run(outcome, question="Analyze the book Frankenstein")
    assert not app.error and not app.exception
    finder.assert_called_once()
    assert finder.call_args.args[2] == "Frankenstein"
    shown = text(app)
    assert "Found:" in shown and "Project Gutenberg" in shown and "Gemini" in shown
    assert app.session_state["book"]["title"] == "Frankenstein"
    assert gemini.call_count == 1
    groq.chat.completions.create.assert_not_called()


def test_unsuitable_book_is_refused_and_nothing_is_kept():
    refusal = "I'm sorry, but I can't help with that book."
    app, groq, gemini, _ = run(FindOutcome("refused", refusal),
                               question="Analyze the book Something Bad")
    assert refusal in text(app)
    assert "book" not in app.session_state or not app.session_state["book"]
    gemini.assert_not_called()
    groq.chat.completions.create.assert_not_called()


def test_copyrighted_book_is_answered_from_the_description_by_groq():
    app, groq, gemini, _ = run(FindOutcome("ok", book=about_book()),
                               question="Summarize the book Matilda by Roald Dahl")
    shown = text(app)
    assert "still under copyright" in shown and "Groq answer" in shown
    assert "upload your own copy" in shown
    assert "https://openlibrary.org/works/OL2W" in shown
    gemini.assert_not_called()              # saves the free Gemini quota


def test_find_button_in_the_plus_menu_loads_the_book_and_gives_an_overview():
    app, groq, gemini, finder = run(FindOutcome("ok", book=full_book()),
                                    menu_title="Frankenstein")
    assert not app.error and not app.exception
    finder.assert_called_once()
    shown = text(app)
    assert "Found:" in shown and "Gemini" in shown
    assert any("Frankenstein" in i.value for i in app.info)


def test_find_button_shows_the_message_when_nothing_is_found():
    app, *_ = run(FindOutcome("not_found", "I couldn't find a book with that name."),
                  menu_title="Zzzz")
    assert any("couldn't find a book" in w.value for w in app.warning)
    assert not app.session_state["messages"]


def test_normal_questions_never_start_a_book_search():
    app, groq, gemini, finder = run(FindOutcome("not_found", "x"),
                                    question="What is the book about?")
    finder.assert_not_called()
    assert "Groq answer" in text(app)
