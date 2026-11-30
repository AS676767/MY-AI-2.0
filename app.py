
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
from web_reader import (
    extract_urls,
    open_page_for_students,
    stream_with_page_notes,
)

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
        st.session_state.pop("page_context", None)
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
        st.session_state.pop("page_context", None)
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

# ---------------- ANALYZE A WEBSITE BOX ----------------

with st.expander("🔗 Analyze a website"):
    st.caption(
        "Paste a link and MY AI will read the page and summarize it. "
        "It first checks that the page is suitable for students. "
        "You can also just paste a link in the chat."
    )
    website_url = st.text_input(
        "Website address", key="analyze_url",
        placeholder="https://example.com/article",
        label_visibility="collapsed",
    )
    if st.button("Analyze this page"):
        found = extract_urls(website_url)
        if found:
            st.session_state.pending_prompt = (
                f"Please summarize this page and explain the main ideas: "
                f"{found[0]}"
            )
            st.rerun()
        else:
            st.warning("Please paste a full web address starting with "
                       "http:// or https://")

# Display previous messages

for message in st.session_state.messages:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# ---------------- USER INPUT ----------------

prompt = st.chat_input("Message My Generative AI...")
if not prompt:
    # A request made with the "Analyze a website" box above.
    prompt = st.session_state.pop("pending_prompt", None)

if prompt:

    st.session_state.messages.append(
        {"role": "user", "content": prompt}
    )

    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):

        try:
            links = extract_urls(prompt)
            page_notes = None   # set when the student shared a new link

            if links:
                # A link was shared: read the page and check it is suitable
                # for students BEFORE anything is answered or summarized.
                with st.spinner("Reading the page and checking it is suitable "
                                "for students..."):
                    outcome = open_page_for_students(client, links[0])
                if outcome.status != "ok":
                    st.markdown(outcome.message)
                    st.session_state.messages.append(
                        {"role": "assistant", "content": outcome.message}
                    )
                    st.stop()
                st.session_state.page_context = outcome.page.as_context()
                page_notes = outcome.page
                retrieved_matches = []   # the page itself is the source
            else:
                with st.spinner("Searching approved sources..."):
                    # Never raises: a Tavily error or empty result just means
                    # no approved sources, so the model uses general knowledge.
                    retrieved_matches = search_approved_websites(tavily, prompt)

            system_message = build_system_message(
                retrieved_matches, page=st.session_state.get("page_context")
            )

            # Only the most recent part of the chat is sent to the model.
            api_messages = [system_message] + trim_history(
                st.session_state.messages
            )

            # The answer appears as it is being written.
            pieces = stream_answer(client, api_messages)
            if page_notes is not None:
                pieces = stream_with_page_notes(pieces, page_notes)
            answer = st.write_stream(pieces)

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
