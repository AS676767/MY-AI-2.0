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
