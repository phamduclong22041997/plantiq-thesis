"""Unit test cho chunking & dedup (PyTest)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ingestion.chunking import chunk_text
from ingestion.dedup import content_hash, find_duplicates


def test_chunk_empty():
    assert chunk_text("") == []


def test_chunk_nonempty():
    text = "Câu một. " * 500
    chunks = chunk_text(text)
    assert len(chunks) >= 1
    assert all(isinstance(c, str) and c for c in chunks)


def test_dedup_exact():
    docs = [
        {"path": "a.txt", "text": "nội dung giống nhau"},
        {"path": "b.txt", "text": "nội dung giống nhau"},
        {"path": "c.txt", "text": "khác biệt hoàn toàn"},
    ]
    dups = find_duplicates(docs)
    assert any(d.kind == "exact" for d in dups)


def test_content_hash_stable():
    assert content_hash("abc") == content_hash("abc")
