# -*- coding: utf-8 -*-
"""Dọn câu trả lời của mô hình: bỏ kể lể mở đầu, câu kết thừa, trích dẫn trống.

Tách riêng khỏi rag.py một cách CÓ CHỦ Ý: đây là xử lý chuỗi thuần tuý,
không cần mô hình, không cần index, không cần numpy. Để nó nằm trong
rag.py thì muốn kiểm thử phải kéo theo cả bộ truy hồi và reranker — và
CI (vốn cố ý không cài thư viện nặng) không chạy nổi.
"""
from __future__ import annotations

import re


# Câu mở đầu kiểu kể lể. Prompt cấm rồi nhưng mô hình 1,5 tỷ tuân thủ không
# ổn định — lần sạch lần không. Dọn dứt khoát ở đây đáng tin hơn là hy vọng.
#
# KHÔNG dùng dấu lặp (+) ở cuối: bản đầu tiên có, và nó nuốt hết câu này tới
# câu khác cho tới khi câu trả lời rỗng. Một bộ dọn có thể xoá mất câu trả
# lời thì tệ hơn là không dọn.
_PREAMBLE_RE = re.compile(
    r"^\s*(?:"
    # "Từ thông tin trong tài liệu, chúng ta có thể thấy rằng"
    # "Dựa vào ngữ cảnh đã cho, ta biết rằng"  — một mẫu bao nhiều biến thể,
    # vì mô hình diễn đạt khác nhau mỗi lần.
    r"(?:từ|theo|dựa\s+(?:vào|trên)|căn\s+cứ)[^.\n]{0,70}?"
    r"(?:tài\s+liệu|ngữ\s+cảnh|đoạn\s+văn|thông\s+tin)[^.\n]{0,50}?"
    r"(?:chúng\s+ta|ta)\s+(?:có\s+thể\s+)?(?:thấy|biết|hiểu)(?:\s+rằng)?\s*[,:]?"
    r"|(?:từ|theo|dựa\s+(?:vào|trên))[^.\n]{0,50}?"
    r"(?:tài\s+liệu|ngữ\s+cảnh|đoạn\s+văn)[^.\n]{0,30}?[,:]"
    r"|để\s+(?:trả\s+lời|giải\s+quyết)\s+câu\s+hỏi[^:.\n]{0,40}[:.]"
    r"|chúng\s+ta\s+(?:sẽ|có\s+thể\s+thấy)\s+(?:rằng\s+)?"
    r"|trả\s+lời\s*:"
    # Câu THÔNG BÁO trước khi trả lời: "Chúng tôi có thông tin chính xác về
    # nhiệt độ nước nóng cho việc vệ sinh máy:" — nhắc lại câu hỏi rồi mới
    # vào nội dung. Không sai, nhưng bắt người đọc đọc câu hỏi của chính
    # mình một lần nữa trước khi thấy con số.
    r"|(?:chúng\s+tôi|tôi|hệ\s+thống)\s+có\s+(?:đầy\s+đủ\s+)?"
    r"(?:thông\s+tin|dữ\s+liệu|câu\s+trả\s+lời)[^:.\n]{0,80}[:.]"
    r"|dưới\s+đây\s+là[^:.\n]{0,60}[:.]"
    r")\s*", re.I)

_EPILOGUE_RE = re.compile(
    r"\s*(?:đây\s+là\s+(?:thông\s+tin|câu\s+trả\s+lời)[^.\n]{0,60}\.?"
    r"|hy\s+vọng\s+(?:thông\s+tin|điều)[^.\n]{0,60}\.?"
    r"|nếu\s+(?:bạn\s+)?cần\s+thêm[^.\n]{0,60}\.?)\s*$", re.I)

_DANGLING_CITE_RE = re.compile(r"\n*\s*(?:\[\d+\]\s*){1,6}$")

# Không cắt nếu phần còn lại ngắn hơn ngần này — chốt an toàn tuyệt đối
_MIN_KEEP_CHARS = 20
_MIN_KEEP_RATIO = 0.45


# Lời mào đầu dài nhất từng gặp khoảng 90 ký tự. Cho rộng gấp đôi rồi chặn
# cứng: cắt quá ngần này thì không còn là cắt lời mào đầu nữa.
_MAX_CUT_CHARS = 200


def _safe_sub(pattern, text: str, max_cut: int | None = None) -> str:
    """Thay thế MỘT lần, và chỉ chấp nhận nếu còn lại đủ nội dung.

    Hai cách chặn, dùng cho hai tình huống khác nhau:

    - ``max_cut``: chặn theo LƯỢNG BỊ CẮT. Dùng cho lời mào đầu, vì nó vốn
      ngắn và nằm ở đầu. Chặn theo tỉ lệ còn lại thì hỏng ở đúng ca hay
      gặp nhất — mào đầu 89 ký tự, câu trả lời 50 ký tự: phần còn lại
      không đạt 45% nên lời mào đầu được giữ nguyên, tức là bộ dọn không
      làm gì cả ở chính chỗ nó sinh ra để làm.

    - tỉ lệ (mặc định): dùng cho câu kết và trích dẫn trống, nơi không
      đoán trước được độ dài.
    """
    out = pattern.sub("", text, count=1).strip()
    if len(out) < _MIN_KEEP_CHARS:
        return text
    if max_cut is not None:
        return out if len(text) - len(out) <= max_cut else text
    if len(out) < len(text) * _MIN_KEEP_RATIO:
        return text
    return out


def clean_answer(text: str) -> str:
    """Dọn câu trả lời: bỏ kể lể mở đầu, câu kết thừa, trích dẫn trống."""
    t = (text or "").strip()
    if len(t) < _MIN_KEEP_CHARS:
        return t
    # Lặp tối đa 3 vòng: mô hình hay xếp chồng hai, ba câu kể lể
    # ("Từ đoạn văn, chúng ta có thể thấy rằng..."). Mỗi vòng vẫn qua chốt
    # an toàn, và dừng ngay khi không cắt được gì nữa.
    for _ in range(3):
        before = t
        t = _safe_sub(_PREAMBLE_RE, t, max_cut=_MAX_CUT_CHARS)
        if t == before:
            break
    t = _safe_sub(_DANGLING_CITE_RE, t)
    t = _safe_sub(_EPILOGUE_RE, t)
    # Dấu trích dẫn "[1]" lạc lên đầu câu trả lời thì vô nghĩa — nó phải
    # đứng sau mệnh đề mà nó dẫn nguồn. Chỉ gỡ khi nó mở đầu.
    t = re.sub(r"^\s*\[\d+\]\s*", "", t)
    # Mô hình đôi khi bọc cả câu trong ngoặc vuông: "[Tài liệu không nêu rõ.]"
    t = t.strip()
    if t.startswith("[") and t.endswith("]") and t.count("[") == 1:
        t = t[1:-1].strip()
    return (t[0].upper() + t[1:]) if t and t[0].islower() else t
