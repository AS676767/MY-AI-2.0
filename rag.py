"""Searchable index of an uploaded or downloaded book (the no-Gemini fallback).

`book_analysis.py` cuts a book into pieces, saves them in a small in-memory
ChromaDB and finds the pieces that best match a question. The heavy packages
(chromadb and its small built-in embedder) are only loaded when first needed,
so the app starts fast and tests don't need them.

The embedder is ChromaDB's own ONNX copy of the `all-MiniLM-L6-v2` model. It
needs no PyTorch, so the site installs in a fraction of the size and time that
`sentence-transformers` took, and the first use downloads only a ~80 MB model.
"""
from collections import OrderedDict

_embedding_model = None
_embedder_override = None   # tests can plug in a small fake embedder
_book_indexes = OrderedDict()
MAX_BOOK_INDEXES = 3        # books kept in memory at once


def _embed(texts):
    """Turn a list of texts into searchable numbers."""
    if _embedder_override is not None:
        return _embedder_override(texts)
    global _embedding_model
    if _embedding_model is None:
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
        _embedding_model = ONNXMiniLM_L6_V2()
    return [[float(x) for x in vector] for vector in _embedding_model(list(texts))]


def get_book_index(book_id, chunks):
    """An in-memory searchable index of an uploaded book (cached per book).

    `chunks` is a list of {"text": ..., "label": "Page 12"} dictionaries.
    """
    if book_id in _book_indexes:
        _book_indexes.move_to_end(book_id)
        return _book_indexes[book_id]

    import chromadb
    client = chromadb.EphemeralClient()
    name = f"book_{book_id}"
    try:
        client.delete_collection(name)
    except Exception:
        pass
    collection = client.create_collection(name=name)
    texts = [chunk["text"] for chunk in chunks]
    for start in range(0, len(texts), 64):
        batch = texts[start:start + 64]
        collection.add(
            ids=[f"{book_id}-{i}" for i in range(start, start + len(batch))],
            documents=batch,
            embeddings=_embed(batch),
            metadatas=[{"label": c["label"], "position": start + i}
                       for i, c in enumerate(chunks[start:start + len(batch)])],
        )
    _book_indexes[book_id] = collection
    while len(_book_indexes) > MAX_BOOK_INDEXES:
        old_id, _ = _book_indexes.popitem(last=False)
        try:
            client.delete_collection(f"book_{old_id}")
        except Exception:
            pass
    return collection


def search_book(collection, question, number_of_results=6):
    """The passages of an indexed book that best match a question."""
    count = collection.count()
    if count == 0:
        return []
    results = collection.query(
        query_embeddings=_embed([question]),
        n_results=min(number_of_results, count),
    )
    found = []
    for document, metadata in zip(results["documents"][0],
                                  results["metadatas"][0]):
        found.append({"text": document, "label": metadata.get("label", ""),
                      "position": metadata.get("position", 0)})
    found.sort(key=lambda item: item["position"])   # keep book order
    return found
