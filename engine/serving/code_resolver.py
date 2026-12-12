# -*- coding: utf-8 -*-
"""Nhận diện mã tài liệu từ câu hỏi người dùng — xếp tầng theo chi phí.

Tầng 1  regex chuẩn hoá   ~0.1 ms   FR-HR12, FRHR12, "fr hr 12"
Tầng 2  khớp gần (typo)   ~2 ms     FR-HRR-12, SP-QA-105 (số sai)
Tầng 3  tìm theo TÊN      ~5 ms     "biểu mẫu hiệu chuẩn cân"
Tầng 4  LLM               ~20 s     chỉ khi 3 tầng trên bó tay (mặc định TẮT)

Nguyên tắc: không gọi LLM cho việc mà tra cứu làm được chính xác và tức thì.
"""
from __future__ import annotations
import json, re, unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

REG = Path(__file__).parent.parent / "evaluation" / "results" / "iso_register.json"
PREFIX = r"(?:QM|SP|WI|FR|SD|JD|SSOP)"
LOOSE = re.compile(rf"\b({PREFIX})[\s._-]?([A-Z]{{2,4}})[\s._-]?(\d{{1,3}})\b", re.I)


@lru_cache(maxsize=1)
def _reg() -> list[dict]:
    return json.load(open(REG, encoding="utf-8")) if REG.exists() else []


@lru_cache(maxsize=1)
def _codes() -> set[str]:
    return {r["code"].upper() for r in _reg()}


def _strip(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def tier1_regex(q: str) -> str | None:
    m = LOOSE.search(q or "")
    if not m:
        return None
    return f"{m.group(1).upper()}-{m.group(2).upper()}-{int(m.group(3)):02d}"


def tier2_fuzzy(q: str, cutoff: float = 0.86) -> tuple[str, float] | None:
    """Sửa lỗi gõ ở PHẦN CHỮ: FR-HRR-12 -> FR-HR-12.

    Phần SỐ phải khớp tuyệt đối. Lý do: SP-QA-99 và SP-QA-09 giống nhau tới
    87% về chuỗi ký tự nhưng là hai tài liệu hoàn toàn khác nhau. Sửa số
    nghĩa là bịa ra một câu trả lời đúng hình thức mà sai nội dung — tệ hơn
    hẳn so với việc trả lời "không tồn tại".
    """
    m = LOOSE.search(q or "")
    if not m:
        return None
    pre, dept, num = m.group(1).upper(), m.group(2).upper(), int(m.group(3))
    guess = f"{pre}-{dept}-{num:02d}"
    if guess in _codes():
        return guess, 1.0
    best, score = None, 0.0
    for c in _codes():
        parts = c.split("-")
        if len(parts) != 3 or int(parts[2]) != num:   # khoá chặt phần số
            continue
        r = SequenceMatcher(None, f"{pre}{dept}", f"{parts[0]}{parts[1]}").ratio()
        if r > score:
            best, score = c, r
    return (best, round(score, 3)) if score >= cutoff else None


# Mã gõ sai PHẦN LOẠI: "FH-HR12" thay vì "FR-HR-12". Mẫu LOOSE bắt buộc
# tiền tố phải là loại có thật nên không khớp gì cả, và câu hỏi rơi xuống
# RAG rồi bị từ chối — dù người dùng chỉ gõ nhầm một chữ cái.
ANYPREF = re.compile(r"\b([A-Z]{2,4})[\s._-]?([A-Z]{2,4})[\s._-]?(\d{1,3})\b", re.I)


def tier2b_wrong_prefix(q: str) -> tuple[str, float] | None:
    """Sửa phần LOẠI khi phòng ban và số đã khớp tuyệt đối.

    Khoá chặt phòng ban và số, chỉ cho sai phần loại — và chỉ trả lời khi
    CHỈ CÓ MỘT tài liệu khớp. Có hai tài liệu cùng phòng cùng số mà khác
    loại thì không có cách nào biết người dùng định hỏi cái nào; đoán bừa
    là bịa ra một câu trả lời đúng hình thức mà sai nội dung.
    """
    for m in ANYPREF.finditer(q or ""):
        pre, dept, num = m.group(1).upper(), m.group(2).upper(), int(m.group(3))
        if pre in PREFIX.split("|"):
            continue                      # tiền tố đúng rồi, để tầng khác lo
        hits = []
        for c in _codes():
            parts = c.split("-")
            if len(parts) == 3 and parts[1] == dept and int(parts[2]) == num:
                hits.append(c)
        if len(hits) == 1:
            r = SequenceMatcher(None, f"{pre}{dept}",
                                f"{hits[0].split('-')[0]}{dept}").ratio()
            return hits[0], round(r, 3)
    return None


# Tên tài liệu thường được NHÉT GIỮA một câu hỏi, không đứng một mình:
#   What is the document code for "Layout of Production line"?
# So cả câu với tên thì phần khung câu hỏi kéo tụt tỷ lệ khớp: cùng tài liệu
# đó, so nguyên câu được 0.62 (trượt), bỏ riêng tên ra được 0.979. Đây đúng
# là lỗi QA báo khi test — câu rơi xuống RAG rồi RAG trả nhầm JD-PD-08.
_QUOTED_RE = re.compile(r"[\"\u201c\u2018\u0027]([^\"\u201d\u2019\u0027]{6,120})[\"\u201d\u2019\u0027]")
_SCAFFOLD_RE = re.compile(
    r"^\s*(what\s+is\s+the\s+document\s+(code|number)\s+(for|of)|"
    r"what\s+is\s+the\s+(code|document)\s+(for|of)|which\s+document\s+(is|covers)|"
    r"m[aã]\s+(s[oố]\s+)?(c[uủ]a|cho)|t[aà]i li[eệ]u)\s*",
    re.I)


def _name_candidates(q: str) -> list[str]:
    """Các chuỗi đáng đem đi khớp tên: phần trong ngoặc kép trước, rồi cả câu."""
    out = [m.group(1).strip() for m in _QUOTED_RE.finditer(q or "")]
    stripped = _SCAFFOLD_RE.sub("", (q or "").strip()).strip(" ?.:;\"\u201c\u201d")
    if stripped and stripped not in out:
        out.append(stripped)
    if q and q not in out:
        out.append(q)
    return out


def tier3_by_name(q: str, cutoff: float = 0.55) -> tuple[str, float] | None:
    """Hỏi mô tả, không có mã: khớp với TÊN tài liệu trong sổ đăng ký."""
    best, score = None, 0.0
    for cand in _name_candidates(q):
        qn = _strip(cand)
        if len(qn) < 8:
            continue
        for r in _reg():
            nm = r.get("name") or ""
            if len(nm) < 6 or nm == r["code"]:      # bỏ mục chưa có tên thật
                continue
            nn = _strip(nm)
            s = SequenceMatcher(None, qn, nn).ratio()
            # thưởng nếu chứa trọn cụm từ khoá
            if nn[:28] and nn[:28] in qn:
                s += 0.25
            # tên tài liệu song ngữ: "Sơ đồ chuyền Sản xuất Layout of Production
            # line" chứa trọn phần tiếng Anh người dùng gõ. Không thưởng ở đây
            # thì câu hỏi tiếng Anh không bao giờ vượt ngưỡng.
            elif len(qn) >= 12 and qn in nn:
                s += 0.30
            if s > score:
                best, score = r["code"], s
        if score >= cutoff:
            break          # ứng viên tốt nhất (ngoặc kép) đã đủ, không cần xét tiếp
    return (best, round(score, 3)) if score >= cutoff else None


def resolve(q: str, allow_llm: bool = False) -> dict:
    """Trả về {code, tier, confidence}. code=None nếu không xác định được."""
    c = tier1_regex(q)
    if c and c in _codes():
        return dict(code=c, tier="regex", confidence=1.0)
    f = tier2_fuzzy(q)
    if f:
        return dict(code=f[0], tier="fuzzy", confidence=f[1])
    if c:   # có dạng mã nhưng không tồn tại -> báo rõ, KHÔNG đoán bừa
        return dict(code=None, tier="absent", confidence=1.0, parsed=c)
    # Tiền tố loại gõ sai ("FH-HR12"): chỉ nhận khi phòng ban và số khớp
    # tuyệt đối VÀ chỉ có đúng một tài liệu như vậy.
    w = tier2b_wrong_prefix(q)
    if w:
        return dict(code=w[0], tier="fuzzy", confidence=w[1])
    # Ngưỡng 0.70 chứ không phải mặc định 0.55: ở mức lỏng, "quy trình chiết
    # rót" khớp "Quy trình chi Payment procedure" ở 60% và trả về một tài liệu
    # kế toán cho câu hỏi về máy chiết rót. Khớp tên sai còn tệ hơn không khớp.
    n = tier3_by_name(q, cutoff=0.70)
    if n:
        return dict(code=n[0], tier="name", confidence=n[1])
    if allow_llm:
        return dict(code=None, tier="llm-needed", confidence=0.0)
    return dict(code=None, tier="none", confidence=0.0)
