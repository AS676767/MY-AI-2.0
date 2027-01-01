"""Saving, listing and reopening past conversations (kept for this visit only).

A conversation is a list of messages. `conversations` holds the saved ones
(oldest first). `active_conversation` is the index of the saved conversation
the student is currently continuing, or None for a brand-new chat. Keeping
that index means reopening a past chat and then leaving it again updates it
instead of saving a duplicate copy.
"""

import re

TITLE_LENGTH = 28

# Things that belong to one chat only (the page, book or picture being
# discussed) and must not leak into another chat.
CHAT_CONTEXT_KEYS = ("page_context", "book", "picture", "book_intro_pending")

# The part of that context a saved chat keeps, so reopening a chat about a book
# (or a page, or a picture) carries on with it. "book_intro_pending" is left
# out: it only means "say 'Found: ...' with the next answer".
SAVED_CONTEXT_KEYS = ("page_context", "book", "picture")

# The saved contexts live in a list next to `conversations` (same length, same
# order). A book can be a few megabytes, so only this many of the newest chats
# keep theirs; an older chat still reopens, just without its book.
CONTEXTS_KEY = "conversation_contexts"
MAX_CHATS_WITH_CONTEXT = 5

# The ＋ menu buttons ask a ready-made question. This is the short name to show
# for it in the sidebar (set along with "pending_prompt", used once).
PENDING_TITLE_KEY = "pending_title"


def short_label(emoji, text):
    """A sidebar name such as "🔗 example.com" for a ready-made question."""
    text = " ".join(str(text or "").split())
    return f"{emoji} {text}".strip() if text else ""


def conversation_title(conversation):
    """A short title: the first thing the student said.

    A question that MY AI wrote itself when a student pressed a button (such
    as "Please summarize this page ...: <link>") carries its own short
    "title" (for example "🔗 example.com"), so the sidebar doesn't fill up
    with chats that all have the same name.
    """
    for message in conversation:
        if message.get("role") == "user" and message.get("content"):
            text = " ".join(str(message.get("title") or "").split()) or " ".join(
                str(message["content"]).split())
            if len(text) > TITLE_LENGTH:
                return text[:TITLE_LENGTH].rstrip() + "…"
            return text
    return "Chat"


# Characters that Markdown (which Streamlit uses for button labels) would turn
# into italics, links, pictures, maths, colours or emoji.
_MARKDOWN_SPECIALS = re.compile(r"([\\`*_{}\[\]()<>#+\-.!|~$:&])")


def sidebar_label(title):
    """A chat title made safe to put on a sidebar button.

    Streamlit draws a button's text as Markdown, so a student's question such
    as "what is 2*3*4" showed as "234" (the stars made it italic),
    "What is $5 + $10?" turned into a formula, snake_case_name lost its
    underscores and "[click](https://...)" became a link. Every character that
    Markdown treats as special gets a backslash in front of it, so the title
    is shown exactly as it was typed. The saved title itself is not changed.
    """
    return _MARKDOWN_SPECIALS.sub(r"\\\1", str(title or ""))


def _saved_contexts(state):
    """The list of saved contexts, one per saved conversation (kept the same
    length as `conversations`, so an index means the same chat in both)."""
    conversations = state.get("conversations") or []
    contexts = state.get(CONTEXTS_KEY)
    if not isinstance(contexts, list):
        contexts = []
    del contexts[len(conversations):]
    contexts.extend({} for _ in range(len(conversations) - len(contexts)))
    state[CONTEXTS_KEY] = contexts
    return contexts


def _current_context(state):
    return {key: state[key] for key in SAVED_CONTEXT_KEYS
            if state.get(key)}


def _trim_saved_contexts(contexts):
    """Keep the contexts of the newest chats only (they can be large)."""
    kept = 0
    for index in reversed(range(len(contexts))):
        if not contexts[index]:
            continue
        kept += 1
        if kept > MAX_CHATS_WITH_CONTEXT:
            contexts[index] = {}


def save_current_chat(state):
    """Keep the chat on screen in the saved list (never twice), together with
    the book, page or picture it is about."""
    messages = state.get("messages") or []
    if not messages:
        return
    conversations = state.setdefault("conversations", [])
    active = state.get("active_conversation")
    if active is not None and 0 <= active < len(conversations):
        conversations[active] = list(messages)
    else:
        conversations.append(list(messages))
        state["active_conversation"] = len(conversations) - 1
    contexts = _saved_contexts(state)
    contexts[state["active_conversation"]] = _current_context(state)
    _trim_saved_contexts(contexts)


def discard_last_question(state):
    """Take back the student's last question after MY AI could not answer it
    (an error, or an empty reply), so the chat on screen and the saved list
    stay in step.

    Without this, a failed first question stayed in the sidebar as a "ghost"
    chat that the screen no longer showed (and "New Chat" kept it for good).
    Only a question is removed, never a finished answer. Returns True if
    something was removed."""
    messages = state.get("messages") or []
    if not messages or messages[-1].get("role") != "user":
        return False
    removed = messages.pop()
    if removed.get("image"):
        # The picture was shown with this question: show it again when the
        # student tries again.
        picture = state.get("picture")
        if isinstance(picture, dict):
            picture["shown"] = False
    conversations = state.get("conversations") or []
    active = state.get("active_conversation")
    if active is not None and 0 <= active < len(conversations):
        if messages:
            conversations[active] = list(messages)
        else:
            # Nothing is left on screen: the saved copy was only this question.
            _saved_contexts(state).pop(active)
            conversations.pop(active)
            state["active_conversation"] = None
    return True


def _clear_chat_context(state):
    for key in CHAT_CONTEXT_KEYS:
        state.pop(key, None)


def start_new_chat(state):
    """Save the current chat, then show an empty one."""
    save_current_chat(state)
    state["messages"] = []
    state["active_conversation"] = None
    _clear_chat_context(state)


def open_conversation(state, index):
    """Save the current chat, then reopen the saved conversation `index`."""
    conversations = state.get("conversations") or []
    if not 0 <= index < len(conversations):
        return False
    if state.get("active_conversation") == index:
        return True
    save_current_chat(state)
    # Saving may have added a conversation but never moves older ones.
    state["messages"] = list(conversations[index])
    state["active_conversation"] = index
    _clear_chat_context(state)
    # Carry on with the book, page or picture this chat was about.
    for key, value in _saved_contexts(state)[index].items():
        state[key] = value
    return True


def clear_current_chat(state):
    """Empty the chat on screen. A reopened chat is emptied in the saved list
    too (it is the same chat); a new chat simply has nothing to save."""
    active = state.get("active_conversation")
    conversations = state.get("conversations") or []
    if active is not None and 0 <= active < len(conversations):
        # Remove that saved conversation; later indexes shift down by one.
        _saved_contexts(state).pop(active)
        conversations.pop(active)
    state["messages"] = []
    state["active_conversation"] = None
    _clear_chat_context(state)
