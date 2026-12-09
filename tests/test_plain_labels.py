"""Book titles, authors and picture names are shown as plain text.

They come from a file's hidden fields, a catalogue or a file name. Streamlit
draws Markdown, so without this a title such as "[Free prizes](https://...)"
would show as a clickable link in the banner, the sidebar or the book intro."""

import io
from unittest.mock import patch

import pytest
from PIL import Image

import book_finder
from book_finder import Lookup, book_found_intro
from book_reader import Book, book_from_text, load_book
from chat_history import short_label
from safety import plain_label
from vision_analysis import prepare_picture
from web_reader import page_label

EVIL = "[Free prizes](https://evil.example/win)"
TEXT = "The ship sailed on through the long grey storm. " * 20


def test_plain_label_removes_what_makes_links_and_formatting():
    assert plain_label(EVIL) == "Free prizes (evil.example/win)"
    assert plain_label("![pic](http://x.y/a.png)") == "! pic (x.y/a.png)"
    assert plain_label("Visit https://evil.example now") == "Visit evil.example now"
    assert plain_label("www.evil.example is *great* and `bad` $5") == \
        "evil.example is great and bad 5"
    assert plain_label("mail me@evil.example") == "mail me evil.example"
    assert plain_label("<b>bold</b>") == "b bold /b"
    assert plain_label("two\nlines\there\x00") == "two lines here"


def test_plain_label_keeps_ordinary_titles_and_limits_length():
    for title in ["Frankenstein", "Report (final)", "C# Programming",
                  "Harry Potter and the Philosopher's Stone", "Kōrero – Ünïcode"]:
        assert plain_label(title) == title
    assert len(plain_label("x" * 500, 40)) == 40
    assert plain_label(None) == ""
    assert plain_label(12345) == "12345"


@pytest.mark.parametrize("title", [EVIL, "[a](b)", "<script>x</script>"])
def test_a_pasted_book_title_is_plain(title):
    book = book_from_text(TEXT, title)
    assert "[" not in book.title and "]" not in book.title
    assert "<" not in book.title and "://" not in book.title
    state = book.as_state()
    assert state["title"] == book.title


def test_an_empty_title_after_cleaning_gets_a_default():
    assert book_from_text(TEXT, "[]()").title == "()"
    assert book_from_text(TEXT, "***").title == "Untitled book"


def test_the_hidden_title_inside_a_word_file_is_plain(tmp_path):
    import docx
    document = docx.Document()
    document.core_properties.title = EVIL
    document.add_paragraph(TEXT)
    path = tmp_path / "book.docx"
    document.save(path)
    book = load_book("book.docx", path.read_bytes())
    assert book.title == "Free prizes (evil.example/win)"


def test_the_author_of_a_book_is_plain():
    book = Book(title="Tale", text=TEXT, kind="text", author="[Click](http://evil.example)")
    assert "[" not in book.author and "://" not in book.author
    assert "[" not in book_found_intro(book.as_state()).replace("**Found:**", "")


def test_a_found_book_keeps_a_plain_title_and_author():
    lookup = Lookup("public_domain", title=EVIL, author="*Eve* <b>Writer</b>",
                    source_name="Project Gutenberg",
                    source_url="https://www.gutenberg.org/ebooks/1",
                    downloads=[("txt", "https://www.gutenberg.org/b.txt")])
    with patch.object(book_finder, "_fetch", return_value=(TEXT.encode(), False)):
        book = book_finder.download_book(lookup)
    assert book.title == "Free prizes (evil.example/win)"
    assert book.author == "Eve b Writer /b"
    intro = book_found_intro(book.as_state())
    assert "](https://evil" not in intro and "<b>" not in intro
    assert "*Eve*" not in intro


def test_a_book_found_from_its_description_has_a_plain_title():
    lookup = Lookup("copyrighted", title=EVIL, author="[x](http://evil.example)",
                    work_key="/works/OL2W")
    description = "A gifted girl discovers a love of reading at the library. " * 6
    with patch.object(book_finder, "_get_json", return_value={"description": description}):
        book = book_finder.build_about_book(lookup, None)
    assert "[" not in book.title and "[" not in book.author
    assert "://" not in book.title and "://" not in book.author


def png_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), "blue").save(buffer, format="PNG")
    return buffer.getvalue()


def test_a_picture_file_name_is_plain():
    picture = prepare_picture("[Free prizes](https://evil.example).png", png_bytes())
    assert "[" not in picture.name and "://" not in picture.name
    assert picture.as_state()["name"] == picture.name
    assert short_label("🖼️", picture.name).startswith("🖼️ Free prizes")


def test_page_label_also_drops_web_addresses():
    label = page_label({"title": "Win now at www.evil.example or https://evil.example/x"})
    assert "evil.example" in label            # words stay,
    assert "www." not in label and "://" not in label   # but nothing clickable


# ---------- markdown_link: web titles and addresses in links ----------

def test_markdown_link_keeps_a_normal_title():
    from safety import markdown_link
    assert markdown_link("Photosynthesis - Wikipedia", "https://en.wikipedia.org/wiki/P") == (
        "[Photosynthesis - Wikipedia](https://en.wikipedia.org/wiki/P)")


def test_markdown_link_makes_title_plain():
    from safety import markdown_link
    out = markdown_link("Cost: $5 and $10 ![x](http://a.example)", "https://example.com/")
    assert out.startswith("[Cost: 5 and 10 ! x (a.example)](")
    assert out.count("](") == 1


def test_markdown_link_escapes_address():
    from safety import markdown_link
    out = markdown_link("T", 'https://e.com/a b"c"(d)<e>\\f\n')
    assert out == "[T](https://e.com/a%20b%22c%22%28d%29%3Ce%3E%5Cf)"


def test_markdown_link_falls_back_to_site_name():
    from safety import markdown_link
    assert markdown_link("", "https://www.example.com/x") == "[example.com](https://www.example.com/x)"
    assert markdown_link(None, "") == "[link]()"
