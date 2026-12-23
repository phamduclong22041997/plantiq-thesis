"""Giao tiếp LLM — hỗ trợ 2 backend:
  - "ollama": chạy on-premise CPU (Qwen2.5) — dùng cho luận văn.
  - "openai": gọi API cloud (GPT-4o-mini…) — dùng cho bản công ty.
Chuyển bằng biến môi trường LLM_BACKEND=ollama|openai (mặc định ollama).
"""
from __future__ import annotations

import json
from typing import Iterator

from config import settings


# ─────────────────────────── OLLAMA (on-premise) ───────────────────────────
def _ollama_options() -> dict:
    return {
        "num_thread": settings.llm_num_thread,
        "num_predict": settings.llm_max_tokens,
        "temperature": settings.llm_temperature,
        "repeat_penalty": settings.llm_repeat_penalty,
        "repeat_last_n": settings.llm_repeat_last_n,
    }


def _ollama_generate(prompt: str, model: str | None) -> str:
    import ollama
    client = ollama.Client(host=settings.ollama_host)
    resp = client.generate(model=model or settings.llm_model, prompt=prompt, options=_ollama_options())
    return resp.get("response", "").strip()


def _ollama_stream(prompt: str, model: str | None) -> Iterator[str]:
    import ollama
    client = ollama.Client(host=settings.ollama_host)
    for part in client.generate(
        model=model or settings.llm_model, prompt=prompt, options=_ollama_options(), stream=True,
    ):
        yield part.get("response", "")


# ─────────────────────────── OPENAI (cloud) ───────────────────────────
def _openai_payload(prompt: str, model: str | None, stream: bool) -> tuple[str, dict, dict]:
    if not settings.openai_api_key:
        raise RuntimeError("Thiếu OPENAI_API_KEY. Đặt biến môi trường trước khi dùng backend openai.")
    url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": model or settings.openai_model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": settings.llm_temperature,
        "max_tokens": settings.llm_max_tokens,
        "stream": stream,
    }
    return url, headers, body


def _openai_generate(prompt: str, model: str | None) -> str:
    import time
    import requests
    url, headers, body = _openai_payload(prompt, model, stream=False)
    for attempt in range(4):
        r = requests.post(url, headers=headers, json=body, timeout=120)
        if r.status_code in (429, 503):        # lỗi tạm → chờ rồi thử lại
            time.sleep(2 * (attempt + 1)); continue
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


def _openai_stream(prompt: str, model: str | None) -> Iterator[str]:
    import time
    import requests
    url, headers, body = _openai_payload(prompt, model, stream=True)
    # Retry cho lỗi tạm thời 429/503 của free tier
    last = None
    for attempt in range(4):
        try:
            r = requests.post(url, headers=headers, json=body, timeout=120, stream=True)
            r.raise_for_status()
            break
        except requests.exceptions.HTTPError as e:
            last = e
            if e.response is not None and e.response.status_code in (429, 503):
                time.sleep(2 * (attempt + 1)); continue
            raise
    else:
        raise last
    r.encoding = "utf-8"      # SSE thường không khai báo charset → ép UTF-8 (sửa lỗi vỡ tiếng Việt)
    with r:
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if chunk == "[DONE]":
                break
            try:
                delta = json.loads(chunk)["choices"][0]["delta"]
                if "content" in delta and delta["content"]:
                    yield delta["content"]
            except (json.JSONDecodeError, KeyError, IndexError):
                continue


# ─────────────────────────── Public API (dispatch) ───────────────────────────
def generate(prompt: str, model: str | None = None) -> str:
    """Sinh câu trả lời (blocking). Backend openai lỗi → tự dự phòng sang Ollama (local)."""
    if settings.llm_backend == "openai":
        try:
            return _openai_generate(prompt, model)
        except Exception as e:
            print(f"[llm] OpenAI lỗi ({str(e)[:60]}) → dự phòng Ollama")
            return _ollama_generate(prompt, None)
    return _ollama_generate(prompt, model)


def stream(prompt: str, model: str | None = None) -> Iterator[str]:
    """Streaming. Backend openai lỗi (trước khi ra chữ) → tự dự phòng sang Ollama."""
    if settings.llm_backend == "openai":
        emitted = False
        try:
            for tok in _openai_stream(prompt, model):
                emitted = True
                yield tok
            return
        except Exception as e:
            if emitted:
                return                      # đã ra chữ rồi → dừng, tránh lặp
            print(f"[llm] OpenAI stream lỗi ({str(e)[:60]}) → dự phòng Ollama")
        yield from _ollama_stream(prompt, None)
    else:
        yield from _ollama_stream(prompt, model)
