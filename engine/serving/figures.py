# -*- coding: utf-8 -*-
"""Kết xuất TRANG GỐC của tài liệu để người dùng xem được hình ảnh.

Vì sao không sinh hình bằng AI: tài liệu hướng dẫn công việc của nhà máy
chứa ẢNH CHỤP THẬT — van chiết, băng tải, bảng điều khiển — kèm chú thích
"Hình 22", "Fig 25". Công nhân cần nhìn đúng cái máy của mình. Một hình do
mô hình vẽ ra sẽ trông hợp lý mà sai thiết bị, và trong nhà máy thực phẩm
thì đó là hướng dẫn sai thao tác.

Nên module này không vẽ gì cả. Nó tìm đúng trang trong PDF gốc rồi kết
xuất thành ảnh. Cái người dùng thấy chính là tài liệu đã được phê duyệt.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

CACHE = Path(__file__).parent.parent / "data" / "page_cache"
INDEX = CACHE / "index.json"

# "Hình 22", "Fig 25", "Figure 3", "Hình/Fig 22"
FIG_RE = re.compile(r"\b(?:hình|fig(?:ure)?)\s*[/\\]?\s*(?:fig\s*)?(\d{1,3})\b", re.I)

ASK_IMAGE_RE = re.compile(
    r"\b(hình|ảnh|hình ảnh|xem hình|minh hoạ|minh họa|figure|fig|"
    r"vẽ|sơ đồ|lưu đồ|cho (tôi )?xem|trông như thế nào)\b", re.I)


def wants_image(text: str) -> bool:
    return bool(ASK_IMAGE_RE.search(text or ""))


def figure_numbers(text: str) -> list[int]:
    """Các số hình được nhắc tới trong câu hỏi hoặc câu trả lời."""
    return sorted({int(m.group(1)) for m in FIG_RE.finditer(text or "")})


def _load() -> dict:
    if INDEX.exists():
        try:
            return json.loads(INDEX.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save(d: dict) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _page_map(pdf: Path, code: str, dpi: int) -> dict[int, int]:
    """Số hình -> số trang. OCR từng trang một lần rồi nhớ lại."""
    idx = _load()
    key = f"{code}::map"
    if key in idx:
        return {int(k): v for k, v in idx[key].items()}

    import pytesseract
    from pdf2image import convert_from_path

    pages = convert_from_path(str(pdf), dpi=dpi)
    mapping: dict[int, int] = {}
    for i, img in enumerate(pages, 1):
        try:
            txt = pytesseract.image_to_string(img, lang="vie+eng")
        except Exception:
            continue
        for num in figure_numbers(txt):
            mapping.setdefault(num, i)     # giữ trang xuất hiện ĐẦU tiên
    idx[key] = {str(k): v for k, v in mapping.items()}
    _save(idx)
    return mapping


def _page_texts(pdf: Path, code: str, dpi: int) -> dict[int, str]:
    """OCR từng trang một lần rồi nhớ lại (dùng cho cả tra hình lẫn tra đoạn)."""
    idx = _load()
    key = f"{code}::text"
    if key in idx:
        return {int(k): v for k, v in idx[key].items()}

    import pytesseract
    from pdf2image import convert_from_path

    out: dict[int, str] = {}
    for i, img in enumerate(convert_from_path(str(pdf), dpi=dpi), 1):
        try:
            out[i] = pytesseract.image_to_string(img, lang="vie+eng")
        except Exception:
            out[i] = ""
    idx[key] = {str(k): v for k, v in out.items()}
    # tiện thể dựng luôn bản đồ số hình -> trang
    fmap: dict[int, int] = {}
    for i, t in out.items():
        for num in figure_numbers(t):
            fmap.setdefault(num, i)
    idx[f"{code}::map"] = {str(k): v for k, v in fmap.items()}
    _save(idx)
    return out


def _norm(s: str) -> set[str]:
    return {w for w in re.findall(r"[0-9a-zA-ZÀ-ỹ]{3,}", (s or "").lower())}


def pages_for_text(pdf_path: str | Path, code: str, snippets: list[str],
                   dpi: int = 150, min_overlap: float = 0.28) -> list[int]:
    """Các trang khớp nhất với những đoạn văn đã được trích dẫn.

    Cần cái này vì bản đồ theo SỐ HÌNH chỉ chạy khi câu trả lời tình cờ nhắc
    "Hình 22" — mà điều đó phụ thuộc vào việc đoạn văn được truy hồi có chứa
    chú thích hình hay không. Khớp theo nội dung thì luôn tìm được trang
    nguồn, nên người dùng luôn thấy được hình trong trang đó.
    """
    pdf = Path(pdf_path)
    if not pdf.exists() or not snippets:
        return []
    texts = _page_texts(pdf, code, dpi)
    if not texts:
        return []
    hits: list[tuple[float, int]] = []
    for sn in snippets:
        ws = _norm(sn)
        if len(ws) < 8:
            continue
        best, score = None, 0.0
        for pg, t in texts.items():
            ov = len(ws & _norm(t)) / len(ws)
            if ov > score:
                best, score = pg, ov
        if best and score >= min_overlap:
            hits.append((score, best))
    # giữ thứ tự trang, bỏ trùng
    return sorted({pg for _, pg in hits})


def render(pdf_path: str | Path, code: str, figures: list[int] | None = None,
           pages: list[int] | None = None, snippets: list[str] | None = None,
           dpi: int = 150, max_pages: int = 4) -> dict:
    """Kết xuất các trang chứa hình được yêu cầu.

    Trả {ok, images:[{url, page, figures}], total_pages, reason}.
    """
    pdf = Path(pdf_path)
    if not pdf.exists():
        return dict(ok=False, images=[], reason=f"Không tìm thấy tệp gốc của {code}.")
    try:
        import pytesseract  # noqa: F401
        from pdf2image import convert_from_path, pdfinfo_from_path
    except Exception:
        return dict(ok=False, images=[], reason="Máy chủ thiếu công cụ kết xuất PDF.")

    total = pdfinfo_from_path(str(pdf))["Pages"]

    want_pages: list[int] = []
    fig_of: dict[int, list[int]] = {}
    if pages:
        want_pages = [p for p in pages if 1 <= p <= total]
    elif figures:
        m = _page_map(pdf, code, dpi)
        for f in figures:
            p = m.get(f)
            if p:
                fig_of.setdefault(p, []).append(f)
        want_pages = sorted(fig_of)
    if not want_pages and snippets:
        # Phương án chắc chắn: tìm trang theo chính đoạn văn đã trích dẫn
        want_pages = pages_for_text(pdf, code, snippets, dpi)
    if not want_pages:
        return dict(ok=False, images=[], total_pages=total,
                    reason=(f"Không xác định được trang nguồn trong {code}. "
                            f"Tài liệu này có thể chỉ mô tả bằng chữ."))

    want_pages = want_pages[:max_pages]
    CACHE.mkdir(parents=True, exist_ok=True)
    out = []
    for p in want_pages:
        f = CACHE / f"{code}_p{p}.png"
        if not f.exists():
            imgs = convert_from_path(str(pdf), dpi=dpi, first_page=p, last_page=p)
            if not imgs:
                continue
            imgs[0].save(f)
        out.append({"url": f"/pages/{f.name}", "page": p,
                    "figures": sorted(fig_of.get(p, []))})

    return dict(ok=True, images=out, total_pages=total, reason="")
