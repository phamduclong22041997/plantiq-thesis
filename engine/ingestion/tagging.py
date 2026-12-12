"""Tự sinh tag & tóm tắt cho tài liệu bằng LLM (zero-shot, tiếng Việt)."""
from __future__ import annotations

import json

from prompts import load_prompt

TAG_PROMPT = load_prompt("tagging")


def auto_tag(content: str, llm=None) -> dict:
    """Trả về {title, tags, summary}. `llm` là callable(prompt)->str (xem serving/llm.py)."""
    snippet = content[:3000]
    prompt = TAG_PROMPT.format(content=snippet)
    if llm is None:
        from serving.llm import generate as llm
    raw = llm(prompt)
    try:
        start, end = raw.find("{"), raw.rfind("}")
        data = json.loads(raw[start:end + 1])
    except Exception:
        data = {"title": "", "tags": [], "summary": ""}
    data.setdefault("title", "")
    data.setdefault("tags", [])
    data.setdefault("summary", "")
    return data
