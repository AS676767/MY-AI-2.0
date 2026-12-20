"""A saved chat keeps the book, page or picture it was about (no model calls)."""

from chat_history import (
    MAX_CHATS_WITH_CONTEXT,
    clear_current_chat,
    discard_last_question,
    open_conversation,
    save_current_chat,
    start_new_chat,
)
from tests.test_app_book import run
from tests.test_chat_history import chat

BOOK = {"title": "Dragon Book", "text": "[Page 1] dragons", "id": "b1"}


def state_with_chat(question="one", **context):
    state = {"messages": chat(question), "conversations": []}
    state.update(context)
    return state


# ---------------- plain logic ----------------

def test_reopening_a_chat_brings_back_its_book():
    state = state_with_chat("about the book", book=BOOK)
    start_new_chat(state)
    assert "book" not in state                      # a new chat starts clean
    state["messages"] = chat("something else")
    assert open_conversation(state, 0)
    assert state["book"] == BOOK
    assert [m["content"] for m in state["messages"]][0] == "about the book"


def test_a_chat_without_a_book_does_not_get_one_from_another_chat():
    state = state_with_chat("one")
    start_new_chat(state)
    state["messages"] = chat("two")
    state["book"] = BOOK
    start_new_chat(state)                           # chat two (with the book) saved
    open_conversation(state, 0)                     # chat one: no book
    assert "book" not in state
    open_conversation(state, 1)
    assert state["book"] == BOOK


def test_page_and_picture_come_back_too_but_not_the_intro_flag():
    page = {"url": "https://example.com", "title": "T", "text": "x" * 60,
            "approved": False}
    picture = {"name": "cat.png", "data": b"1", "shown": True}
    state = state_with_chat(page_context=page, picture=picture,
                            book_intro_pending=True)
    start_new_chat(state)
    state["messages"] = chat("other")
    open_conversation(state, 0)
    assert state["page_context"] == page
    assert state["picture"] == picture
    assert "book_intro_pending" not in state


def test_removing_the_book_is_remembered_by_the_saved_chat():
    state = state_with_chat(book=BOOK)
    save_current_chat(state)
    state.pop("book")                               # "Remove the book"
    save_current_chat(state)
    start_new_chat(state)
    state["messages"] = chat("other")
    open_conversation(state, 0)
    assert "book" not in state


def test_clearing_a_chat_removes_its_context_and_keeps_the_others_aligned():
    state = state_with_chat("one", book=BOOK)
    start_new_chat(state)
    other = {"title": "Other", "text": "t", "id": "b2"}
    state["messages"] = chat("two")
    state["book"] = other
    save_current_chat(state)
    open_conversation(state, 0)
    clear_current_chat(state)                       # chat one is gone
    assert len(state["conversations"]) == len(state["conversation_contexts"]) == 1
    state["messages"] = chat("three")
    open_conversation(state, 0)                     # chat two is now index 0
    assert state["book"] == other


def test_a_failed_first_question_removes_its_saved_context_too():
    state = state_with_chat("one", book=BOOK)
    start_new_chat(state)
    state["messages"] = [{"role": "user", "content": "will fail"}]
    state["book"] = {"title": "Second", "text": "t", "id": "b2"}
    save_current_chat(state)
    discard_last_question(state)
    assert len(state["conversations"]) == len(state["conversation_contexts"]) == 1
    state["messages"] = chat("x")
    open_conversation(state, 0)
    assert state["book"] == BOOK


def test_only_the_newest_chats_keep_their_book():
    state = {"messages": [], "conversations": []}
    count = MAX_CHATS_WITH_CONTEXT + 2
    for number in range(count):
        state["messages"] = chat(f"q{number}")
        state["book"] = {"title": f"B{number}", "text": "t", "id": str(number)}
        start_new_chat(state)
    kept = [bool(c) for c in state["conversation_contexts"]]
    assert kept == [False, False] + [True] * MAX_CHATS_WITH_CONTEXT
    open_conversation(state, 0)                     # old chat still opens
    assert "book" not in state and state["messages"][0]["content"] == "q0"


def test_missing_or_short_context_list_is_repaired():
    state = {"messages": chat("one"), "conversations": [chat("old")],
             "active_conversation": None}           # no contexts list at all
    save_current_chat(state)
    assert len(state["conversation_contexts"]) == 2
    assert open_conversation(state, 0)
    assert "book" not in state


# ---------------- the real app ----------------

def test_app_reopened_book_chat_is_still_answered_from_the_book():
    def go_there_and_back(app):
        [b for b in app.button if "New Chat" in b.label][0].click().run()
        assert "book" not in app.session_state
        app.chat_input[0].set_value("What is 2 + 2?").run()
        [b for b in app.button
         if b.label.startswith("💬 Who guards")][0].click().run()
        assert not app.exception
        assert app.session_state["book"]["title"] == "Dragon Book"
        app.chat_input[0].set_value("Tell me more").run()

    app, groq, check, stream = run(
        "Who guards the mountain?", gemini_pieces=["The dragon."],
        after=go_there_and_back)
    assert not app.exception
    # Gemini answered the first question and the follow-up in the reopened
    # chat (the sum in the middle chat has no book, so Groq answered it).
    assert stream.call_count == 2
    assert "Talking about" in "\n".join(i.value for i in app.info)
