"""Markdown formatting of answers.

Streamlit shows Markdown (headings, bold, lists, tables, code blocks), so the
model is asked to use it in a tidy, consistent way. MARKDOWN_RULES is added to
every prompt that answers questions (chat, books, uploaded pictures), so all
answers look the same and are easy to read.
"""

MARKDOWN_RULES = (
    "Formatting (write your answers in Markdown, so they are well organized "
    "and easy to read):\n"
    "- Short answers: a few plain sentences, with **bold** only for the one "
    "or two key words or terms. No headings.\n"
    "- Longer answers: use `###` headings for the parts (never `#` or `##`, "
    "which are too big), blank lines between paragraphs, and `-` bullet "
    "points or `1.` numbered lists for lists and steps. Keep each bullet "
    "short.\n"
    "- Use **bold** for important terms and vocabulary words the first time "
    "you explain them; use *italics* for titles of books and films.\n"
    "- Use a Markdown table only to compare several things side by side, and "
    "keep it small. Use `>` for a short quotation.\n"
    "- Put computer code and commands in a fenced code block with the "
    "language name. Do not put ordinary text or formulas in code blocks.\n"
    "- Never use HTML tags, and don't add a heading to every answer. Don't "
    "overdo the formatting: it should make the answer clearer, not busier."
)
