"""Cổng kiểm tra TỒN TẠI thực thể — chặn câu hỏi nhắc tới mã tài liệu không có thật.

Lý do: cổng theo ngưỡng tương đồng (relevance gating) KHÔNG chặn được câu kiểu
"quy trình SP-QA-99 nói gì" hay "máy X-999 bảo trì bao lâu", vì chúng dùng đúng
từ vựng nhà máy nên điểm ngữ nghĩa rất cao (đo được 0.567, cao hơn nhiều câu thật).

Đây là phép TRA CỨU, không phải phán đoán ngữ nghĩa → miễn nhiễm với vấn đề đó.
Nguồn chân lý: sổ đăng ký ISO (Master List of DOCUMENT/FORM).
"""
from __future__ import annotations
import json, re
from functools import lru_cache
from pathlib import Path

REG = Path(__file__).parent.parent / "evaluation" / "results" / "iso_register.json"
ENT = Path(__file__).parent.parent / "evaluation" / "results" / "entity_registry.json"
# mã tài liệu kiểm soát: SP-QA-05, FR-MR-11, WI-MX-10, QM-MR-01, SSOP-xx-01…
CODE_RE = re.compile(r"\b((?:QM|SP|WI|FR|SD|JD|SSOP)-[A-Z]{2,4}-\d{1,3})\b", re.I)
# thiết bị (MX-ME-02, MX-WE-07) và bồn chứa (TK2300) — trích từ nội dung tài liệu
EQ_RE = re.compile(r"\b([A-Z]{2}-[A-Z]{2}-\d{2,3})\b", re.I)
TK_RE = re.compile(r"\b(TK\s?\d{3,4})\b", re.I)


@lru_cache(maxsize=1)
def _registry() -> set[str]:
    if not REG.exists():
        return set()
    return {r["code"].upper() for r in json.load(open(REG, encoding="utf-8"))}


@lru_cache(maxsize=1)
def _entities() -> set[str]:
    """Thiết bị + bồn chứa, trích từ nội dung tài liệu đã index."""
    if not ENT.exists():
        return set()
    d = json.load(open(ENT, encoding="utf-8"))
    return {x.upper() for x in d.get("equipment", []) + d.get("tanks", [])}


def extract_codes(text: str) -> list[str]:
    """Bóc các mã tài liệu xuất hiện trong câu hỏi."""
    return sorted({m.group(1).upper() for m in CODE_RE.finditer(text or "")})


def extract_entities(text: str) -> list[str]:
    """Bóc mã thiết bị / bồn chứa; bỏ qua những mã đã là mã tài liệu."""
    doc = set(extract_codes(text))
    out = {m.group(1).upper() for m in EQ_RE.finditer(text or "")} - doc
    out |= {m.group(1).upper().replace(" ", "") for m in TK_RE.finditer(text or "")}
    return sorted(out)


def check(question: str) -> dict:
    """Trả về {ok, unknown, known}. ok=False nghĩa là có mã KHÔNG tồn tại trong sổ đăng ký."""
    reg, ents = _registry(), _entities()
    codes = extract_codes(question)
    things = extract_entities(question)
    unknown = [c for c in codes if reg and c not in reg]
    unknown += [e for e in things if ents and e not in ents]
    known = [c for c in codes if c in reg] + [e for e in things if e in ents]
    return dict(ok=not unknown, unknown=unknown, known=known)


def _kind_of(code: str) -> str:
    """Gọi đúng tên loại: mã tài liệu, thiết bị hay bồn chứa."""
    c = (code or "").upper()
    if TK_RE.fullmatch(c):
        return "bồn chứa"
    if CODE_RE.fullmatch(c):
        return "tài liệu"
    return "thiết bị"


def refusal_message(unknown: list[str]) -> str:
    """Thông báo từ chối CỤ THỂ — hữu ích hơn câu từ chối chung chung.

    Gọi đúng loại thực thể: nói "không tồn tại tài liệu MX-ME-99" là sai,
    đó là mã thiết bị. Người vận hành đọc câu từ chối sai loại sẽ tưởng
    hệ thống hiểu nhầm câu hỏi của mình.
    """
    if len(unknown) == 1:
        c = unknown[0]
        return (f"Không tồn tại {_kind_of(c)} có mã {c} trong hệ thống ISO "
                f"của nhà máy. Vui lòng kiểm tra lại mã.")
    parts = ", ".join(f"{c} ({_kind_of(c)})" for c in unknown)
    return f"Không tồn tại các mã sau trong hệ thống ISO của nhà máy: {parts}."
