"""Runs the real app.py for the 'Analyze a book' feature with fakes."""

import os
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from safety import REFUSAL_UNCHECKED, REFUSAL_UNSUITABLE_BOOK
from tests.test_app_fallback import APP_PATH, fake_groq

BOOK_TEXT = ("[Page 1]\n" + "The dragon guarded the golden mountain. " * 30)


def run(question=None, *, verdict="ok", gemini_pieces=None, load=True,
        text=BOOK_TEXT, groq_answer="Groq answer", extra_env=None, followups=(), after=None):
    groq_client = fake_groq(groq_answer)
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": []}
    env = {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"}
    if gemini_pieces is not None:
        env["GEMINI_API_KEY"] = "test-gemini"
    env.update(extra_env or {})
    fake_gemini = MagicMock() if gemini_pieces is not None else None

    with patch.dict(os.environ, env, clear=False), \
         patch("groq.Groq", return_value=groq_client), \
         patch("tavily.TavilyClient", return_value=tavily_client), \
         patch("gemini_client.make_client",
               return_value=fake_gemini), \
         patch("book_reader.check_text_age_appropriate",
               return_value=verdict) as check, \
         patch("book_analysis.stream_gemini",
               side_effect=lambda *a, **k: iter(gemini_pieces or [])) as stream:
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        if load:
            app.text_area(key="book_text").set_value(text)
            app.text_input(key="book_title").set_value("Dragon Book")
            [b for b in app.button if b.label == "Load this book"][0].click().run()
        if question:
            app.chat_input[0].set_value(question).run()
        for followup in followups:
            app.chat_input[0].set_value(followup).run()
        if after:
            after(app)
    return app, groq_client, check, stream


def all_text(app):
    return "\n".join(m.value for m in app.markdown)


def test_pasted_book_is_checked_loaded_and_answered_by_gemini():
    app, groq, check, stream = run("Who guards the mountain?",
                                   gemini_pieces=["The ", "dragon."])
    assert not app.error and not app.exception
    check.assert_called_once()
    assert "The dragon." in all_text(app)
    assert stream.call_count == 1
    groq.chat.completions.create.assert_not_called()
    assert app.session_state["book"]["title"] == "Dragon Book"


def test_followups_reuse_the_cached_book_without_rereading_it():
    app, groq, check, stream = run("Who?", gemini_pieces=["A"],
                                   followups=("And where?",))
    assert check.call_count == 1               # checked once, not per question
    assert stream.call_count == 2
    first, second = (c.args[1] for c in stream.call_args_list)
    assert first[0] == second[0]               # same book prefix both times


def test_no_gemini_key_uses_groq_fallback():
    app, groq, check, stream = run("Who guards the mountain?",
                                   gemini_pieces=None,
                                   groq_answer="The dragon does.")
    assert not app.error and not app.exception
    assert "The dragon does." in all_text(app)
    stream.assert_not_called()
    assert groq.chat.completions.create.called


def test_unsuitable_book_is_refused_and_not_loaded():
    app, groq, check, stream = run(verdict="unsuitable",
                                   gemini_pieces=["SHOULD NOT APPEAR"])
    assert REFUSAL_UNSUITABLE_BOOK in [w.value for w in app.warning]
    assert "book" not in app.session_state
    stream.assert_not_called()


def test_failed_safety_check_means_book_is_not_used():
    app, *_ = run(verdict="unchecked", gemini_pieces=["x"])
    assert REFUSAL_UNCHECKED in [w.value for w in app.warning]
    assert "book" not in app.session_state


def test_too_little_text_gives_friendly_warning():
    app, *_ = run(text="Hi", gemini_pieces=["x"])
    assert any("enough text" in w.value for w in app.warning)
    assert "book" not in app.session_state


def test_nothing_to_load_gives_friendly_warning():
    app, *_ = run(text="", gemini_pieces=["x"])
    assert any("Upload a file" in w.value for w in app.warning)


def test_remove_book_returns_to_normal_chat():
    def remove(app):
        [b for b in app.button if b.label == "Remove the book"][0].click().run()
    app, *_ = run(gemini_pieces=["x"], after=remove)
    assert "book" not in app.session_state


def test_new_chat_forgets_the_book():
    def new_chat(app):
        [b for b in app.button if "New Chat" in b.label][0].click().run()
    app, *_ = run(gemini_pieces=["x"], after=new_chat)
    assert "book" not in app.session_state


def test_normal_questions_still_work_without_a_book():
    app, groq, check, stream = run("What is 2 + 2?", load=False,
                                   gemini_pieces=["unused"],
                                   groq_answer="4")
    assert "4" in all_text(app)
    stream.assert_not_called()
    check.assert_not_called()


def test_privacy_notice_shown_only_with_a_gemini_key():
    with_key, *_ = run(load=False, gemini_pieces=["x"])
    without_key, *_ = run(load=False, gemini_pieces=None)
    marker = "may use free-version content"
    assert any(marker in c.value for c in with_key.caption)
    assert not any(marker in c.value for c in without_key.caption)
