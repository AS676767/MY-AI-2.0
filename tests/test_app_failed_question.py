"""A question MY AI could not answer must not stay in the sidebar list.

The list is drawn before the answer is written (so a new chat shows up at
once). When the answer then fails, the question is taken back and the page
is drawn again with a short notice, so a chat that no longer exists does not
stay in the sidebar until the student clicks something.
"""

import os
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from tests.test_app_fallback import fake_chunk, fake_groq

APP_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")
ENV = {"GROQ_API_KEY": "test"}


def chat_buttons(app):
    return [b.label for b in app.sidebar.button if b.label.startswith("💬")]


def run(client, *questions):
    with patch.dict(os.environ, ENV, clear=False), \
         patch("groq.Groq", return_value=client):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        for question in questions:
            app.chat_input[0].set_value(question).run()
    return app


def failing_groq():
    client = MagicMock()
    client.chat.completions.create.side_effect = RuntimeError("Groq is down")
    return client


def test_failed_first_question_leaves_no_chat_in_the_sidebar():
    app = run(failing_groq(), "What is a cell?")

    assert app.error
    assert chat_buttons(app) == []
    assert any("Your chats will show up here." in c.value
               for c in app.sidebar.caption)
    assert app.session_state.conversations == []


def test_the_student_still_sees_their_question_with_the_friendly_message():
    app = run(failing_groq(), "What is a cell?")

    assert [e.value for e in app.error] == [
        "Sorry, something went wrong. Please try again."]
    assert [m.value for m in app.chat_message[0].markdown] == ["What is a cell?"]
    assert app.chat_message[0].name == "user"
    assert app.chat_message[1].name == "assistant"
    # Nothing was kept: the saved chat is empty.
    assert app.session_state.messages == []


def test_the_notice_goes_away_on_the_next_question():
    client = failing_groq()
    with patch.dict(os.environ, ENV, clear=False), \
         patch("groq.Groq", return_value=client):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        app.chat_input[0].set_value("What is a cell?").run()
        assert app.error
        client.chat.completions.create.side_effect = (
            lambda **kwargs: iter([fake_chunk("A cell is a tiny unit of life.")]))
        app.chat_input[0].set_value("What is a cell?").run()

    assert not app.error
    assert [m["role"] for m in app.session_state.messages] == [
        "user", "assistant"]
    assert chat_buttons(app) == ["💬 What is a cell?"]


def test_empty_answer_leaves_no_chat_in_the_sidebar():
    # A reply with no text at all ("I couldn't put an answer together").
    client = MagicMock()
    client.chat.completions.create.side_effect = (
        lambda **kwargs: iter([fake_chunk("")]))
    app = run(client, "What is a cell?")

    assert any("couldn't put an answer together" in w.value
               for w in app.warning)
    assert [m.value for m in app.chat_message[0].markdown] == ["What is a cell?"]
    assert chat_buttons(app) == []
    assert app.session_state.conversations == []


def test_failed_question_in_a_chat_keeps_that_chat_in_the_sidebar_once():
    client = fake_groq("A cell is the smallest living unit.")
    with patch.dict(os.environ, ENV, clear=False), \
         patch("groq.Groq", return_value=client):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        app.chat_input[0].set_value("What is a cell?").run()
        assert chat_buttons(app) == ["💬 What is a cell?"]
        # Now Groq breaks for the follow-up question.
        client.chat.completions.create.side_effect = RuntimeError("down")
        app.chat_input[0].set_value("And what is an atom?").run()

    assert app.error
    assert chat_buttons(app) == ["💬 What is a cell?"]
    assert [m["role"] for m in app.session_state.messages] == [
        "user", "assistant"]


def test_failed_question_in_a_new_chat_does_not_add_a_ghost_next_to_old_chats():
    client = fake_groq("A cell is the smallest living unit.")
    with patch.dict(os.environ, ENV, clear=False), \
         patch("groq.Groq", return_value=client):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        app.chat_input[0].set_value("What is a cell?").run()
        app.sidebar.button[0].click().run()          # ＋ New Chat
        client.chat.completions.create.side_effect = RuntimeError("down")
        app.chat_input[0].set_value("What is an atom?").run()

    assert app.error
    assert chat_buttons(app) == ["💬 What is a cell?"]


def test_the_list_still_reopens_a_chat_after_a_failed_question():
    client = fake_groq("A cell is the smallest living unit.")
    with patch.dict(os.environ, ENV, clear=False), \
         patch("groq.Groq", return_value=client):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        app.chat_input[0].set_value("What is a cell?").run()
        app.sidebar.button[0].click().run()          # ＋ New Chat
        client.chat.completions.create.side_effect = RuntimeError("down")
        app.chat_input[0].set_value("What is an atom?").run()
        assert not app.exception
        [old_chat] = [b for b in app.sidebar.button
                      if b.label == "💬 What is a cell?"]
        old_chat.click().run()

    assert not app.exception
    assert [m["role"] for m in app.session_state.messages] == [
        "user", "assistant"]
    assert app.session_state.messages[0]["content"] == "What is a cell?"
