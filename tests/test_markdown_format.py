import book_analysis
import chat_logic
import theme
import vision_analysis
from markdown_format import MARKDOWN_RULES


def test_every_answering_prompt_asks_for_markdown():
    chat = chat_logic.build_system_message([])["content"]
    assert MARKDOWN_RULES in chat
    assert MARKDOWN_RULES in book_analysis.BOOK_INSTRUCTIONS
    assert MARKDOWN_RULES in book_analysis.ABOUT_INSTRUCTIONS
    assert MARKDOWN_RULES in vision_analysis.VISION_INSTRUCTIONS


def test_rules_cover_the_main_markdown_pieces():
    for word in ("Markdown", "###", "bullet", "bold", "table", "code block"):
        assert word in MARKDOWN_RULES
    assert "Never use HTML" in MARKDOWN_RULES


def test_answer_styling_has_no_solid_lines_in_both_modes():
    for mode in ("light", "dark"):
        css = theme.build_css(mode)
        assert 'stChatMessage"] table' in css
        assert 'stChatMessage"] blockquote' in css
        assert "border: none !important" in css
