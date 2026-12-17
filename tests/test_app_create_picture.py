"""Runs the real app.py for creating pictures (P10) with everything faked."""

import os
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from picture_maker import (
    CAPTION,
    LIMIT_MESSAGE,
    OFF_MESSAGE,
    CreateResult,
)
from safety import REFUSAL_UNSUITABLE_REQUEST
from tests.test_app_fallback import APP_PATH, fake_groq
from tests.test_app_picture import png_bytes
from vision_analysis import prepare_picture

ACCOUNT = "0123456789abcdef0123456789abcdef"
KEYS = {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test",
        "CLOUDFLARE_ACCOUNT_ID": ACCOUNT, "CLOUDFLARE_API_TOKEN": "tok"}


def ok_result():
    return CreateResult("ok", "Here you go!", picture=prepare_picture("c.png", png_bytes()),
                        generated=True)


def run(messages, *, env=KEYS, result=None, setup=None):
    groq = fake_groq("A normal answer.")
    tavily = MagicMock()
    tavily.search.return_value = {"results": []}
    maker = MagicMock(return_value=result or ok_result())
    with patch.dict(os.environ, env, clear=False), \
         patch("groq.Groq", return_value=groq), \
         patch("tavily.TavilyClient", return_value=tavily), \
         patch("picture_maker.create_picture", maker):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        if setup:
            setup(app)
        for message in messages:
            app.chat_input[0].set_value(message).run()
    return app, groq, maker


def texts(app):
    return "\n".join(m.value for m in app.markdown)


def test_a_drawing_request_shows_the_picture_with_a_label():
    app, groq, maker = run(["draw a friendly dragon"])
    assert not app.exception and not app.error
    maker.assert_called_once()
    assert maker.call_args.args[2] == "a friendly dragon"
    assert maker.call_args.args[3:] == (ACCOUNT, "tok")
    assert "Here you go!" in texts(app)
    assert any(CAPTION == c.value for c in app.caption)
    reply = app.session_state.messages[-1]
    assert reply["role"] == "assistant" and len(reply["pictures"]) == 1
    # a picture request is not answered by the chat model
    groq.chat.completions.create.assert_not_called()
    assert app.session_state["pictures_created"] == 1


def test_a_refused_idea_shows_the_polite_message_and_no_picture():
    refused = CreateResult("unsuitable", REFUSAL_UNSUITABLE_REQUEST)
    app, *_ = run(["draw a scary monster with blood"], result=refused)
    assert REFUSAL_UNSUITABLE_REQUEST in texts(app)
    assert not app.session_state.messages[-1].get("pictures")
    assert app.session_state.get("pictures_created", 0) == 0


def test_without_cloudflare_keys_the_feature_is_hidden_and_chat_is_friendly():
    env = {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test",
           "CLOUDFLARE_ACCOUNT_ID": "", "CLOUDFLARE_API_TOKEN": ""}
    app, groq, maker = run(["draw a cat"], env=env)
    assert not app.exception
    assert OFF_MESSAGE in texts(app)
    maker.assert_not_called()
    assert not [t for t in app.tabs if "Create" in t.label]


def test_the_create_tab_exists_when_a_key_is_set():
    app, *_ = run([])
    assert [t for t in app.tabs if "Create" in t.label]


def test_the_create_tab_button_makes_a_picture():
    def click(app):
        app.text_input(key="create_text").set_value("a red balloon")
        [b for b in app.button if b.label == "Create this picture"][0].click().run()

    app, groq, maker = run([], setup=click)
    maker.assert_called_once()
    assert maker.call_args.args[2] == "a red balloon"
    assert app.session_state.messages[-1].get("pictures")


def test_empty_create_tab_asks_for_a_description():
    def click(app):
        [b for b in app.button if b.label == "Create this picture"][0].click().run()

    app, groq, maker = run([], setup=click)
    maker.assert_not_called()
    assert any("Describe the picture first" in w.value for w in app.warning)


def test_the_per_session_limit_stops_more_pictures():
    def preset(app):
        app.session_state["pictures_created"] = 99

    app, groq, maker = run(["draw a cat"], setup=preset)
    maker.assert_not_called()
    assert LIMIT_MESSAGE in texts(app)


def test_questions_about_drawing_still_go_to_the_normal_chat():
    app, groq, maker = run(["how do I draw a cat?"])
    maker.assert_not_called()
    assert "A normal answer." in texts(app)


def test_a_link_in_the_message_is_not_a_drawing_request():
    with patch("web_reader.open_page_for_students") as opener:
        opener.return_value = MagicMock(status="refused", message="no")
        app, groq, maker = run(["draw a picture of https://example.com"])
    maker.assert_not_called()


def test_a_drawing_that_also_asks_for_an_answer_is_answered_by_the_chat():
    # "draw ... and find its area": no free picture is spent on the sum, and
    # the student gets an answer for the second part.
    app, groq, maker = run(["draw a triangle with sides 3, 4 and 5 and find its area"])
    maker.assert_not_called()
    assert "A normal answer." in texts(app)
    assert app.session_state.get("pictures_created", 0) == 0
