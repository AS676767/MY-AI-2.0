"""rag.py now only holds the book index used by the no-Gemini fallback."""
import ast
import pathlib

import rag


def test_rag_keeps_only_the_book_index_functions():
    names = {n.name for n in ast.parse(pathlib.Path(rag.__file__).read_text()).body
             if isinstance(n, ast.FunctionDef)}
    assert {"get_book_index", "search_book"} <= names
    # The old, unused website knowledge base (with its own domain-only
    # approved-URL check) is gone, so only one approval check exists.
    for gone in ("is_approved_url", "fetch_website_text", "search_approved_websites",
                 "add_website_to_database", "search_knowledge", "bulk_import_approved_sources"):
        assert gone not in names


def test_importing_rag_does_not_load_heavy_packages_or_make_files():
    source = pathlib.Path(rag.__file__).read_text()
    assert "PersistentClient" not in source and "rag_database" not in source
    assert "import requests" not in source and "import trafilatura" not in source


def test_book_search_returns_passages_in_book_order(monkeypatch):
    def fake_embedder(texts):
        return [[float("dragon" in t), float("sea" in t), 1.0] for t in texts]
    monkeypatch.setattr(rag, "_embedder_override", fake_embedder)
    rag._book_indexes.clear()
    chunks = [{"text": "the sea was calm", "label": "Page 1"},
              {"text": "a dragon slept", "label": "Page 2"},
              {"text": "the dragon woke", "label": "Page 3"}]
    index = rag.get_book_index("t1", chunks)
    assert rag.get_book_index("t1", chunks) is index          # cached
    found = rag.search_book(index, "dragon", 2)
    assert [f["label"] for f in found] == ["Page 2", "Page 3"]
