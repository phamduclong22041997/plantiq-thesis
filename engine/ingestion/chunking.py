"""Chia nhỏ văn bản (recursive) theo cấu hình 512/64 token (xấp xỉ theo ký tự)."""
from __future__ import annotations

from config import settings


def chunk_text(text: str, size: int | None = None, overlap: int | None = None) -> list[str]:
    """Recursive splitting: ưu tiên tách theo đoạn/câu, giữ overlap.

    Xấp xỉ 1 token ~ 4 ký tự (tiếng Việt/Anh) để không phụ thuộc tokenizer nặng.
    """
    size = (size or settings.chunk_size) * 4
    overlap = (overlap or settings.chunk_overlap) * 4
    text = (text or "").strip()
    if not text:
        return []
    try:
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=size, chunk_overlap=overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        return splitter.split_text(text)
    except Exception:
        # Fallback: cửa sổ trượt theo ký tự
        chunks, start = [], 0
        while start < len(text):
            end = start + size
            chunks.append(text[start:end])
            start = end - overlap
        return chunks
