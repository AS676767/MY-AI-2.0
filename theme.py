"""Light and dark colour themes for MY AI.

Streamlit has its own light/dark setting (in its menu, or following the
computer's setting), and it only restyles the parts it knows about. The old
app painted a few things white by hand, so turning Streamlit's dark theme on
left half of the page white. Here the app takes over completely: every part
of the page gets its colour from one of the two palettes below, whatever
Streamlit's own theme is set to.

Look: calm and minimal, with no solid lines. Areas are told apart by soft
tints and gentle shadows instead of borders, and the page has a very faint
glow of colour at the top.
"""

LIGHT = {
    "bg": "#ffffff",              # page background
    "text": "#202938",            # normal text and headings
    "muted": "#556070",           # captions and small print
    "sidebar_bg": "#f4f6fa",
    "surface": "#ffffff",         # input box, buttons
    "bubble": "#f4f6fa",          # AI answer bubble
    "bubble_user": "#e8edff",     # student's message bubble
    "border": "#d5dae3",          # only used for the keyboard focus ring
    "glow": "#eceeff",            # faint colour at the top of the page
    "shadow": "rgba(32, 41, 56, 0.10)",
    "accent": "#4338ca",          # links, focus rings
    "code_bg": "#eef1f6",
    "switch_off": "#7e8799",      # dark-mode switch: track when off
    "switch_ring": "#566174",     # ... and its clear outline
    "switch_thumb": "#ffffff",    # ... round knob (off)
    "switch_thumb_on": "#ffffff", # ... round knob (on)
    "scheme": "light",
}

DARK = {
    "bg": "#0f1117",
    "text": "#e8eaf0",
    "muted": "#a9b2c3",
    "sidebar_bg": "#171a23",
    "surface": "#1d212c",
    "bubble": "#171b26",
    "bubble_user": "#232a45",
    "border": "#303648",
    "glow": "#191c33",
    "shadow": "rgba(0, 0, 0, 0.45)",
    "accent": "#9aa5ff",
    "code_bg": "#222736",
    "switch_off": "#7d879b",
    "switch_ring": "#c3cad8",
    "switch_thumb": "#ffffff",
    "switch_thumb_on": "#0f1117",
    "scheme": "dark",
}

PALETTES = {"light": LIGHT, "dark": DARK}


def system_prefers_dark():
    """True when Streamlit reports a dark browser/computer theme.

    Older Streamlit versions (or a first run before the browser has said
    anything) have no answer, so the default is light.
    """
    try:
        import streamlit as st
        return st.context.theme.type == "dark"
    except Exception:
        return False


def get_palette(mode):
    """Return the palette for "light" or "dark" (anything else is light)."""
    return PALETTES.get(mode, LIGHT)


def build_css(mode):
    """Return the <style> block that colours the whole app for this mode."""
    c = get_palette(mode)
    return f"""
<style>
    :root {{
        color-scheme: {c["scheme"]};
    }}

    /* Page: plain colour with a very faint glow at the top */
    .stApp {{
        background-color: {c["bg"]} !important;
        background-image: linear-gradient(180deg, {c["glow"]} 0%, {c["bg"]} 360px) !important;
        background-repeat: no-repeat !important;
        color: {c["text"]} !important;
    }}

    [data-testid="stAppViewContainer"],
    [data-testid="stMain"],
    [data-testid="stMainBlockContainer"],
    [data-testid="stHeader"] {{
        background-color: transparent !important;
        color: {c["text"]} !important;
    }}

    /* The strip behind the message box matches the page */
    [data-testid="stBottom"],
    [data-testid="stBottom"] > div,
    [data-testid="stBottomBlockContainer"] {{
        background-color: {c["bg"]} !important;
        color: {c["text"]} !important;
    }}

    /* Streamlit's own menu (with its second light/dark choice) is hidden, so
       the Settings switch is the only dark-mode control. */
    [data-testid="stMainMenu"],
    [data-testid="stAppDeployButton"] {{
        display: none !important;
    }}

    /* Sidebar: a soft tinted panel, no border line */
    [data-testid="stSidebar"],
    [data-testid="stSidebar"] > div,
    [data-testid="stSidebarContent"] {{
        background-color: {c["sidebar_bg"]} !important;
        border: none !important;
    }}

    [data-testid="stSidebar"] {{
        box-shadow: 0 0 28px {c["shadow"]};
    }}

    /* The thin drag line at the sidebar's edge */
    [data-testid="stSidebarResizeHandle"],
    [data-testid="stSidebarResizeHandle"] * {{
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
    }}

    /* Text everywhere (page and sidebar) */
    .stApp p, .stApp li, .stApp label, .stApp span,
    .stApp [data-testid="stMarkdownContainer"],
    .stApp [data-testid="stWidgetLabel"],
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] span {{
        color: {c["text"]} !important;
    }}

    .stApp h1, .stApp h2, .stApp h3,
    .stApp h4, .stApp h5, .stApp h6,
    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3 {{
        color: {c["text"]} !important;
    }}

    .stApp [data-testid="stCaptionContainer"],
    .stApp [data-testid="stCaptionContainer"] p,
    .stApp .stCaption {{
        color: {c["muted"]} !important;
    }}

    .stApp a {{
        color: {c["accent"]} !important;
    }}

    /* No solid lines anywhere: dividers and rules are invisible */
    .stApp hr,
    [data-testid="stDivider"] {{
        border: none !important;
        background: transparent !important;
        height: 0.5rem !important;
        margin: 0 !important;
    }}

    /* Welcome heading */
    .main-title {{
        font-size: 2.4rem;
        font-weight: 600;
        letter-spacing: -0.02em;
        text-align: center;
        margin: 3rem 0 0.5rem 0;
        color: {c["text"]};
    }}

    .subtitle {{
        text-align: center;
        font-size: 1.1rem;
        margin-bottom: 2rem;
        color: {c["muted"]};
    }}

    /* Chat bubbles: soft tint, no border */
    [data-testid="stChatMessage"] {{
        background-color: {c["bubble"]} !important;
        border: none !important;
        border-radius: 18px;
        padding: 14px 20px;
        box-shadow: 0 1px 10px {c["shadow"]};
    }}

    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]),
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {{
        background-color: {c["bubble_user"]} !important;
    }}

    /* Message box: floats on a soft shadow instead of an outline */
    [data-testid="stChatInput"],
    [data-testid="stChatInput"] > div {{
        background-color: {c["surface"]} !important;
        border: none !important;
        border-radius: 22px;
    }}

    [data-testid="stChatInput"] {{
        box-shadow: 0 4px 22px {c["shadow"]};
    }}

    [data-testid="stChatInput"]:focus-within {{
        box-shadow: 0 4px 22px {c["shadow"]}, 0 0 0 2px {c["accent"]};
    }}

    [data-testid="stChatInput"] textarea,
    .stChatInput textarea {{
        background-color: {c["surface"]} !important;
        color: {c["text"]} !important;
        -webkit-text-fill-color: {c["text"]} !important;
        border: none !important;
        border-radius: 22px;
    }}

    [data-testid="stChatInput"] textarea::placeholder {{
        color: {c["muted"]} !important;
        -webkit-text-fill-color: {c["muted"]} !important;
        opacity: 1;
    }}

    [data-testid="stChatInput"] button {{
        color: {c["accent"]} !important;
        background-color: transparent !important;
        box-shadow: none !important;
    }}

    /* Buttons: soft cards with a gentle shadow, no border */
    .stButton > button,
    [data-testid^="stBaseButton"],
    [data-testid="stPopoverButton"],
    [data-testid="stPopoverButton"][aria-expanded="true"] {{
        background-color: {c["surface"]} !important;
        color: {c["text"]} !important;
        border: none !important;
        border-radius: 12px;
        box-shadow: 0 1px 6px {c["shadow"]};
        transition: box-shadow 0.15s ease, color 0.15s ease;
    }}

    .stButton > button:hover,
    [data-testid^="stBaseButton"]:hover,
    [data-testid="stPopoverButton"]:hover {{
        color: {c["accent"]} !important;
        box-shadow: 0 3px 14px {c["shadow"]};
    }}

    .stButton > button p,
    [data-testid^="stBaseButton"] p,
    [data-testid="stPopoverButton"] p {{
        color: inherit !important;
    }}

    /* Keyboard focus stays visible (so the page is usable without a mouse) */
    .stApp button:focus-visible,
    .stApp input:focus-visible,
    .stApp textarea:focus-visible {{
        outline: 2px solid {c["accent"]} !important;
        outline-offset: 2px;
    }}

    /* The small round ＋ button (website and book menu) above the message box */
    .st-key-plus_menu {{
        position: sticky;
        bottom: 5.2rem;
        z-index: 50;
        width: fit-content;
    }}

    .st-key-plus_menu button {{
        width: 2.4rem;
        height: 2.4rem;
        min-height: 0;
        padding: 0;
        border-radius: 50%;
        font-size: 1.4rem;
        line-height: 1;
    }}

    /* Past conversations in the sidebar: quiet, left-aligned, no shadow
       until hovered; the chat being shown is tinted and bold */
    [class*="st-key-chat_item_"] button {{
        justify-content: flex-start;
        text-align: left;
        background-color: transparent !important;
        box-shadow: none;
        min-height: 2.2rem;
        padding: 0.25rem 0.6rem;
    }}

    [class*="st-key-chat_item_"] button:hover {{
        background-color: {c["surface"]} !important;
        box-shadow: 0 1px 6px {c["shadow"]};
    }}

    [class*="st-key-chat_item_"] button p {{
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        text-align: left;
    }}

    [class*="st-key-chat_item_active_"] button {{
        background-color: {c["bubble_user"]} !important;
        font-weight: 600;
    }}

    /* The Settings button at the bottom of the sidebar */
    .st-key-settings_menu {{
        margin-top: 1.5rem;
    }}

    /* Menus that open from the buttons (＋ and Settings) */
    [data-testid="stPopoverBody"] {{
        background-color: {c["surface"]} !important;
        border: none !important;
        border-radius: 16px;
        box-shadow: 0 8px 32px {c["shadow"]};
        color: {c["text"]} !important;
    }}

    [data-testid="stPopoverBody"] p,
    [data-testid="stPopoverBody"] label,
    [data-testid="stPopoverBody"] [data-baseweb="tab"] {{
        color: {c["text"]} !important;
    }}

    /* Tabs: no line under them */
    [data-testid="stPopoverBody"] [data-baseweb="tab-border"],
    [data-testid="stPopoverBody"] [data-baseweb="tab-highlight"] {{
        background-color: transparent !important;
    }}

    [data-testid="stPopoverBody"] input,
    [data-testid="stPopoverBody"] textarea,
    [data-testid="stPopoverBody"] [data-baseweb="input"],
    [data-testid="stPopoverBody"] [data-baseweb="textarea"],
    [data-testid="stFileUploaderDropzone"] {{
        background-color: {c["bubble"]} !important;
        color: {c["text"]} !important;
        border: none !important;
        border-radius: 12px;
    }}

    /* Switches (the dark-mode switch): a clear outline and a darker "off"
       track, so the switch is easy to see on the pale menu. The ring is a
       shadow, not a border line. Streamlit gives no stable class names for
       the track, so it is found as the first box inside the switch's label. */
    label:has(input[role="switch"]) > div:first-of-type {{
        background-color: {c["switch_off"]} !important;
        box-shadow: 0 0 0 2px {c["switch_ring"]} !important;
        border: none !important;
    }}

    label:has(input[role="switch"]) > div:first-of-type > div {{
        background-color: {c["switch_thumb"]} !important;
    }}

    label:has(input[role="switch"]:checked) > div:first-of-type {{
        background-color: {c["accent"]} !important;
        box-shadow: 0 0 0 2px {c["accent"]} !important;
    }}

    label:has(input[role="switch"]:checked) > div:first-of-type > div {{
        background-color: {c["switch_thumb_on"]} !important;
    }}

    label:has(input[role="switch"]:focus-visible) > div:first-of-type {{
        outline: 2px solid {c["accent"]} !important;
        outline-offset: 3px;
    }}

    /* Answers written in Markdown: tidy headings, tables and quotes
       (no solid lines: soft tints only) */
    [data-testid="stChatMessage"] h1,
    [data-testid="stChatMessage"] h2,
    [data-testid="stChatMessage"] h3,
    [data-testid="stChatMessage"] h4 {{
        font-size: 1.1rem !important;
        font-weight: 650 !important;
        line-height: 1.35 !important;
        margin: 0.9rem 0 0.35rem 0 !important;
        padding: 0 !important;
    }}

    [data-testid="stChatMessage"] table {{
        border-collapse: separate !important;
        border-spacing: 0 !important;
        border: none !important;
        border-radius: 12px;
        overflow: hidden;
        background-color: {c["surface"]} !important;
    }}

    [data-testid="stChatMessage"] th,
    [data-testid="stChatMessage"] td {{
        border: none !important;
        padding: 0.45rem 0.8rem !important;
        color: {c["text"]} !important;
    }}

    [data-testid="stChatMessage"] th {{
        background-color: {c["code_bg"]} !important;
        font-weight: 650 !important;
    }}

    [data-testid="stChatMessage"] tr:nth-child(even) td {{
        background-color: {c["bubble"]} !important;
    }}

    [data-testid="stChatMessage"] blockquote {{
        border: none !important;
        border-radius: 10px;
        background-color: {c["code_bg"]} !important;
        padding: 0.4rem 1rem !important;
        margin: 0.5rem 0 !important;
    }}

    /* Code and notices */
    .stApp code, .stApp pre {{
        background-color: {c["code_bg"]} !important;
        color: {c["text"]} !important;
    }}

    [data-testid="stAlert"] {{
        background-color: {c["surface"]} !important;
        border: none !important;
        border-radius: 14px;
        box-shadow: 0 1px 10px {c["shadow"]};
    }}
</style>
"""
