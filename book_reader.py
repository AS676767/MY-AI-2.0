"""Turn an uploaded book (PDF, EPUB, Word) or pasted text into plain text.

The text keeps simple markers so answers can point to where things are:
    [Page 12]            (PDF)
    [Chapter: Title]     (EPUB and Word headings)

Also: a student-safety check on a few samples taken from across the book.
No Streamlit code here, so it can be tested on its own.
"""

import hashlib
import io
import logging
import os
import re
import zipfile
from dataclasses import dataclass, field

from safety import check_text_age_appropriate, plain_label

logger = logging.getLogger(__name__)

# ---- Settings in one place (easy to change) ----
MAX_UPLOAD_BYTES = 25 * 1024 * 1024     # biggest file accepted
MAX_UNZIPPED_BYTES = 150 * 1024 * 1024  # guard against "zip bomb" files
MAX_BOOK_CHARS = 800_000                # about 200,000 tokens: fits Gemini's free-tier limits
MAX_PDF_PAGES = 1500
MIN_BOOK_CHARS = 200
CHUNK_CHARS = 3000                      # size of pieces for the Groq fallback
CHUNK_OVERLAP = 300
MAX_CHUNKS = 400
SAFETY_SAMPLES = 8                      # pieces taken from across the book
SAFETY_SAMPLE_CHARS = 2500              # 8 x 2,500 = 20,000 characters, still one model call

SUPPORTED_TYPES = ("pdf", "epub", "docx", "txt")
MARKER = re.compile(r"^\[(Page \d+|Chapter: [^\]\n]+|Section \d+)\]\s*$",
                    re.MULTILINE)


class BookError(Exception):
    """The book can't be used. `message` is safe to show to a student."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


@dataclass
class Book:
    title: str
    text: str
    kind: str              # "pdf", "epub", "docx", "text" or "about"
    truncated: bool = False
    # Filled in for books found on the internet (see book_finder.py).
    author: str = ""
    source_name: str = ""  # e.g. "Project Gutenberg"
    source_url: str = ""   # where the text (or description) came from
    basis: str = "full"    # "full" = the whole text; "about" = description and reviews only
    links: list = field(default_factory=list)   # [{"title": ..., "url": ...}] used for "about"

    def __post_init__(self):
        # The title and author come from a file's hidden fields or from a
        # catalogue: keep them plain text so they can't draw links.
        self.title = plain_label(self.title, 150) or "Untitled book"
        self.author = plain_label(self.author, 100)

    @property
    def book_id(self):
        return hashlib.sha1(
            f"{self.title}|{len(self.text)}|{self.text[:2000]}".encode()
        ).hexdigest()[:16]

    @property
    def page_count(self):
        return len(re.findall(r"^\[Page \d+\]", self.text, re.MULTILINE))

    def as_state(self):
        """A plain dict that is safe to keep in the Streamlit session."""
        return {"title": self.title, "text": self.text, "kind": self.kind,
                "truncated": self.truncated, "id": self.book_id,
                "author": self.author, "source_name": self.source_name,
                "source_url": self.source_url, "basis": self.basis,
                "links": list(self.links)}


# ---------- reading the different file types ----------

def _check_zip(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > MAX_UNZIPPED_BYTES:
                raise BookError("That file is too big to open safely.")
    except zipfile.BadZipFile:
        raise BookError("I couldn't open that file. It may be damaged.")


def extract_pdf(data):
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise BookError("That PDF is password protected, so I can't read it.")
        parts, total = [], 0
        for number, page in enumerate(reader.pages[:MAX_PDF_PAGES], start=1):
            try:
                text = (page.extract_text() or "").strip()
            except Exception:
                text = ""
            if text:
                parts.append(f"[Page {number}]\n{text}")
                total += len(text)
            if total > MAX_BOOK_CHARS * 1.2:
                break
        title = ""
        try:
            title = (reader.metadata.title or "").strip() if reader.metadata else ""
        except Exception:
            pass
    except BookError:
        raise
    except Exception as error:
        logger.info("PDF could not be read: %s", error)
        raise BookError("I couldn't read that PDF. It may be damaged.")
    return title, "\n\n".join(parts)


def extract_epub(data):
    _check_zip(data)
    import ebooklib
    from bs4 import BeautifulSoup
    from ebooklib import epub

    try:
        book = epub.read_epub(io.BytesIO(data), options={"ignore_ncx": True})
        items = []
        for entry in book.spine:
            item = book.get_item_with_id(entry[0] if isinstance(entry, tuple)
                                         else entry)
            if item is not None and item.get_type() == ebooklib.ITEM_DOCUMENT:
                items.append(item)
        if not items:
            items = list(book.get_items_of_type(ebooklib.ITEM_DOCUMENT))

        parts, total = [], 0
        for number, item in enumerate(items, start=1):
            soup = BeautifulSoup(item.get_content(), "html.parser")
            heading = soup.find(["h1", "h2", "h3"])
            heading_text = heading.get_text(" ", strip=True) if heading else ""
            text = soup.get_text("\n", strip=True)
            if len(text) < 50:      # cover pages, empty navigation files
                continue
            marker = (f"[Chapter: {heading_text[:120]}]" if heading_text
                      else f"[Section {number}]")
            parts.append(f"{marker}\n{text}")
            total += len(text)
            if total > MAX_BOOK_CHARS * 1.2:
                break
        titles = book.get_metadata("DC", "title")
        title = titles[0][0].strip() if titles else ""
    except BookError:
        raise
    except Exception as error:
        logger.info("EPUB could not be read: %s", error)
        raise BookError("I couldn't read that EPUB. It may be damaged.")
    return title, "\n\n".join(parts)


def _table_text(table):
    """A Word table as plain lines, one per row: "cell | cell | cell".

    A merged cell shows up several times in a row, so repeats are dropped.
    """
    lines = []
    for row in table.rows:
        cells = []
        for cell in row.cells:
            text = " ".join(cell.text.split())
            if text and (not cells or cells[-1] != text):
                cells.append(text)
        if cells:
            lines.append(" | ".join(cells))
    return "\n".join(lines)


def extract_docx(data):
    _check_zip(data)
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        document = Document(io.BytesIO(data))
        parts, total = [], 0
        # Paragraphs AND tables, in the order they appear in the file (tables
        # often hold the facts in worksheets and textbooks).
        for child in document.element.body.iterchildren():
            kind = child.tag.rsplit("}", 1)[-1]
            if kind == "p":
                paragraph = Paragraph(child, document)
                text = paragraph.text.strip()
                if not text:
                    continue
                style = ((paragraph.style.name or "")
                         if paragraph.style else "")
                if style.startswith(("Heading", "Title")):
                    parts.append(f"[Chapter: {text[:120]}]")
                else:
                    parts.append(text)
            elif kind == "tbl":
                text = _table_text(Table(child, document))
                if not text:
                    continue
                parts.append(text)
            else:
                continue
            total += len(text)
            if total > MAX_BOOK_CHARS * 1.2:
                break
        title = (document.core_properties.title or "").strip()
    except BookError:
        raise
    except Exception as error:
        logger.info("Word file could not be read: %s", error)
        raise BookError("I couldn't read that Word file. It may be damaged.")
    return title, "\n\n".join(parts)


def decode_text(data):
    """Plain-text bytes as a string, whatever the file was saved as.

    Notepad and Word save text files as UTF-16 or Windows-1252 ("ANSI") as
    often as UTF-8. Reading those as UTF-8 gave garbled letters (or a NUL
    after every character), which then went to the safety check and the model.
    """
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        # A download cut off in the middle of a letter is still UTF-8.
        if error.start >= len(data) - 3 and error.reason == "unexpected end of data":
            return data.decode("utf-8", errors="replace")
        return data.decode("cp1252", errors="replace")


def extract_txt(data):
    return "", decode_text(data)


EXTRACTORS = {"pdf": extract_pdf, "epub": extract_epub,
              "docx": extract_docx, "txt": extract_txt}


# ---------- building a Book ----------

def _finish(title, text, kind):
    text = re.sub(r"\n{3,}", "\n\n", (text or "").replace("\r", "")).strip()
    if len(text) < MIN_BOOK_CHARS:
        if kind == "pdf":
            raise BookError(
                "I couldn't find enough text in that PDF. If it is a scan "
                "or pictures of pages, I can't read it yet.")
        raise BookError("There isn't enough text there for me to analyze.")
    truncated = len(text) > MAX_BOOK_CHARS
    if truncated:
        text = text[:MAX_BOOK_CHARS].rsplit(" ", 1)[0].rstrip()
    return Book(title=title.strip()[:150] or "Untitled book", text=text,
                kind=kind, truncated=truncated)


def load_book(filename, data):
    """Read an uploaded file. Raises BookError with a friendly message."""
    extension = os.path.splitext(filename or "")[1].lower().lstrip(".")
    if extension not in SUPPORTED_TYPES:
        raise BookError("I can read PDF, EPUB and Word (.docx) files, "
                        "or you can paste the text.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise BookError("That file is too big. The limit is "
                        f"{MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    title, text = EXTRACTORS[extension](data)
    if not title:
        title = os.path.splitext(os.path.basename(filename))[0].replace("_", " ")
    return _finish(title, text, "text" if extension == "txt" else extension)


def book_from_text(text, title=""):
    """A book from pasted text."""
    return _finish(title or "Pasted text", text, "text")


# ---------- the student-safety check ----------

def sample_for_safety(book):
    """Pieces spread evenly across the whole book, from the very first
    characters to the very last, so a sensitive chapter in the middle is far
    less likely to be missed. A short book is checked in full."""
    text = book.text
    if len(text) <= SAFETY_SAMPLES * SAFETY_SAMPLE_CHARS:
        return text
    last_start = len(text) - SAFETY_SAMPLE_CHARS
    pieces = []
    for i in range(SAFETY_SAMPLES):
        start = last_start * i // (SAFETY_SAMPLES - 1)
        pieces.append(text[start:start + SAFETY_SAMPLE_CHARS])
    return "\n\n[...]\n\n".join(pieces)


def check_book_age_appropriate(client, book):
    """OK, UNSUITABLE or UNCHECKED (see safety.py). Never raises."""
    return check_text_age_appropriate(
        client, sample_for_safety(book), what="book",
        title=book.title)


# ---------- pieces for the Groq fallback ----------

def chunk_book(text):
    """Cut the book into overlapping pieces, each labelled with the nearest
    page or chapter marker, e.g. {"text": "...", "label": "Page 12"}."""
    markers = [(m.start(), m.group(1)) for m in MARKER.finditer(text)]

    def label_at(position):
        label = ""
        for start, name in markers:
            if start > position:
                break
            label = name
        return label

    chunks, start = [], 0
    step = CHUNK_CHARS - CHUNK_OVERLAP
    while start < len(text) and len(chunks) < MAX_CHUNKS:
        piece = text[start:start + CHUNK_CHARS].strip()
        if len(piece) > 100:
            chunks.append({"text": piece, "label": label_at(start)})
        start += step
    return chunks
