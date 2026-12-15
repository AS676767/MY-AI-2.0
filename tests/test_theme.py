"""Tests for the light/dark theme (GitHub issue #2: dark mode left half the page white)."""

import os
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from theme import DARK, LIGHT, build_css, get_palette, system_prefers_dark

APP_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")


def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
              for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_text_is_readable_in_both_modes():
    for palette in (LIGHT, DARK):
        for background in ("bg", "sidebar_bg", "surface", "bubble", "bubble_user"):
            assert contrast(palette["text"], palette[background]) >= 4.5
        for background in ("bg", "sidebar_bg", "surface", "bubble"):
            assert contrast(palette["muted"], palette[background]) >= 4.5
            assert contrast(palette["accent"], palette[background]) >= 4.5
        # The faint glow at the top of the page must not hurt readability.
        assert contrast(palette["text"], palette["glow"]) >= 4.5
        assert contrast(palette["muted"], palette["glow"]) >= 4.5


def test_dark_mode_switch_is_easy_to_see_in_both_modes():
    """The 'off' track used to be very pale on the light menu. Its fill and its
    outline must stand out (at least 3:1, the usual minimum for controls)."""
    for palette in (LIGHT, DARK):
        for background in ("surface", "sidebar_bg"):
            assert contrast(palette["switch_off"], palette[background]) >= 3
            assert contrast(palette["switch_ring"], palette[background]) >= 3
        # The knob must show up against the track, in both positions.
        assert contrast(palette["switch_thumb"], palette["switch_off"]) >= 3
        assert contrast(palette["switch_thumb_on"], palette["accent"]) >= 3
        assert contrast(palette["accent"], palette["surface"]) >= 3


def test_switch_css_is_outside_stapp_because_menus_open_in_a_separate_layer():
    for mode in ("light", "dark"):
        css = build_css(mode)
        c = get_palette(mode)
        assert 'input[role="switch"]' in css
        assert c["switch_off"] in css and c["switch_ring"] in css
        # Menus (popovers) are drawn outside .stApp, so the rule must not need it.
        assert ".stApp label:has(input[role=\"switch\"]" not in css
        assert "1px solid" not in css


def test_dark_and_light_are_really_different():
    assert luminance(DARK["bg"]) < 0.1
    assert luminance(LIGHT["bg"]) > 0.9
    assert get_palette("nonsense") is LIGHT


def test_every_part_of_the_page_gets_themed():
    css = build_css("dark")
    for part in ('.stApp', 'stSidebar', 'stChatMessage', 'stChatInput',
                 'stBottom', 'stHeader', 'stBaseButton', '.main-title',
                 '.subtitle', 'h1'):
        assert part in css
    assert DARK["bg"] in css and DARK["sidebar_bg"] in css
    assert "stPopoverButton" in css   # the ＋ and Settings buttons
    assert "color-scheme: dark" in css


def test_light_css_has_no_dark_colours():
    css = build_css("light")
    assert LIGHT["bg"] in css
    assert DARK["bg"] not in css and DARK["sidebar_bg"] not in css
    assert "color-scheme: light" in css


@contextmanager
def running_app():
    """The app with fake Groq/Tavily, kept in place for every rerun in a test."""
    with patch.dict(os.environ, {"GROQ_API_KEY": "test"}, clear=False), \
         patch("groq.Groq", return_value=MagicMock()), \
         patch("tavily.TavilyClient", return_value=MagicMock()):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        yield app


def css_in(app):
    return " ".join(m.value for m in app.markdown if "<style>" in m.value)


def test_app_starts_light_and_toggle_switches_to_dark_and_stays():
    with running_app() as app:
        assert not app.exception
        assert DARK["bg"] not in css_in(app)

        app.toggle(key="dark_mode").set_value(True).run()
        assert not app.exception
        assert DARK["bg"] in css_in(app)

        # Still dark after another action (the choice is remembered for the session).
        app.sidebar.button[1].click().run()  # "Clear Current Chat"
        assert DARK["bg"] in css_in(app)

        app.toggle(key="dark_mode").set_value(False).run()
        assert DARK["bg"] not in css_in(app)


def test_no_solid_lines_in_either_mode():
    """Issue #4: 'Remove any solid lines'. Areas use tints and shadows instead."""
    for mode in ("light", "dark"):
        css = build_css(mode)
        assert "1px solid" not in css
        assert "border-right" not in css
        assert "border-bottom" not in css
        assert "box-shadow" in css


def test_streamlits_own_menu_is_hidden_so_there_is_one_dark_mode():
    css = build_css("light")
    assert "stMainMenu" in css and "display: none" in css
    config = os.path.join(os.path.dirname(APP_PATH), ".streamlit", "config.toml")
    with open(config) as f:
        assert 'toolbarMode = "minimal"' in f.read()


def test_system_theme_helper_never_crashes():
    with patch("streamlit.context") as context:
        context.theme.type = "dark"
        assert system_prefers_dark() is True
        context.theme.type = "light"
        assert system_prefers_dark() is False
        context.theme.type = None
        assert system_prefers_dark() is False
    with patch("streamlit.context", new=object()):
        assert system_prefers_dark() is False


def test_settings_menu_holds_the_less_needed_buttons():
    with running_app() as app:
        assert not app.exception
        # Exactly one dark-mode switch, and only New Chat + Clear Chat as buttons.
        assert [t.key for t in app.toggle] == ["dark_mode"]
        labels = [b.label for b in app.sidebar.button]
        assert labels == ["＋  New Chat", "Clear Current Chat"]
        popovers = [p for p in app.sidebar.get("popover")]
        assert len(popovers) == 1
        assert "Settings" in popovers[0].proto.popover.label
        # The dark-mode switch and Clear button are inside it, not loose in the sidebar.
        inside = popovers[0]
        assert [t.key for t in inside.toggle] == ["dark_mode"]
        assert [b.label for b in inside.button] == ["Clear Current Chat"]
        assert not app.sidebar.get("divider")


def test_system_dark_theme_is_the_starting_point():
    with patch("theme.system_prefers_dark", return_value=True), \
         patch.dict(os.environ, {"GROQ_API_KEY": "test"}, clear=False), \
         patch("groq.Groq", return_value=MagicMock()), \
         patch("tavily.TavilyClient", return_value=MagicMock()):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        assert DARK["bg"] in css_in(app)
        assert app.toggle(key="dark_mode").value is True


def test_fresh_look_narrow_column_plain_answers_and_card_for_student():
    """The refreshed basic look: one narrow chat column, MY AI's answers as
    plain text (no box), the student's messages as soft rounded cards, a
    pill-shaped message box, and one clean font."""
    for mode in ("light", "dark"):
        css = build_css(mode)
        c = get_palette(mode)
        assert "max-width: 52rem" in css
        assert "stBottomBlockContainer" in css          # box lines up with the column
        assert "border-radius: 28px" in css             # pill message box
        assert "system-ui" in css                       # device font, nothing downloaded
        assert "@import" not in css and "http" not in css
        # The student's card uses the tint; answers have no background of their own.
        assert c["bubble_user"] in css
        assert "background-color: transparent !important;\n        border: none !important;\n        border-radius: 18px" in css


def test_look_keeps_good_contrast_for_links_and_cards():
    for palette in (LIGHT, DARK):
        assert contrast(palette["accent"], palette["bg"]) >= 4.5
        assert contrast(palette["accent"], palette["bubble_user"]) >= 4.5
        assert contrast(palette["muted"], palette["bubble_user"]) >= 4.5


def test_upload_box_small_print_and_file_chip_follow_the_theme():
    """Found by looking at the real page: the "25MB per file - PDF, EPUB ..."
    line in the upload box kept Streamlit's own dark grey (almost invisible in
    dark mode) and the chosen-file chip stayed bright white."""
    for palette, mode in ((LIGHT, "light"), (DARK, "dark")):
        css = build_css(mode)
        hint = css.split('[data-testid="stFileUploaderDropzoneInstructions"] small {')[1]
        assert palette["muted"] in hint.split("}")[0]
        chip = css.split('[data-testid="stFileChip"] {')[1].split("}")[0]
        assert palette["surface"] in chip
        name = css.split('[data-testid="stFileChipName"] {')[1].split("}")[0]
        assert palette["text"] in name
        # The colours used are readable on the boxes they sit on.
        assert contrast(palette["muted"], palette["bubble"]) >= 4.5
        assert contrast(palette["text"], palette["surface"]) >= 4.5
        assert contrast(palette["muted"], palette["surface"]) >= 4.5


def test_text_boxes_in_the_plus_menu_have_no_pale_frame_in_dark_mode():
    """Found by looking at the real page: the paste box and the text fields in
    the plus menu sat inside a near-white frame in dark mode. Streamlit draws
    that frame on its "RootElement" boxes, which the theme did not cover."""
    for palette, mode in ((LIGHT, "light"), (DARK, "dark")):
        css = build_css(mode)
        for frame in ("stTextInputRootElement", "stTextAreaRootElement"):
            selector = f'[data-testid="stPopoverBody"] [data-testid="{frame}"]'
            assert selector in css
            # The rule that holds this selector paints the theme's own box
            # colour and draws no border line.
            rule = css.split(selector)[1].split("{", 1)[1].split("}", 1)[0]
            assert palette["bubble"] in rule
            assert "border: none" in rule
