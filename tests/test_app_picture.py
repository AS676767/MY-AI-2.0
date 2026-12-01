"""Runs the real app.py for the 'Ask about a picture' feature with fakes."""

import io
import os
from unittest.mock import MagicMock, patch

from PIL import Image
from streamlit.testing.v1 import AppTest

from safety import REFUSAL_UNCHECKED, REFUSAL_UNSUITABLE_PICTURE
from tests.test_app_fallback import APP_PATH, fake_groq


def png_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), "blue").save(buffer, format="PNG")
    return buffer.getvalue()


def run(question="", *, verdict="ok", gemini_pieces=None, groq_answer="Groq answer",
        upload=("sky.png", None, "image/png"), followups=(), upload_first=True,
        after=None, before=None):
    groq_client = fake_groq(groq_answer)
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": []}
    env = {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"}
    if gemini_pieces is not None:
        env["GEMINI_API_KEY"] = "test-gemini"
    fake_gemini = MagicMock() if gemini_pieces is not None else None
    file = (upload[0], upload[1] if upload[1] is not None else png_bytes(), upload[2])

    with patch.dict(os.environ, env, clear=False), \
         patch("groq.Groq", return_value=groq_client), \
         patch("tavily.TavilyClient", return_value=tavily_client), \
         patch("gemini_client.make_client", return_value=fake_gemini), \
         patch("vision_analysis.stream_gemini",
               side_effect=lambda *a, **k: iter(
                   gemini_pieces if gemini_pieces is not None else [])) as stream, \
         patch("vision_analysis.check_picture_age_appropriate",
               return_value=verdict) as check:
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        if before:
            before(app)
        if upload_first:
            app.file_uploader(key="picture_file").set_value(file)
        app.text_input(key="picture_question").set_value(question)
        [b for b in app.button if b.label == "Ask about this picture"][0].click().run()
        for followup in followups:
            app.chat_input[0].set_value(followup).run()
        if after:
            after(app)
    return app, groq_client, check, stream


def all_text(app):
    return "\n".join(m.value for m in app.markdown)


def warnings(app):
    return "\n".join(w.value for w in app.warning)


def test_picture_is_checked_then_answered_by_gemini():
    app, groq, check, stream = run("What colour is it?",
                                   gemini_pieces=["It is ", "blue."])
    assert not app.error and not app.exception
    check.assert_called_once()
    assert "It is blue." in all_text(app)
    assert stream.call_count == 1
    groq.chat.completions.create.assert_not_called()
    assert app.session_state["picture"]["name"] == "sky.png"
    assert app.session_state.messages[0]["content"] == "What colour is it?"
    assert app.session_state.messages[0]["image"]     # shown with the first question


def test_blank_question_uses_a_default_one():
    app, groq, check, stream = run("", gemini_pieces=["A blue square."])
    assert not app.exception
    assert "Please explain it simply" in app.session_state.messages[0]["content"]


def test_followups_reuse_the_picture_and_do_not_recheck_it():
    app, groq, check, stream = run("What?", gemini_pieces=["A"],
                                   followups=("And the corner?",))
    assert check.call_count == 1
    assert stream.call_count == 2
    # the picture goes along with every question, but is only shown once
    assert [bool(m.get("image")) for m in app.session_state.messages
            if m["role"] == "user"] == [True, False]


def test_no_gemini_key_uses_groq_vision():
    app, groq, check, stream = run("What?", gemini_pieces=None,
                                   groq_answer="Groq sees blue.")
    assert not app.error and not app.exception
    assert "Groq sees blue." in all_text(app)
    stream.assert_not_called()
    kwargs = groq.chat.completions.create.call_args.kwargs
    assert kwargs["messages"][-1]["content"][1]["type"] == "image_url"


def test_unsuitable_picture_is_refused_politely_and_not_used():
    app, groq, check, stream = run("What?", verdict="unsuitable",
                                   gemini_pieces=["should not appear"])
    assert REFUSAL_UNSUITABLE_PICTURE in warnings(app)
    assert "picture" not in app.session_state
    assert not app.session_state.messages
    stream.assert_not_called()
    groq.chat.completions.create.assert_not_called()


def test_unchecked_picture_is_not_used():
    app, groq, check, stream = run("What?", verdict="unchecked", gemini_pieces=["x"])
    assert REFUSAL_UNCHECKED in warnings(app)
    assert "picture" not in app.session_state
    stream.assert_not_called()


def test_wrong_file_type_gives_a_friendly_message_and_skips_the_check():
    app, groq, check, stream = run("What?", upload=("notes.png", b"not a picture", "image/png"))
    assert "couldn't open that picture" in warnings(app)
    check.assert_not_called()
    assert "picture" not in app.session_state


def test_no_file_chosen_asks_for_one():
    app, groq, check, stream = run("What?", upload_first=False)
    assert "Upload a picture first" in warnings(app)
    check.assert_not_called()


def test_new_chat_forgets_the_picture():
    def new_chat(app):
        [b for b in app.button if "New Chat" in b.label][0].click().run()

    app, *_ = run("What?", gemini_pieces=["A"], after=new_chat)
    assert "picture" not in app.session_state
    assert not app.session_state.messages


def test_loading_a_picture_replaces_a_loaded_book():
    with patch("book_reader.check_text_age_appropriate", return_value="ok"):
        app, *_ = run("What?", gemini_pieces=["A"], before=lambda a: (
            a.text_area(key="book_text").set_value("[Page 1]\n" + "A dragon sleeps. " * 30),
            [b for b in a.button if b.label == "Load this book"][0].click().run()))
    assert "book" not in app.session_state
    assert "picture" in app.session_state
