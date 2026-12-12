# -*- coding: utf-8 -*-
"""Sinh lưu đồ quy trình từ tài liệu SOP.

NGUYÊN TẮC AN TOÀN: thứ tự các bước được BÓC từ chính tài liệu bằng quy tắc
xác định (đánh số có sẵn trong văn bản). LLM KHÔNG được phép suy ra hay sắp xếp
lại thứ tự.

Lý do: trong nhà máy thực phẩm, một lưu đồ sai thứ tự thao tác nguy hiểm hơn
hẳn việc trả lời "không vẽ được". Mô hình nhỏ đọc văn bản đã qua OCR rất dễ
sinh ra sơ đồ trông thuyết phục mà sai trình tự. Nếu tài liệu không đánh số
bước rõ ràng, module này TỪ CHỐI vẽ thay vì đoán.
"""
from __future__ import annotations

import re

# Ý định vẽ
DRAW_RE = re.compile(
    r"\b(vẽ|sơ đồ|lưu đồ|flow\s*chart|flowchart|biểu đồ|diagram|sơ đồ hoá)\b", re.I)

# Các kiểu đánh số bước gặp trong SOP của nhà máy:
#   "5.1 Chuẩn bị"   "Bước 3: Kiểm tra"   "3. Vệ sinh"   "Step 2 - Rinse"
STEP_PATTERNS = [
    re.compile(r"^\s*(?:bước|step)\s*(\d{1,2})\s*[:.\-–]\s*(.+)$", re.I),
    re.compile(r"^\s*(\d{1,2})\.(\d{1,2})\s+(.{4,})$"),
    re.compile(r"^\s*(\d{1,2})[.)]\s+(.{4,})$"),
]

# Dòng KHÔNG phải bước: mục lục, tiêu đề hành chính, dòng chỉ có số trang
NOISE_RE = re.compile(
    r"^\s*(mục lục|table of contents|trang|page|phụ lục|appendix|"
    r"người soạn|người duyệt|ngày ban hành|lần ban hành|mã số|code)\b", re.I)

MAX_LABEL = 70


def wants_diagram(q: str) -> bool:
    return bool(DRAW_RE.search(q or ""))


def _clean(s: str) -> str:
    s = " ".join((s or "").split())
    s = s.strip(" .;:-–—")
    # bỏ phần tiếng Thái/tiếng Anh dính đuôi cho nhãn gọn
    s = re.split(r"\s{2,}", s)[0]
    return s[:MAX_LABEL].strip()


def extract_steps(text: str) -> list[tuple[str, str]]:
    """Bóc các bước đã ĐÁNH SỐ SẴN trong văn bản. Trả [] nếu không có."""
    out: list[tuple[str, str]] = []
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        if not line or NOISE_RE.match(line):
            continue
        for pat in STEP_PATTERNS:
            m = pat.match(line)
            if not m:
                continue
            g = m.groups()
            num = f"{g[0]}.{g[1]}" if len(g) == 3 else g[0]
            label = _clean(g[-1])
            if len(label) >= 4 and not label.isdigit():
                out.append((num, label))
            break

    # Khử trùng lặp theo số bước, giữ lần xuất hiện đầu (mục lục thường ở sau)
    seen, uniq = set(), []
    for num, label in out:
        if num in seen:
            continue
        seen.add(num)
        uniq.append((num, label))
    return uniq


def _esc(s: str) -> str:
    """Mermaid: thoát ký tự phá cú pháp."""
    return s.replace('"', "'").replace("[", "(").replace("]", ")").replace("|", "/")


def to_mermaid(steps: list[tuple[str, str]], title: str = "") -> str:
    lines = ["flowchart TD"]
    if title:
        lines.append(f'    start(["{_esc(title)}"])')
    prev = "start" if title else None
    for i, (num, label) in enumerate(steps):
        nid = f"s{i}"
        lines.append(f'    {nid}["{_esc(num)}. {_esc(label)}"]')
        if prev:
            lines.append(f"    {prev} --> {nid}")
        prev = nid
    lines.append('    done(["Kết thúc"])')
    lines.append(f"    {prev} --> done")
    return "\n".join(lines)


def build(text: str, title: str = "", min_steps: int = 3) -> dict:
    """Trả về {ok, mermaid, steps, reason}.

    ok=False kèm reason nếu tài liệu không đủ căn cứ để vẽ — KHÔNG đoán.
    """
    steps = extract_steps(text)
    if len(steps) < min_steps:
        return dict(
            ok=False, mermaid="", steps=steps,
            reason=(f"Tài liệu này không mô tả các bước theo trình tự đánh số rõ ràng "
                    f"(chỉ nhận ra {len(steps)} bước). Để tránh vẽ sai thứ tự thao tác, "
                    f"hệ thống không tự suy diễn. Mời xem bản gốc."))
    return dict(ok=True, mermaid=to_mermaid(steps, title), steps=steps, reason="")
