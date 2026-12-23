"""Phân tích metadata tài liệu ISO/QMS từ MÃ tài liệu + tên file + nội dung.

Bóc: doc_code, doc_type, iso_standard, version, status (effective/obsolete).
Phục vụ: chỉ index bản Hiệu lực, lọc theo loại/tiêu chuẩn, trích dẫn kèm mã+phiên bản.
"""
from __future__ import annotations

import re

# Tiền tố mã → loại tài liệu (điều chỉnh theo quy ước công ty)
DOC_TYPE_MAP = {
    "SOP": "SOP", "QT": "SOP", "SP": "SOP",          # SP = Standard Procedure = quy trình
    "WI": "WI", "HD": "WI",                           # Work Instruction / hướng dẫn
    "GMP": "GMP",
    "QMS": "Manual", "STCL": "Manual", "SM": "Manual", "SD": "Document",
    "BM": "Form", "F": "Form", "FR": "Form", "FORM": "Form",
    "JD": "JobDesc",
    "FSMS": "Manual", "EMS": "Manual", "OHS": "Manual",
}
# Tiền tố / từ khóa → tiêu chuẩn ISO
ISO_BY_PREFIX = {"QMS": "ISO 9001", "FSMS": "ISO 22000", "EMS": "ISO 14001", "OHS": "ISO 45001"}
ISO_KEYWORDS = {
    "ISO 9001": ["iso 9001", "9001"], "ISO 22000": ["iso 22000", "22000", "haccp", "fsms"],
    "ISO 14001": ["iso 14001", "14001", "môi trường"], "ISO 45001": ["iso 45001", "45001", "an toàn"],
    "GMP": ["gmp", "thực hành sản xuất tốt"],
}
# Dấu hiệu thu hồi (dạng token trong tên file, có/không dấu; và cụm trong nội dung)
OBSOLETE_TOKENS = {"thuhoi", "thu-hoi", "hethieuluc", "obsolete", "superseded",
                   "cu", "old", "huy", "expired", "outdated"}
OBSOLETE_PHRASES = ["thu hồi", "hết hiệu lực", "đã hủy", "không còn hiệu lực", "no longer valid"]

# Mã tài liệu: 2-5 chữ HOA + các nhóm nối bằng '-' (VD SOP-VS-E201, QMS-01, GMP-F02)
CODE_RE = re.compile(r"([A-Z]{2,5}(?:-[A-Z0-9]+){1,4})")
# Phiên bản: v2, v2.0, ver 3, rev 3, phiên bản 2, pb2, lần 3
VER_RE = re.compile(r"(?:\b|_)(?:v|ver|rev|phiên bản|phien ban|pb|lần|lan)[\s._-]*([0-9]+(?:\.[0-9]+)?)", re.I)
# Cắt đuôi phiên bản/trạng thái khỏi tên để lấy mã sạch.
# Yêu cầu có DẤU PHÂN CÁCH trước, và chữ version phải theo sau bởi SỐ (tránh nuốt 'VS').
STRIP_TAIL = re.compile(
    r"[_\-\s]+(?:(?:v|ver|rev|pb|lần|lan|phiên bản|phien ban)[\s._-]*[0-9]"
    r"|thuhoi|thu\s?hoi|hethieuluc|cu|old|huy|obsolete|superseded|expired)[\s._-]*.*$",
    re.I,
)


# ── Nhãn trong NỘI DUNG (khối tiêu đề kiểm soát tài liệu ISO) ──
LBL_CODE = re.compile(r"(?:mã\s*(?:tài\s*liệu|số|hiệu)|document\s*(?:code|no|number)|doc\.?\s*no)\s*[:.\-]?\s*([A-Z][A-Z0-9][A-Z0-9\-/.]{1,22})", re.I)
LBL_VER = re.compile(r"(?:phiên\s*bản|lần\s*(?:ban\s*hành|soát\s*xét|sửa\s*đổi)|version|revision|rev)\s*[:.\-]?\s*([0-9]+(?:\.[0-9]+)?)", re.I)
LBL_DATE = re.compile(r"(?:ngày\s*(?:ban\s*hành|hiệu\s*lực|áp\s*dụng)|effective\s*date)\s*[:.\-]?\s*([0-9]{1,2}[/\-.][0-9]{1,2}[/\-.][0-9]{2,4})", re.I)
LBL_STATUS = re.compile(r"(?:trạng\s*thái|status)\s*[:.\-]?\s*(hiệu\s*lực|thu\s*hồi|còn\s*hiệu\s*lực|hết\s*hiệu\s*lực|effective|obsolete|active|expired)", re.I)


# ── Làm sạch mã tài liệu ─────────────────────────────────────────────────
# Đo trên index 4.736 đoạn: 45 đoạn bị gắn mã rác. Hai nguồn lỗi:
#   1) LBL_CODE bắt cụm chữ không có số  -> "ENG-VIE", "CT-TTG", "CNV", "LON/"
#   2) CODE_RE cho phép tới 4 nhóm       -> "FR-AC-22-ASSET" thay vì "FR-AC-22"
# Hai quy tắc dưới đây dọn 44/45 đoạn đó mà không đụng mã hợp lệ.
_TAIL_WORD = re.compile(r"^(?P<keep>[A-Z]{2,5}(?:-[A-Z0-9]{1,4})?-\d{1,3})-[A-Z]{3,}$")


def clean_doc_code(code: str) -> str:
    """Trả về mã đã làm sạch, hoặc "" nếu không phải mã tài liệu."""
    if not code:
        return ""
    c = code.strip().upper().strip("-/.,:;()[]")
    if not c:
        return ""
    # Mã tài liệu LUÔN có ít nhất một chữ số (SP-IT-01, QMS-01, GMP-F02).
    # Cụm toàn chữ là nhãn/tiêu đề bị OCR hoặc regex bắt nhầm.
    if not any(ch.isdigit() for ch in c):
        return ""
    # Cắt đuôi là TỪ tiếng Anh dính vào sau phần số: FR-AC-22-ASSET -> FR-AC-22
    m = _TAIL_WORD.match(c)
    if m:
        c = m.group("keep")
    return c


def _version_key(v: str) -> tuple:
    """Đổi '2.0' → (2,0) để so sánh phiên bản (bản lớn hơn = mới hơn)."""
    try:
        return tuple(int(x) for x in v.split("."))
    except Exception:
        return (0,)


def parse_doc_meta(filename: str, text: str = "") -> dict:
    name = filename.rsplit(".", 1)[0]
    head = text[:1500]                       # khối tiêu đề kiểm soát thường ở đầu
    low = f"{name} {text[:500]}".lower()
    name_tokens = set(re.split(r"[_\-\s.]+", name.lower()))

    # ƯU TIÊN nhãn trong NỘI DUNG (đáng tin hơn tên file); fallback sang tên file.
    cm = LBL_CODE.search(head)
    doc_code = clean_doc_code(cm.group(1)) if cm else ""
    effective_date = (LBL_DATE.search(head).group(1) if LBL_DATE.search(head) else "")
    content_ver = LBL_VER.search(head)
    content_status = LBL_STATUS.search(head)

    if not doc_code:                          # tên file không có mã → thử pattern trên tên
        m = CODE_RE.search(STRIP_TAIL.sub("", name).upper())
        doc_code = clean_doc_code(m.group(1)) if m else ""
    prefix = doc_code.split("-")[0] if doc_code else ""

    # Loại tài liệu
    doc_type = DOC_TYPE_MAP.get(prefix, "")
    if not doc_type:
        for kw, t in [("sop", "SOP"), ("gmp", "GMP"), ("biểu mẫu", "Form"),
                      ("hướng dẫn", "WI"), ("sổ tay", "Manual")]:
            if kw in low:
                doc_type = t; break
    doc_type = doc_type or "Other"

    # Tiêu chuẩn ISO
    iso = ISO_BY_PREFIX.get(prefix, "")
    if not iso:
        for std, kws in ISO_KEYWORDS.items():
            if any(k in low for k in kws):
                iso = std; break

    # Phiên bản: nhãn nội dung > tên file
    if content_ver:
        version = content_ver.group(1)
    else:
        vm = VER_RE.search(name)
        version = vm.group(1) if vm else ""

    # Trạng thái: nhãn nội dung > dấu hiệu tên/nội dung
    if content_status:
        s = content_status.group(1).lower()
        status = "obsolete" if any(k in s for k in ["thu hồi", "hết", "obsolete", "expired"]) else "effective"
    else:
        obsolete = bool(name_tokens & OBSOLETE_TOKENS) or any(p in low for p in OBSOLETE_PHRASES)
        status = "obsolete" if obsolete else "effective"

    return {
        "doc_code": doc_code, "doc_type": doc_type, "iso_standard": iso,
        "version": version, "version_key": _version_key(version),
        "effective_date": effective_date, "status": status,
    }


def resolve_effective(items: list[dict]) -> list[dict]:
    """Từ danh sách file (mỗi item có 'meta' đã parse + 'record'), giữ lại bản HIỆU LỰC MỚI NHẤT
    cho mỗi doc_code; bỏ bản thu hồi và bản version thấp hơn.

    Trả về danh sách item được giữ; gắn item['drop_reason'] cho bản bị loại.
    """
    best: dict[str, dict] = {}
    keep, dropped = [], []
    for it in items:
        meta = it["meta"]
        if meta["status"] == "obsolete":
            it["drop_reason"] = "thu hồi"
            dropped.append(it); continue
        code = meta["doc_code"]
        if not code:                      # không có mã → không gộp version, giữ nguyên
            keep.append(it); continue
        cur = best.get(code)
        if cur is None or meta["version_key"] > cur["meta"]["version_key"]:
            if cur is not None:
                cur["drop_reason"] = f"bản cũ (v{cur['meta']['version'] or '?'})"
                dropped.append(cur)
            best[code] = it
        else:
            it["drop_reason"] = f"bản cũ (v{meta['version'] or '?'})"
            dropped.append(it)
    keep.extend(best.values())
    return keep, dropped
