# -*- coding: utf-8 -*-
"""Dựng lại câu hỏi nối tiếp thành câu hỏi đứng một mình.

Vì sao cần: "Bao gồm file nào" sau câu "có bao nhiêu quy trình liên quan
đến IT" là câu hỏi hợp lệ với người, nhưng với máy thì nó không có chủ
ngữ. Lịch sử hội thoại tuy đã được đưa vào prompt, nhưng khâu TRUY HỒI
vẫn đi tìm bằng đúng chuỗi "Bao gồm file nào" — và nhặt về tài liệu
phòng MR. LLM đọc đúng những đoạn sai đó rồi kết luận "Tài liệu không
nêu rõ": trả lời sai mà nghe như trả lời đúng.

Chỉ dựng lại khi câu hỏi THẬT SỰ cụt: ngắn, không tự nhắc phòng ban,
loại tài liệu hay mã nào. Nghi ngờ thì để nguyên — dựng lại sai còn tệ
hơn không dựng, vì nó âm thầm đổi câu hỏi của người dùng.
"""
from __future__ import annotations

import re

# Dấu hiệu "cho tôi xem những thứ anh vừa đếm". Đây là câu nối tiếp hay
# gặp nhất: người dùng nhận con số rồi muốn biết đó là những tài liệu nào.
_ENUM_RE = re.compile(
    r"(bao\s*gồm|gồm\s*(những|các|file|tài\s*liệu)?|liệt\s*kê|kể\s*(ra|tên)"
    r"|cụ\s*thể|chi\s*tiết|(là\s*)?(những|các)\s*(file|tài\s*liệu|cái|mã)"
    r"|(file|tài\s*liệu|mã)\s*nào|danh\s*sách)", re.I)

# Từ chỉ loại tài liệu, dịch ngược từ mã sang chữ người dùng hay dùng, để
# câu dựng lại đi qua đúng bộ nhận diện của stats.py mà không cần API mới.
_KIND_WORD = {"SP": "quy trình", "WI": "hướng dẫn", "FR": "biểu mẫu",
              "SD": "tài liệu kỹ thuật", "JD": "mô tả công việc",
              "QM": "sổ tay", "SSOP": "SSOP"}


def _last_user(history: list[dict] | None) -> str:
    for m in reversed(history or []):
        if m.get("role") == "user" and (m.get("content") or "").strip():
            return m["content"].strip()
    return ""


# "cái thứ hai", "mã đầu tiên", "cái cuối" — chọn MỘT mục trong danh sách
# vừa liệt kê. Số đếm viết bằng chữ lẫn bằng số, người dùng gõ cả hai kiểu.
_ORD_WORD = {"nhất": 1, "đầu": 1, "đầu tiên": 1, "hai": 2, "nhì": 2, "ba": 3,
             "tư": 4, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8}
_ORD_RE = re.compile(
    r"\b(?:cái|mã|tài\s*liệu|quy\s*trình|file|thằng|con)?\s*"
    r"(?:thứ\s*)?(nhất|đầu\s*tiên|đầu|hai|nhì|ba|tư|bốn|năm|sáu|bảy|tám|\d{1,2}|cuối(?:\s*cùng)?)\b",
    re.I)
# Dấu hiệu ĐỔI PHẠM VI: giữ nguyên câu hỏi cũ, chỉ thay phòng ban.
_SWITCH_RE = re.compile(r"\b(còn|thế\s*còn|vậy\s*còn|thì\s*sao|thế\s*nào)\b", re.I)
# Mã tài liệu trong một DÒNG LIỆT KÊ của câu trả lời trước. Bộ liệt kê
# luôn xuất ra dạng "  • MÃ — tên", nên neo vào đầu dòng và dấu đầu dòng.
#
# Không bắt mã ở bất cứ đâu trong câu trả lời: câu trả lời nội dung cũng
# nhắc mã khi dẫn nguồn. "Nhiệt độ ... (nguồn: FR-PD-108, WI-PD-12)" có
# hai mã nhưng KHÔNG phải một danh sách — hỏi "cái thứ hai" sau đó mà trả
# về WI-PD-12 là trả lời một câu hỏi người dùng không hề đặt ra.
_LISTED_CODE_RE = re.compile(
    r"^\s*[•\-\*\u2022]\s*((?:QM|SP|WI|FR|SD|JD|SSOP)-[A-Z]{2,4}-\d{1,3})\b",
    re.M)


def _last_bot(history: list[dict] | None) -> str:
    for m in reversed(history or []):
        if m.get("role") != "user" and (m.get("content") or "").strip():
            return m["content"].strip()
    return ""


def _pick_ordinal(q: str, history) -> str | None:
    """"cái thứ hai là gì" -> mã thứ hai trong danh sách vừa trả lời.

    Chỉ chạy khi câu trả lời TRƯỚC thật sự có liệt kê mã. Không có danh
    sách thì "cái thứ hai" không trỏ vào đâu cả, và đoán bừa một mã là
    cách chắc chắn nhất để trả lời sai mà nghe vẫn trôi.
    """
    # Quét NGƯỢC nhiều lượt, không chỉ câu trả lời ngay trước. Sau khi đã
    # hỏi "cái thứ hai là gì", câu trả lời gần nhất chỉ còn một mã — nhưng
    # danh sách người dùng đang nói tới vẫn là danh sách cũ.
    order = []
    for m in reversed(history or []):
        if m.get("role") == "user":
            continue
        seen = set()
        for c in _LISTED_CODE_RE.findall(m.get("content") or ""):
            if c not in seen:
                seen.add(c); order.append(c)
        if len(order) >= 2:
            break
        order = []
    if len(order) < 2:
        return None
    m = _ORD_RE.search(q)
    if not m:
        return None
    w = re.sub(r"\s+", " ", m.group(1).strip().lower())
    if w.startswith("cuối"):
        idx = len(order)
    elif w.isdigit():
        idx = int(w)
    else:
        idx = _ORD_WORD.get(w) or _ORD_WORD.get(w.split()[0])
    if not idx or idx > len(order):
        return None
    return f"{order[idx - 1]} là gì"


def _switch_dept(q: str, history_: list[dict] | None) -> str | None:
    """"còn phòng QA thì sao" -> lặp lại câu hỏi cũ với phòng ban mới.

    Người dùng nêu phòng ban MỚI nhưng bỏ hẳn phần còn lại của câu hỏi.
    Mượn loại tài liệu và ý định (đếm hay liệt kê) của câu trước.
    """
    from .stats import COUNT_RE, DOC_NOUN_RE, TYPE_ALIAS, _find, _find_dept
    # Phải CÓ dấu hiệu hỏi nối. Thiếu phép kiểm tra này thì "phòng WH có
    # bao nhiêu tài liệu" — câu tự đứng một mình, hỏi TẤT CẢ tài liệu — bị
    # mượn mất loại "biểu mẫu" của câu trước và trả về 21 thay vì 37.
    if not _SWITCH_RE.search(q):
        return None
    # Câu đã tự nêu đối tượng ("… có bao nhiêu tài liệu") thì nó đủ ý rồi
    if COUNT_RE.search(q) and DOC_NOUN_RE.search(q):
        return None
    dept = _find_dept(q)
    if not dept or _find(q, TYPE_ALIAS):
        return None            # không nêu phòng mới, hoặc câu đã đủ ý

    # Mượn loại tài liệu từ lượt NGƯỜI DÙNG gần nhất còn nêu loại. Đổi
    # phạm vi liên tiếp ("còn IT thì sao" rồi "thế còn nhân sự") thì lượt
    # ngay trước cũng là câu rút gọn, không còn gì để mượn.
    kind = ref = None
    for m in reversed(history_ or []):
        if m.get("role") != "user":
            continue
        k = _find(m.get("content") or "", TYPE_ALIAS)
        if k:
            kind, ref = k, m["content"]
            break
    if not kind:
        return None
    verb = ("liệt kê" if re.search(r"\b(liệt\s*kê|danh\s*sách)\b", ref, re.I)
            else "có bao nhiêu")
    return f"{verb} {_KIND_WORD.get(kind, 'tài liệu')} phòng {dept}"


def _is_elliptical(q: str) -> bool:
    """Câu cụt = ngắn, có dấu hiệu hỏi nối, và không tự nêu phạm vi nào."""
    from .stats import CODE_RE, TYPE_ALIAS, _find, _find_dept
    q = (q or "").strip()
    if not q or len(q.split()) > 8:
        return False
    if not _ENUM_RE.search(q):
        return False
    # Tự nêu được phòng ban / loại / mã thì nó đứng một mình được rồi
    if CODE_RE.search(q) or _find_dept(q) or _find(q, TYPE_ALIAS):
        return False
    return True


def resolve(question: str, history: list[dict] | None) -> str | None:
    """Trả câu hỏi đã dựng lại, hoặc None nếu không phải câu nối tiếp.

    Dùng cho khâu ĐỊNH TUYẾN và TRUY HỒI. Câu hiển thị cho người dùng
    vẫn là câu họ gõ — ta chỉ đổi thứ đem đi tìm.
    """
    q = (question or "").strip()
    if not q or len(q.split()) > 10:
        return None
    prev = _last_user(history)
    if not prev:
        return None

    # Xét từ dạng CHẮC CHẮN nhất tới dạng mơ hồ nhất. "cái thứ hai" chỉ có
    # một nghĩa khi câu trước đã liệt kê; "còn phòng QA" chỉ có một nghĩa
    # khi câu trước có loại tài liệu để mượn. Hai dạng đó xét trước, còn
    # dạng "liệt kê ra" thì rộng hơn nên xét sau.
    got = _pick_ordinal(q, history)
    if got:
        return got
    got = _switch_dept(q, history)
    if got:
        return got

    if not _is_elliptical(question):
        return None

    from .stats import DEPT_ALIAS, TYPE_ALIAS, _find, _find_dept, _topic_terms_ordered

    dept = _find_dept(prev)
    kind = _find(prev, TYPE_ALIAS)
    from .stats import DEPT_NAME, TYPE_NAME
    _codes = {c.lower() for c in DEPT_NAME} | {k.lower() for k in TYPE_NAME}
    topic = [w for w in _topic_terms_ordered(prev)
             if w not in DEPT_ALIAS and w not in TYPE_ALIAS and w not in _codes]

    if dept or kind:
        # Câu trước là câu thống kê có phạm vi → câu này là "liệt kê ra".
        # Dùng MÃ phòng ("IT") chứ không phải tên đầy đủ ("Công nghệ thông
        # tin"): bộ lọc chủ đề loại bỏ bí danh theo từng từ, nên tên nhiều
        # chữ sẽ sót lại "nghệ thông tin" và bị hiểu nhầm thành chủ đề.
        parts = ["liệt kê", _KIND_WORD.get(kind, "tài liệu")]
        if dept:
            parts += ["phòng", dept]
        parts += topic
        return " ".join(parts)

    # Câu trước hỏi nội dung, không có phạm vi để đếm. Không bịa ra câu
    # thống kê; chỉ ghép chủ đề cũ vào để khâu truy hồi tìm đúng chỗ.
    if topic:
        return f"{question.strip()} {' '.join(topic)}"
    return None
