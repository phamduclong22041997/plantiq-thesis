"""Trích xuất NỘI DUNG thực từ file — đa định dạng, có OCR cho PDF scan.

Hỗ trợ: .txt .md .csv · .pdf (native + OCR) · .docx .doc · .xlsx .xls · .pptx .ppt
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


# ─────────────────────────── OCR (PDF scan / ảnh) ───────────────────────────
def _ocr_pdf(path: Path) -> str:
    """OCR PDF scan bằng Tesseract (qua pdf2image). Trả text; rỗng nếu thiếu công cụ."""
    from config import settings
    if not settings.ocr_enabled:
        return ""
    try:
        import pytesseract
        from pdf2image import convert_from_path
    except Exception:
        return ""
    try:
        pages = convert_from_path(str(path), dpi=settings.ocr_dpi,
                                  first_page=1, last_page=settings.ocr_max_pages)
    except Exception as e:
        # KHÔNG nuốt lỗi im lặng: file bị bỏ vì lý do gì phải nhìn thấy được,
        # nếu không sẽ bị tính nhầm là "tài liệu rỗng".
        import sys
        print(f"[OCR-FAIL] {path.name}: {type(e).__name__}: {str(e)[:120]}",
              file=sys.stderr, flush=True)
        return ""
    out = []
    for img in pages:
        try:
            out.append(pytesseract.image_to_string(img, lang=settings.ocr_lang))
        except Exception:
            try:
                out.append(pytesseract.image_to_string(img))   # fallback eng mặc định
            except Exception:
                pass
    return "\n".join(out)


# ─────────────────────────── LibreOffice cho định dạng cũ (.doc/.ppt) ───────────────────────────
def _soffice_to_text(path: Path) -> str:
    """Dùng LibreOffice (soffice) chuyển .doc/.ppt/.xls sang text. Rỗng nếu không có soffice."""
    soffice = None
    for c in ("/usr/local/bin/soffice", "/opt/homebrew/bin/soffice", "soffice"):
        if os.path.exists(c) or c == "soffice":
            soffice = c
            break
    if not soffice:
        return ""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            subprocess.run([soffice, "--headless", "--convert-to", "txt:Text",
                            "--outdir", tmp, str(path)],
                           timeout=120, capture_output=True)
            out = Path(tmp) / (path.stem + ".txt")
            if out.exists():
                return out.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            pass
    return ""


def _load_pptx(path: Path) -> str:
    from pptx import Presentation
    prs = Presentation(str(path))
    out = []
    for i, slide in enumerate(prs.slides, 1):
        out.append(f"# Slide {i}")
        for shape in slide.shapes:
            if shape.has_text_frame:
                for p in shape.text_frame.paragraphs:
                    t = "".join(r.text for r in p.runs)
                    if t.strip():
                        out.append(t)
    return "\n".join(out)


def _load_xls(path: Path) -> str:
    import xlrd
    wb = xlrd.open_workbook(str(path))
    out = []
    for ws in wb.sheets():
        out.append(f"# Sheet: {ws.name}")
        for r in range(ws.nrows):
            cells = [str(ws.cell_value(r, c)) for c in range(ws.ncols)]
            line = " | ".join(c for c in cells if c.strip())
            if line:
                out.append(line)
    return "\n".join(out)


# ─────────────────────────── Điểm vào chính ───────────────────────────
def load_text(path: str | Path) -> str:
    """Trích xuất text từ 1 file. PDF ít text → tự OCR. Định dạng cũ → LibreOffice."""
    from config import settings
    path = Path(path)
    ext = path.suffix.lower()

    if ext in (".txt", ".md", ".csv"):
        return path.read_text(encoding="utf-8", errors="ignore")

    if ext == ".pdf":
        text = ""
        try:
            from pypdf import PdfReader
            text = "\n".join((pg.extract_text() or "") for pg in PdfReader(str(path)).pages)
        except Exception:
            text = ""
        if len(text.strip()) < settings.ocr_min_chars:   # scan → OCR
            ocr = _ocr_pdf(path)
            if len(ocr.strip()) > len(text.strip()):
                return ocr
        return text

    if ext == ".docx":
        import docx
        return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)

    if ext in (".xlsx",):
        return _load_excel(path)

    if ext == ".pptx":
        return _load_pptx(path)

    if ext == ".xls":
        try:
            return _load_xls(path)
        except Exception:
            return _soffice_to_text(path)

    if ext in (".doc", ".ppt"):
        return _soffice_to_text(path)

    # thử Unstructured nếu có; nếu không, đọc thô
    try:
        from unstructured.partition.auto import partition
        return "\n".join(el.text for el in partition(filename=str(path)) if getattr(el, "text", None))
    except Exception:
        return path.read_text(encoding="utf-8", errors="ignore")


def load_header(path: str | Path, max_chars: int = 1500) -> str:
    """Đọc NHANH phần đầu tài liệu (khối tiêu đề kiểm soát ISO) — không load cả file lớn.
    Không OCR ở bước này (để nhanh); nếu native rỗng thì trả rỗng, ingest sẽ OCR sau."""
    path = Path(path)
    ext = path.suffix.lower()
    try:
        if ext in (".txt", ".md", ".csv"):
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read(max_chars)
        if ext == ".pdf":
            from pypdf import PdfReader
            return (PdfReader(str(path)).pages[0].extract_text() or "")[:max_chars]
        if ext == ".docx":
            import docx
            doc = docx.Document(str(path))
            out = [p.text for p in doc.paragraphs[:20]]
            for tbl in doc.tables[:1]:
                for row in tbl.rows[:6]:
                    out.append(" | ".join(c.text for c in row.cells))
            return "\n".join(out)[:max_chars]
        if ext == ".xlsx":
            return _load_excel(path)[:max_chars]
        if ext == ".xls":
            return _load_xls(path)[:max_chars]
        if ext == ".pptx":
            return _load_pptx(path)[:max_chars]
    except Exception:
        pass
    try:
        return load_text(path)[:max_chars]
    except Exception:
        return ""


def _load_excel(path) -> str:
    """Trích xuất Excel theo hướng ngữ nghĩa: kèm tên sheet + gắn header vào từng dòng."""
    import openpyxl
    wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        out.append(f"# Sheet: {ws.title}")
        header = [str(c).strip() if c is not None else "" for c in rows[0]]
        has_header = sum(1 for c in header if c and not c.replace(".", "").isdigit()) >= 2
        data_rows = rows[1:] if has_header else rows
        for row in data_rows:
            cells = [("" if c is None else str(c)).strip() for c in row]
            if not any(cells):
                continue
            if has_header:
                parts = [f"{header[i]}: {cells[i]}" for i in range(min(len(header), len(cells)))
                         if cells[i] and header[i]]
                out.append(" | ".join(parts) if parts else " | ".join(c for c in cells if c))
            else:
                out.append(" | ".join(c for c in cells if c))
    return "\n".join(out)
