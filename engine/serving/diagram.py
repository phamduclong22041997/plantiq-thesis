# -*- coding: utf-8 -*-
"""Trả lời câu hỏi "vẽ quy trình đó" bằng LƯU ĐỒ GỐC trong tài liệu.

QUYẾT ĐỊNH THIẾT KẾ: không sinh lưu đồ mới.

Các SOP của nhà máy đã chứa lưu đồ chính thức, vẽ sẵn trong bảng
"Bước | Lưu đồ | Giải thích | Trách nhiệm | Biểu mẫu", kèm khối quyết định và
mã biểu mẫu của từng bước. Sinh lại bằng Mermaid từ văn bản OCR sẽ:

  - kém chính xác hơn (OCR phá vỡ cấu trúc bảng, trộn lẫn các cột),
  - thiếu thông tin (mất cột trách nhiệm và biểu mẫu),
  - và KHÔNG phải tài liệu kiểm soát — không có giá trị khi đánh giá ISO.

Vì vậy module này định vị trang chứa lưu đồ rồi kết xuất đúng trang đó.
Người vận hành nhìn thấy chính xác thứ đã được phê duyệt.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

CACHE_DIR = Path(__file__).parent.parent / "data" / "diagram_cache"
INDEX = CACHE_DIR / "pages.json"

# Dấu hiệu một trang có chứa lưu đồ quy trình
FLOW_HINTS = ("lưu đồ", "flow chart", "flowchart", "các bước thực hiện", "sơ đồ")
STEP_HINT = re.compile(r"\bbước\b|\bstep\b", re.I)

DRAW_RE = re.compile(
    r"\b(vẽ|sơ đồ|lưu đồ|flow\s*chart|flowchart|biểu đồ|diagram|minh hoạ|minh họa)\b", re.I)


def wants_diagram(q: str) -> bool:
    return bool(DRAW_RE.search(q or ""))


def _score(text: str) -> int:
    t = (text or "").lower()
    s = sum(2 for h in FLOW_HINTS if h in t)
    s += min(len(STEP_HINT.findall(t)), 4)
    return s


def _load_index() -> dict:
    if INDEX.exists():
        try:
            return json.loads(INDEX.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_index(d: dict):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def find_and_render(pdf_path: str | Path, code: str, dpi: int = 150,
                    max_pages: int = 3) -> dict:
    """Tìm trang chứa lưu đồ và kết xuất ảnh. Có cache theo mã tài liệu.

    Trả {ok, images: [path], pages: [int], total_pages, reason}.
    """
    pdf_path = Path(pdf_path)
    idx = _load_index()
    key = code.upper()

    if key in idx and all(Path(p).exists() for p in idx[key]["images"]):
        return dict(ok=True, **idx[key])

    if not pdf_path.exists():
        return dict(ok=False, images=[], pages=[], total_pages=0,
                    reason=f"Không tìm thấy tệp gốc của {code}.")
    try:
        import pytesseract
        from pdf2image import convert_from_path
    except Exception:
        return dict(ok=False, images=[], pages=[], total_pages=0,
                    reason="Thiếu công cụ kết xuất PDF trên máy chủ.")

    try:
        pages = convert_from_path(str(pdf_path), dpi=dpi)
    except Exception as e:
        return dict(ok=False, images=[], pages=[], total_pages=0,
                    reason=f"Không đọc được tệp gốc: {type(e).__name__}")

    scored = []
    for i, img in enumerate(pages):
        try:
            t = pytesseract.image_to_string(img, lang="vie+eng")
        except Exception:
            t = ""
        scored.append((_score(t), i))

    picked = sorted([p for p in scored if p[0] >= 3], reverse=True)[:max_pages]
    if not picked:
        return dict(ok=False, images=[], pages=[], total_pages=len(pages),
                    reason=(f"{code} không có trang nào chứa lưu đồ quy trình. "
                            f"Tài liệu này mô tả bằng văn bản; mời xem bản gốc."))

    picked = sorted(picked, key=lambda x: x[1])      # giữ thứ tự trang
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out, nums = [], []
    for _, i in picked:
        f = CACHE_DIR / f"{key}_p{i+1}.png"
        pages[i].save(f)
        out.append(str(f))
        nums.append(i + 1)

    rec = dict(images=out, pages=nums, total_pages=len(pages), reason="")
    idx[key] = rec
    _save_index(idx)
    return dict(ok=True, **rec)


def caption(code: str, rec: dict, title: str = "") -> str:
    """Câu trả lời kèm trích dẫn — luôn chỉ rõ nguồn là tài liệu gốc."""
    if not rec.get("ok"):
        return rec.get("reason", "Không hiển thị được lưu đồ.")
    pg = ", ".join(str(p) for p in rec["pages"])
    what = f'{code}' + (f' — "{title}"' if title else "")
    n = "trang" if len(rec["pages"]) == 1 else "các trang"
    return (f"Lưu đồ quy trình của {what} nằm ở {n} {pg}/{rec['total_pages']} "
            f"trong tài liệu gốc. Đây là bản vẽ chính thức đã được phê duyệt, "
            f"không phải sơ đồ do hệ thống tự sinh.")
