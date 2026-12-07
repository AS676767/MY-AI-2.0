"""Saving, listing and reopening past conversations (kept for this visit only).

A conversation is a list of messages. `conversations` holds the saved ones
(oldest first). `active_conversation` is the index of the saved conversation
the student is currently continuing, or None for a brand-new chat. Keeping
that index means reopening a past chat and then leaving it again updates it
instead of saving a duplicate copy.
"""

TITLE_LENGTH = 28

# Things that belong to one chat only (the page, book or picture being
# discussed) and must not leak into another chat.
CHAT_CONTEXT_KEYS = ("page_context", "book", "picture", "book_intro_pending")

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


def save_current_chat(state):
    """Keep the chat on screen in the saved list (never twice)."""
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
    return True


def clear_current_chat(state):
    """Empty the chat on screen. A reopened chat is emptied in the saved list
    too (it is the same chat); a new chat simply has nothing to save."""
    active = state.get("active_conversation")
    conversations = state.get("conversations") or []
    if active is not None and 0 <= active < len(conversations):
        # Remove that saved conversation; later indexes shift down by one.
        conversations.pop(active)
    state["messages"] = []
    state["active_conversation"] = None
    _clear_chat_context(state)
