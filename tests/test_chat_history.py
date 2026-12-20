"""Past conversations: saving, listing, reopening (no model calls)."""

import os
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from chat_history import (
    clear_current_chat,
    conversation_title,
    discard_last_question,
    open_conversation,
    save_current_chat,
    sidebar_label,
    start_new_chat,
)

APP_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")


def chat(question):
    return [{"role": "user", "content": question},
            {"role": "assistant", "content": "answer to " + question}]


def new_state(messages=None):
    return {"messages": messages or [], "conversations": []}


# ---------------- plain logic ----------------

def test_title_is_the_first_question_and_is_shortened():
    assert conversation_title(chat("Why is the sky blue?")) == "Why is the sky blue?"
    long_title = conversation_title(chat("x" * 100))
    assert long_title.endswith("…") and len(long_title) <= 29
    assert conversation_title([]) == "Chat"
    # Messy spacing is tidied up.
    assert conversation_title(chat("a   b\nc")) == "a b c"


def test_saving_the_same_chat_twice_does_not_duplicate_it():
    state = new_state(chat("one"))
    save_current_chat(state)
    save_current_chat(state)
    assert state["conversations"] == [chat("one")]
    # More messages in the same chat update the saved copy.
    state["messages"] = chat("one") + chat("two")
    save_current_chat(state)
    assert len(state["conversations"]) == 1
    assert len(state["conversations"][0]) == 4


def test_an_empty_chat_is_never_saved():
    state = new_state()
    save_current_chat(state)
    start_new_chat(state)
    assert state["conversations"] == []


def test_new_chat_saves_current_and_clears_everything_for_that_chat():
    state = new_state(chat("one"))
    state.update(page_context="page", book={"title": "B"}, picture={"name": "p"})
    start_new_chat(state)
    assert state["messages"] == []
    assert state["conversations"] == [chat("one")]
    assert state["active_conversation"] is None
    assert not any(k in state for k in ("page_context", "book", "picture"))


def test_opening_a_past_chat_saves_the_current_one_first():
    state = new_state(chat("one"))
    start_new_chat(state)
    state["messages"] = chat("two")  # a new chat in progress

    assert open_conversation(state, 0) is True

    assert state["messages"] == chat("one")
    assert state["conversations"] == [chat("one"), chat("two")]
    assert state["active_conversation"] == 0


def test_leaving_a_reopened_chat_updates_it_instead_of_copying_it():
    state = new_state(chat("one"))
    start_new_chat(state)
    state["messages"] = chat("two")
    open_conversation(state, 0)
    state["messages"] = chat("one") + chat("one more")  # continue chat one

    start_new_chat(state)

    assert len(state["conversations"]) == 2
    assert len(state["conversations"][0]) == 4
    assert state["messages"] == []


def test_opening_the_chat_already_shown_changes_nothing():
    state = new_state(chat("one"))
    save_current_chat(state)
    assert open_conversation(state, 0) is True
    assert state["messages"] == chat("one")
    assert state["conversations"] == [chat("one")]


def test_opening_a_missing_chat_is_ignored():
    state = new_state(chat("one"))
    assert open_conversation(state, 5) is False
    assert open_conversation(state, -1) is False
    assert state["messages"] == chat("one")


def test_clearing_a_reopened_chat_removes_it_from_the_list():
    state = new_state(chat("one"))
    start_new_chat(state)
    state["messages"] = chat("two")
    save_current_chat(state)  # saved as index 1 and shown
    clear_current_chat(state)
    assert state["messages"] == []
    assert state["conversations"] == [chat("one")]
    assert state["active_conversation"] is None


# ---------------- the real app ----------------

def fake_groq():
    groq_client = MagicMock()

    def answer(**kwargs):
        chunk = MagicMock()
        chunk.choices = [MagicMock()]
        chunk.choices[0].delta.content = "Sure!"
        return iter([chunk])

    groq_client.chat.completions.create.side_effect = answer
    return groq_client


def labels_in_sidebar(app):
    return [b.label for b in app.button if b.label.startswith("💬")]


def test_sidebar_lists_past_chats_and_clicking_one_reopens_it():
    env = {"GROQ_API_KEY": "test"}
    with patch.dict(os.environ, env, clear=False), \
         patch("groq.Groq", return_value=fake_groq()):
        os.environ.pop("TAVILY_API_KEY", None)
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        assert labels_in_sidebar(app) == []

        app.chat_input[0].set_value("First question").run()
        # The new chat is listed straight away, not one question late.
        assert labels_in_sidebar(app) == ["💬 First question"]

        next(b for b in app.button if "New Chat" in b.label).click().run()
        app.chat_input[0].set_value("Second question").run()
        assert labels_in_sidebar(app) == [
            "💬 Second question", "💬 First question"]  # newest first

        next(b for b in app.button
             if b.label == "💬 First question").click().run()

        assert not app.exception
        users = [m["content"] for m in app.session_state["messages"]
                 if m["role"] == "user"]
        assert users == ["First question"]
        # Nothing was lost or duplicated.
        assert len(app.session_state["conversations"]) == 2
        assert sorted(labels_in_sidebar(app)) == [
            "💬 First question", "💬 Second question"]
        assert app.session_state["active_conversation"] == 0

        # Keep chatting in the reopened chat, then go back to the other one.
        app.chat_input[0].set_value("Another for first").run()
        next(b for b in app.button
             if b.label == "💬 Second question").click().run()
        assert len(app.session_state["conversations"]) == 2
        assert len(app.session_state["conversations"][0]) == 4
        assert [m["content"] for m in app.session_state["messages"]
                if m["role"] == "user"] == ["Second question"]


# ---------------- taking back a question that got no answer ----------------

def test_failed_first_question_leaves_no_ghost_chat():
    state = new_state([{"role": "user", "content": "hello"}])
    save_current_chat(state)
    assert len(state["conversations"]) == 1

    assert discard_last_question(state) is True

    assert state["messages"] == []
    assert state["conversations"] == []
    assert state["active_conversation"] is None
    # "New Chat" afterwards has nothing left over either.
    start_new_chat(state)
    assert state["conversations"] == []


def test_failed_follow_up_keeps_the_earlier_answers_saved():
    state = new_state(chat("one"))
    save_current_chat(state)
    state["messages"].append({"role": "user", "content": "two"})
    save_current_chat(state)

    assert discard_last_question(state) is True

    assert state["messages"] == chat("one")
    assert state["conversations"] == [chat("one")]
    assert state["active_conversation"] == 0


def test_a_finished_answer_is_never_removed():
    state = new_state(chat("one"))
    save_current_chat(state)
    assert discard_last_question(state) is False
    assert state["messages"] == chat("one")
    assert discard_last_question(new_state()) is False


def test_other_saved_chats_are_untouched_and_picture_is_shown_again():
    state = new_state(chat("old"))
    start_new_chat(state)
    state["messages"] = [{"role": "user", "content": "what is this?",
                          "image": b"png"}]
    state["picture"] = {"name": "a.png", "shown": True}
    save_current_chat(state)

    discard_last_question(state)

    assert state["conversations"] == [chat("old")]
    assert state["picture"]["shown"] is False


# ---------------- names for ready-made questions ----------------

def test_a_ready_made_question_uses_its_own_short_title():
    from chat_history import short_label
    chat_with_title = [
        {"role": "user", "title": "🔗 example.com",
         "content": "Please summarize this page and explain the main ideas: "
                    "https://example.com/volcano"},
        {"role": "assistant", "content": "Volcanoes are..."},
    ]
    assert conversation_title(chat_with_title) == "🔗 example.com"
    # Without a title the question itself is used, as before.
    assert conversation_title(chat("hi there")) == "hi there"
    # An empty or missing title falls back to the question.
    blank = [{"role": "user", "title": "  ", "content": "Why?"}]
    assert conversation_title(blank) == "Why?"
    # Long names are shortened like any other title.
    long_one = [{"role": "user", "title": "📖 " + "x" * 80, "content": "q"}]
    assert conversation_title(long_one).endswith("…")
    assert short_label("🎨", "  a   dragon ") == "🎨 a dragon"
    assert short_label("🎨", "   ") == ""


def test_website_box_chat_is_named_after_the_site_not_the_question():
    from tests.test_app_website import PAGE, run
    from tests.test_app_fallback import fake_groq
    groq_client = fake_groq("Volcanoes are openings in the Earth.")
    app, _, _, _ = run("https://example.com/volcano", groq_client,
                       use_box=True)
    assert not app.exception
    first = app.session_state["messages"][0]
    assert first["title"] == "🔗 example.com"
    assert first["content"].startswith("Please summarize this page")
    assert app.session_state["conversations"][0] == app.session_state["messages"]
    assert conversation_title(app.session_state["conversations"][0]) \
        == "🔗 example.com"
    assert "pending_title" not in app.session_state
    # The model still only gets role and content.
    sent = groq_client.chat.completions.create.call_args.kwargs["messages"]
    assert all(set(m) == {"role", "content"} for m in sent)


def test_a_typed_question_never_gets_a_leftover_title():
    from tests.test_app_website import run
    from tests.test_app_fallback import fake_groq
    groq_client = fake_groq("It is blue.")
    app, _, _, _ = run("Why is the sky blue?", groq_client,
                       preset={"pending_title": "🔗 stale.example"})
    first = app.session_state["messages"][0]
    assert "title" not in first
    assert "pending_title" not in app.session_state


# ---------------- chat names are shown as typed, not as Markdown ----------------

def test_sidebar_label_escapes_everything_markdown_would_change():
    assert sidebar_label("What is a cell?") == "What is a cell?"
    assert sidebar_label("2*3*4") == "2\\*3\\*4"
    assert sidebar_label("snake_case") == "snake\\_case"
    assert sidebar_label("$5 + $10") == "\\$5 \\+ \\$10"
    assert sidebar_label("[click](https://x.example)") == (
        "\\[click\\]\\(https\\://x\\.example\\)")
    assert sidebar_label(":red[x]") == "\\:red\\[x\\]"
    assert sidebar_label("a\\b") == "a\\\\b"
    assert sidebar_label(None) == ""


def test_sidebar_label_does_not_change_the_saved_title():
    conversation = chat("what is 2*3*4")
    assert conversation_title(conversation) == "what is 2*3*4"


def test_sidebar_shows_a_maths_question_exactly_as_typed():
    env = {"GROQ_API_KEY": "test"}
    with patch.dict(os.environ, env, clear=False), \
         patch("groq.Groq", return_value=fake_groq()):
        os.environ.pop("TAVILY_API_KEY", None)
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        app.chat_input[0].set_value("what is 2*3*4?").run()
        assert not app.exception
        # Streamlit draws the label as Markdown: unescaped, the stars would
        # make "3" italic and the title would read "what is 234?".
        assert labels_in_sidebar(app) == ["💬 what is 2\\*3\\*4?"]
        # The question itself and the saved chat are untouched.
        assert app.session_state["messages"][0]["content"] == "what is 2*3*4?"
