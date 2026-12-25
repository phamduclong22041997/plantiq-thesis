"""Che danh tính trong câu trả lời — dùng khi quay clip / trình trước người ngoài.

Mặc định TẮT (REDACT_TERMS rỗng) nên không đổi hành vi hệ thống đang chạy.
Che ở đầu ra chứ không ở dữ liệu: index vẫn nguyên, trích dẫn vẫn mở đúng
trang gốc — chỉ phần chữ hiển thị được thay.
"""
from __future__ import annotations

import re
from functools import lru_cache

from config import settings


@lru_cache(maxsize=4)
def _pattern(terms: str):
    words = [t.strip() for t in (terms or "").split(",") if t.strip()]
    if not words:
        return None
    # Khớp cả khi OCR chèn khoảng trắng thừa giữa các từ ("Red  Bull").
    parts = [r"\s+".join(re.escape(w) for w in t.split()) for t in words]
    return re.compile("|".join(parts), re.I)


def active() -> bool:
    return _pattern(settings.redact_terms) is not None


def redact(text: str) -> str:
    pat = _pattern(settings.redact_terms)
    return pat.sub(settings.redact_as, text or "") if pat else (text or "")


def max_term_len() -> int:
    words = [t.strip() for t in (settings.redact_terms or "").split(",") if t.strip()]
    return max((len(w) for w in words), default=0)


class StreamRedactor:
    """Che trên dòng chữ chảy ra dần.

    Một tên có thể bị cắt làm đôi giữa hai token ("Red" | " Bull"), nên phải
    GIỮ LẠI phần đuôi dài bằng tên dài nhất trước khi nhả ra.
    """

    def __init__(self) -> None:
        self._buf = ""
        self._keep = max_term_len() + 4 if active() else 0

    def feed(self, chunk: str) -> str:
        if not self._keep:
            return chunk
        self._buf += chunk or ""
        if len(self._buf) <= self._keep:
            return ""
        # Phải che TOÀN BỘ bộ đệm rồi mới cắt, không phải cắt rồi che phần
        # nhả ra. Giữ đuôi là chưa đủ: chỗ cắt vẫn rơi được vào GIỮA một tên
        # (nửa đầu nằm trong phần sắp nhả, nửa sau nằm trong đuôi giữ lại),
        # và sau khi cắt thì không nửa nào còn khớp — tên lọt ra nguyên vẹn.
        # Che cả bộ đệm là phép làm lại được: chuỗi thay thế không chứa tên
        # nào nên che lại lần nữa cũng không đổi gì.
        red = redact(self._buf)
        out, self._buf = red[:-self._keep], red[-self._keep:]
        return out

    def flush(self) -> str:
        out, self._buf = self._buf, ""
        return redact(out)
