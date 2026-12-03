"""Every package the site needs must be pinned to one exact version."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIN = re.compile(r"^[A-Za-z0-9_.\-]+==\d+(\.\d+)*([.\-+]?[A-Za-z0-9]+)*$")


def _lines(name):
    out = []
    for line in (ROOT / name).read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def test_every_requirement_is_pinned():
    for name in ("requirements.txt", "requirements-dev.txt"):
        lines = _lines(name)
        assert lines, name
        for line in lines:
            assert PIN.match(line), f"{name}: '{line}' is not pinned with =="


def test_the_libraries_the_app_imports_are_listed():
    listed = {re.split(r"==", l)[0].lower().replace("_", "-") for l in _lines("requirements.txt")}
    for needed in ("streamlit", "groq", "tavily-python", "google-genai", "trafilatura",
                   "pypdf", "ebooklib", "python-docx", "pillow", "chromadb"):
        assert needed in listed, needed
