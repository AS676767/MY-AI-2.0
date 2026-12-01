"""Light and dark colour themes for MY AI.

Streamlit has its own light/dark setting (in its menu, or following the
computer's setting), and it only restyles the parts it knows about. The old
app painted a few things white by hand, so turning Streamlit's dark theme on
left half of the page white. Here the app takes over completely: every part
of the page gets its colour from one of the two palettes below, whatever
Streamlit's own theme is set to.
"""

LIGHT = {
    "bg": "#ffffff",              # page background
    "text": "#202938",            # normal text and headings
    "muted": "#556070",           # captions and small print
    "sidebar_bg": "#f4f6fa",
    "surface": "#ffffff",         # input box, buttons
    "bubble": "#f4f6fa",          # AI answer bubble
    "bubble_user": "#e8edff",     # student's message bubble
    "border": "#d5dae3",
    "accent": "#4338ca",          # links, focus rings
    "code_bg": "#eef1f6",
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
    "accent": "#9aa5ff",
    "code_bg": "#222736",
    "scheme": "dark",
}

PALETTES = {"light": LIGHT, "dark": DARK}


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

    /* Page, top bar and the strip behind the message box */
    .stApp,
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"],
    [data-testid="stMainBlockContainer"],
    [data-testid="stHeader"],
    [data-testid="stBottom"],
    [data-testid="stBottom"] > div,
    [data-testid="stBottomBlockContainer"] {{
        background-color: {c["bg"]} !important;
        color: {c["text"]} !important;
    }}

    /* Sidebar */
    [data-testid="stSidebar"],
    [data-testid="stSidebar"] > div,
    [data-testid="stSidebarContent"] {{
        background-color: {c["sidebar_bg"]} !important;
        border-right: 1px solid {c["border"]};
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

    .stApp hr {{
        border-color: {c["border"]} !important;
    }}

    /* Welcome heading */
    .main-title {{
        font-size: 2.2rem;
        font-weight: 600;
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

    /* Chat bubbles */
    [data-testid="stChatMessage"] {{
        background-color: {c["bubble"]} !important;
        border: 1px solid {c["border"]};
        border-radius: 14px;
        padding: 12px 18px;
    }}

    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]),
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {{
        background-color: {c["bubble_user"]} !important;
    }}

    /* Message box */
    [data-testid="stChatInput"],
    [data-testid="stChatInput"] > div {{
        background-color: {c["surface"]} !important;
        border-color: {c["border"]} !important;
        border-radius: 14px;
    }}

    [data-testid="stChatInput"] textarea,
    .stChatInput textarea {{
        background-color: {c["surface"]} !important;
        color: {c["text"]} !important;
        -webkit-text-fill-color: {c["text"]} !important;
        border-radius: 14px;
    }}

    [data-testid="stChatInput"] textarea::placeholder {{
        color: {c["muted"]} !important;
        -webkit-text-fill-color: {c["muted"]} !important;
        opacity: 1;
    }}

    [data-testid="stChatInput"] button {{
        color: {c["accent"]} !important;
        background-color: transparent !important;
    }}

    /* Buttons */
    .stButton > button,
    [data-testid^="stBaseButton"] {{
        background-color: {c["surface"]} !important;
        color: {c["text"]} !important;
        border: 1px solid {c["border"]} !important;
    }}

    .stButton > button:hover,
    [data-testid^="stBaseButton"]:hover {{
        border-color: {c["accent"]} !important;
        color: {c["accent"]} !important;
    }}

    .stButton > button p,
    [data-testid^="stBaseButton"] p {{
        color: inherit !important;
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

    [data-testid="stPopoverBody"] {{
        background-color: {c["surface"]} !important;
        border: 1px solid {c["border"]} !important;
        color: {c["text"]} !important;
    }}

    [data-testid="stPopoverBody"] p,
    [data-testid="stPopoverBody"] label,
    [data-testid="stPopoverBody"] [data-baseweb="tab"] {{
        color: {c["text"]} !important;
    }}

    [data-testid="stPopoverBody"] input,
    [data-testid="stPopoverBody"] textarea,
    [data-testid="stFileUploaderDropzone"] {{
        background-color: {c["bg"]} !important;
        color: {c["text"]} !important;
        border-color: {c["border"]} !important;
    }}

    /* Code and notices */
    .stApp code, .stApp pre {{
        background-color: {c["code_bg"]} !important;
        color: {c["text"]} !important;
    }}

    [data-testid="stAlert"] {{
        background-color: {c["surface"]} !important;
        border: 1px solid {c["border"]};
    }}
</style>
"""
