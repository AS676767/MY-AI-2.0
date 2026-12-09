import io
import zipfile

import pytest

import book_reader
from book_reader import (
    BookError,
    book_from_text,
    chunk_book,
    load_book,
    sample_for_safety,
)

SENTENCE = "The old lighthouse keeper watched the storm roll over the harbour. "


def make_pdf(pages):
    """A tiny but valid PDF with one line of text per page."""
    objects = []
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))
    objects.append("<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>")
    for i, text in enumerate(pages):
        content_id = 4 + 2 * i
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {content_id} 0 R /Resources << /Font << /F1 "
            f"{3 + 2 * len(pages)} 0 R >> >> >>")
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF").encode()
    return out


def make_docx():
    from docx import Document
    document = Document()
    document.core_properties.title = "My Word Book"
    document.add_heading("Chapter One", level=1)
    for _ in range(8):
        document.add_paragraph(SENTENCE * 2)
    document.add_heading("Chapter Two", level=1)
    for _ in range(8):
        document.add_paragraph("The harbour was quiet at last. " * 3)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_epub(tmp_path):
    from ebooklib import epub
    book = epub.EpubBook()
    book.set_identifier("id1")
    book.set_title("My EPUB Book")
    book.set_language("en")
    chapters = []
    for number, title in enumerate(["The Storm", "The Calm"], start=1):
        chapter = epub.EpubHtml(title=title, file_name=f"c{number}.xhtml",
                                lang="en")
        chapter.content = (f"<html><body><h1>{title}</h1>"
                           f"<p>{SENTENCE * 5}</p></body></html>")
        book.add_item(chapter)
        chapters.append(chapter)
    book.toc = tuple(chapters)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav"] + chapters
    path = tmp_path / "book.epub"
    epub.write_epub(str(path), book)
    return path.read_bytes()


# ---------- reading files ----------

def test_pdf_pages_are_marked():
    data = make_pdf([SENTENCE * 3, "Second page. " * 20])
    book = load_book("My_Story.pdf", data)
    assert "[Page 1]" in book.text and "[Page 2]" in book.text
    assert "lighthouse keeper" in book.text
    assert book.kind == "pdf" and book.page_count == 2
    assert book.title == "My Story"          # from the file name


def test_docx_headings_become_chapters_and_title_is_used():
    book = load_book("x.docx", make_docx())
    assert "[Chapter: Chapter One]" in book.text
    assert "[Chapter: Chapter Two]" in book.text
    assert book.title == "My Word Book"


def test_docx_tables_are_read_in_order_and_merged_cells_not_repeated():
    from docx import Document
    document = Document()
    document.add_heading("Planets", level=1)
    document.add_paragraph("Before the table. " * 15)
    table = document.add_table(rows=2, cols=3)
    table.cell(0, 0).text = "Planet"
    table.cell(0, 1).text = "Moons"
    table.cell(0, 2).text = "Moons"
    table.cell(1, 0).text = "Mars"
    table.cell(1, 1).text = "two"
    table.cell(1, 2).text = "two"
    table.cell(0, 1).merge(table.cell(0, 2))
    document.add_paragraph("After the table. " * 15)
    buffer = io.BytesIO()
    document.save(buffer)
    book = load_book("t.docx", buffer.getvalue())
    assert "Planet | Moons" in book.text
    assert "Mars | two | two" in book.text or "Mars | two" in book.text
    assert "Planet | Moons | Moons" not in book.text
    assert (book.text.index("Before the table")
            < book.text.index("Mars")
            < book.text.index("After the table"))


def test_docx_with_only_a_table_is_still_readable():
    from docx import Document
    document = Document()
    table = document.add_table(rows=6, cols=2)
    for number, row in enumerate(table.rows):
        row.cells[0].text = f"Fact number {number}"
        row.cells[1].text = "A lighthouse keeper watched the harbour. " * 2
    buffer = io.BytesIO()
    document.save(buffer)
    book = load_book("t.docx", buffer.getvalue())
    assert "Fact number 3 | A lighthouse keeper" in book.text


def test_epub_chapters_are_marked(tmp_path):
    book = load_book("x.epub", make_epub(tmp_path))
    assert "[Chapter: The Storm]" in book.text
    assert "[Chapter: The Calm]" in book.text
    assert book.title == "My EPUB Book"
    assert book.text.index("The Storm") < book.text.index("The Calm")


def test_pasted_text_and_title():
    book = book_from_text(SENTENCE * 10, "My Poem")
    assert book.title == "My Poem" and book.kind == "text"
    assert book_from_text(SENTENCE * 10).title == "Pasted text"


def test_txt_upload():
    assert "lighthouse" in load_book("notes.txt", (SENTENCE * 10).encode()).text


# ---------- problems ----------

def test_unsupported_type_is_refused_politely():
    with pytest.raises(BookError) as error:
        load_book("virus.exe", b"MZ...")
    assert "PDF" in error.value.message


def test_too_big_file_is_refused(monkeypatch):
    monkeypatch.setattr(book_reader, "MAX_UPLOAD_BYTES", 1000)
    with pytest.raises(BookError):
        load_book("big.txt", b"x" * 2000)


def test_damaged_files_give_friendly_errors():
    for name in ("a.pdf", "a.epub", "a.docx"):
        with pytest.raises(BookError) as error:
            load_book(name, b"this is not a real file")
        assert "Traceback" not in error.value.message


def test_pdf_with_no_text_explains_scans():
    with pytest.raises(BookError) as error:
        load_book("scan.pdf", make_pdf([""]))
    assert "scan" in error.value.message


def test_too_little_text_is_refused():
    with pytest.raises(BookError):
        book_from_text("Hi")


def test_zip_bomb_is_refused(monkeypatch):
    monkeypatch.setattr(book_reader, "MAX_UNZIPPED_BYTES", 100)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.txt", "x" * 5000)
    with pytest.raises(BookError):
        load_book("bomb.docx", buffer.getvalue())


def test_very_long_text_is_cut_and_flagged(monkeypatch):
    monkeypatch.setattr(book_reader, "MAX_BOOK_CHARS", 5000)
    book = book_from_text(SENTENCE * 500)
    assert book.truncated and len(book.text) <= 5000


# ---------- safety samples and chunks ----------

def test_safety_sample_covers_start_middle_and_end():
    text = ("A" * 20000) + ("B" * 20000) + ("C" * 20000)
    book = book_from_text(text)
    sample = sample_for_safety(book)
    assert "A" in sample and "B" in sample and "C" in sample
    assert len(sample) < 25000


def test_safety_sample_includes_first_and_last_characters():
    text = "START" + ("x" * 100000) + "THE-END"
    sample = sample_for_safety(book_from_text(text))
    assert sample.startswith("START") and sample.endswith("THE-END")


def test_safety_sample_looks_at_eight_places_spread_across_the_book():
    # Give every part of the book its own letter so we can see where the
    # pieces came from: 8 pieces, none from the same place.
    letters = "ABCDEFGHIJKLMNOPQRST"
    text = "".join(letter * 10000 for letter in letters)
    pieces = sample_for_safety(book_from_text(text)).split("\n\n[...]\n\n")
    assert len(pieces) == book_reader.SAFETY_SAMPLES == 8
    assert all(len(p) == book_reader.SAFETY_SAMPLE_CHARS for p in pieces)
    first_letters = [p[0] for p in pieces]
    assert len(set(first_letters)) >= 7      # spread out, not bunched together
    assert first_letters == sorted(first_letters)


def test_short_book_is_checked_in_full():
    book = book_from_text(SENTENCE * 10)
    assert sample_for_safety(book) == book.text


def test_chunks_carry_the_nearest_marker():
    text = ("[Page 1]\n" + "alpha " * 600 + "\n\n[Page 2]\n" + "beta " * 600)
    chunks = chunk_book(text)
    assert chunks[0]["label"] == "Page 1"
    assert chunks[-1]["label"] == "Page 2"
    assert all(len(c["text"]) <= book_reader.CHUNK_CHARS for c in chunks)


def test_book_id_is_stable_and_differs_between_books():
    a = book_from_text(SENTENCE * 10, "A")
    assert a.book_id == book_from_text(SENTENCE * 10, "A").book_id
    assert a.book_id != book_from_text(SENTENCE * 11, "A").book_id


# ---------- plain-text files saved in different ways ----------

TEXT_FILE = "Café au lait, “quoted” — and a dash. " + SENTENCE * 5


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_text_files_are_read_whatever_they_were_saved_as(encoding):
    book = load_book("notes.txt", TEXT_FILE.encode(encoding))
    assert book.text.startswith("Café au lait, “quoted” — and a dash.")
    assert "\x00" not in book.text and "﻿" not in book.text
    assert "�" not in book.text


def test_a_download_cut_off_in_the_middle_of_a_letter_stays_utf8():
    data = ("é" * 300).encode("utf-8")[:-1]      # last letter is cut in half
    text = book_reader.decode_text(data)
    assert text.startswith("é" * 299)
    assert "Ã" not in text
