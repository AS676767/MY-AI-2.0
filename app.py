
import streamlit as st
import os
from groq import Groq
from tavily import TavilyClient
from chat_logic import (
    build_system_message,
    search_approved_websites,
    stream_answer,
    trim_history,
)
from theme import build_css

# ---------------- PAGE SETTINGS ----------------

st.set_page_config(
    page_title="My Generative AI",
    page_icon="✨",
    layout="wide"
)

# ---------------- CUSTOM DESIGN ----------------


# The light/dark choice lives in st.session_state["dark_mode"] (set by the
# toggle in the sidebar) and is remembered for the whole session. On the very
# first run the toggle doesn't exist yet, so the default is light.
dark_mode = bool(st.session_state.get("dark_mode", False))
st.markdown(build_css("dark" if dark_mode else "light"), unsafe_allow_html=True)

# ---------------- API CONNECTIONS ----------------


def get_secret(name):
    """Read a key from Streamlit secrets, falling back to environment variables."""
    value = os.environ.get(name)
    try:
        value = st.secrets.get(name, value)
    except Exception:
        pass
    return value


api_key = get_secret("GROQ_API_KEY")

if not api_key:
    st.error("Please configure your Groq API key.")
    st.stop()

client = Groq(api_key=api_key)

# Tavily is optional: without it, MY AI answers simple questions
# from general knowledge instead of stopping.
tavily_api_key = get_secret("TAVILY_API_KEY")
tavily = TavilyClient(api_key=tavily_api_key) if tavily_api_key else None

# ---------------- CHAT HISTORY ----------------

if "messages" not in st.session_state:
    st.session_state.messages = []

if "conversations" not in st.session_state:
    st.session_state.conversations = []

# ---------------- SIDEBAR ----------------

with st.sidebar:
    st.markdown("## ✨ My Generative AI")
    st.caption("Your personal AI assistant")

    st.divider()

    if st.button("＋  New Chat", use_container_width=True):
        if st.session_state.messages:
            st.session_state.conversations.append(
                st.session_state.messages.copy()
            )
        st.session_state.messages = []
        st.rerun()

    st.markdown("### Recent conversations")

    for i, conversation in enumerate(
        reversed(st.session_state.conversations)
    ):
        if conversation:
            title = conversation[0]["content"][:25]

            st.caption(f"💬 {title}")

    st.divider()

    if st.button("Clear Current Chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.toggle("🌙 Dark mode", key="dark_mode")

  
    if tavily is None:
        st.caption("Approved-source search is off (no Tavily key).")

    st.caption("Powered by Groq AI")

# ---------------- MAIN SCREEN ----------------

if not st.session_state.messages:

    st.markdown(
        '<div class="main-title">What can I help you with?</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Ask questions, explore ideas, '
        'or get help with anything.</div>',
        unsafe_allow_html=True
    )

# Display previous messages

for message in st.session_state.messages:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# ---------------- USER INPUT ----------------

prompt = st.chat_input("Message My Generative AI...")

if prompt:

    st.session_state.messages.append(
        {"role": "user", "content": prompt}
    )

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):

        try:
            with st.spinner("Searching approved sources..."):
                # Never raises: a Tavily error or empty result just means
                # no approved sources, so the model uses general knowledge.
                retrieved_matches = search_approved_websites(tavily, prompt)
            system_message = build_system_message(retrieved_matches)

            # Only the most recent part of the chat is sent to the model.
            api_messages = [system_message] + trim_history(
                st.session_state.messages
            )

            # The answer appears as it is being written.
            answer = st.write_stream(stream_answer(client, api_messages))

            if not str(answer).strip():
                st.warning(
                    "I couldn't put an answer together that time. "
                    "Please try asking again."
                )
                st.session_state.messages.pop()
            else:
                st.session_state.messages.append(
                    {"role": "assistant", "content": answer}
                )

        except Exception as e:
            st.error(f"Something went wrong: {e}")
            st.session_state.messages.pop()
