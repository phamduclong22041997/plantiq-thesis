"""Quản lý prompt tập trung — nạp prompt template từ file .txt trong thư mục này.

Dùng: from prompts import load_prompt; SYSTEM = load_prompt("rag_system")
Tách prompt ra file giúp chỉnh sửa/versioning dễ, không phải sửa code.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    """Nạp nội dung prompt từ prompts/<name>.txt."""
    return (_DIR / f"{name}.txt").read_text(encoding="utf-8").strip()
