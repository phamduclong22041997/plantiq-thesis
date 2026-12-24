# -*- coding: utf-8 -*-
"""Trả lời câu hỏi THỐNG KÊ bằng truy vấn có cấu trúc trên sổ đăng ký ISO.

Lý do tồn tại: RAG truy hồi vài đoạn văn rồi để LLM tự đếm — không đáng tin.
Câu hỏi dạng "phòng QA có bao nhiêu tài liệu" phải trả lời bằng phép đếm
xác định trên sổ đăng ký, cho ra con số đúng và lặp lại được.
"""
from __future__ import annotations
import json, re, collections
from functools import lru_cache
from pathlib import Path

REG = Path(__file__).parent.parent / "evaluation" / "results" / "iso_register.json"

DEPT_NAME = {
    "QA": "Đảm bảo chất lượng", "MX": "Pha chế", "PD": "Sản xuất", "SM": "Tiếp thị & Bán hàng",
    "IT": "Công nghệ thông tin", "MR": "Đại diện lãnh đạo", "SC": "Chuỗi cung ứng",
    "EH": "Môi trường & An toàn", "HR": "Nhân sự", "GA": "Hành chính", "AC": "Kế toán",
    "FE": "Kỹ thuật", "WH": "Kho", "PC": "Kế hoạch SX", "IE": "Kỹ thuật công nghiệp", "BD": "Ban giám đốc",
}
TYPE_NAME = {"SP": "Quy trình (SOP)", "WI": "Hướng dẫn công việc", "FR": "Biểu mẫu",
             "SD": "Tài liệu kỹ thuật", "JD": "Mô tả công việc", "QM": "Sổ tay chất lượng",
             "SSOP": "SSOP"}
# từ khoá người dùng -> mã phòng
DEPT_ALIAS = {"chất lượng": "QA", "qa": "QA", "pha chế": "MX", "mx": "MX",
              "sản xuất": "PD", "pd": "PD", "bán hàng": "SM", "tiếp thị": "SM", "sm": "SM",
              "công nghệ thông tin": "IT", "it": "IT", "nhân sự": "HR", "kế toán": "AC",
              "kho": "WH", "môi trường": "EH", "an toàn": "EH", "cung ứng": "SC", "kỹ thuật": "FE"}
TYPE_ALIAS = {"quy trình": "SP", "sop": "SP", "hướng dẫn": "WI", "wi": "WI",
              "biểu mẫu": "FR", "form": "FR", "mô tả công việc": "JD",
              "sổ tay": "QM", "tài liệu kỹ thuật": "SD"}
# Từ chỉ LOẠI tài liệu. Dùng làm chốt chặn cho kết quả LLM: không có từ nào
# trong này thì câu hỏi đang nói tới tài liệu nói chung, không phải một loại.
_TYPE_WORD_RE = re.compile(
    r"\b(quy\s*trình|sop|hướng\s*dẫn|wi|biểu\s*mẫu|form|mô\s*tả\s*công\s*việc"
    r"|jd|sổ\s*tay|qm|tài\s*liệu\s*kỹ\s*thuật|sd|ssop|quy\s*phạm)\b", re.I)

COUNT_RE = re.compile(r"\b(bao nhiêu|mấy|tổng số|tổng cộng|số lượng|thống kê|liệt kê|danh sách)\b", re.I)
# Người dùng gõ mã rất tuỳ tiện: FR-HR-12, FR-HR12, FRHR12, "FR HR 12", fr_hr_12.
# Bắt linh hoạt rồi CHUẨN HOÁ về dạng chính tắc XX-YY-NN trước khi tra sổ đăng ký.
CODE_RE = re.compile(
    r"\b((?:QM|SP|WI|FR|SD|JD|SSOP)[\s._-]?[A-Z]{2,4}[\s._-]?\d{1,3})\b", re.I)
_SPLIT_RE = re.compile(r"^(QM|SP|WI|FR|SD|JD|SSOP)[\s._-]?([A-Z]{2,4})[\s._-]?(\d{1,3})$", re.I)


def normalize_code(raw: str) -> str | None:
    """FR-HR12 / FRHR12 / 'fr hr 12'  ->  FR-HR-12"""
    m = _SPLIT_RE.match((raw or "").strip())
    if not m:
        return None
    return f"{m.group(1).upper()}-{m.group(2).upper()}-{int(m.group(3)):02d}"


@lru_cache(maxsize=1)
def _reg() -> list[dict]:
    if not REG.exists():
        return []
    out = []
    for r in json.load(open(REG, encoding="utf-8")):
        m = re.match(r"([A-Z]+)-([A-Z]{2,3})-", r["code"])
        if m:
            out.append({**r, "kind": m.group(1), "dept": m.group(2)})
    return out


def _find(text: str, alias: dict) -> str | None:
    t = text.lower()
    for k in sorted(alias, key=len, reverse=True):
        if re.search(rf"\b{re.escape(k)}\b", t):
            return alias[k]
    return None


# Người dùng gõ dính loại tài liệu với phòng ban, không có số:
# "FRHR", "SP QA", "spqa". Trước đây rơi hết xuống RAG rồi bị từ chối,
# mà đây là câu ĐẾM — trả lời được tức thì từ sổ đăng ký.
_TYPE_DEPT_RE = re.compile(
    r"\b(QM|SP|WI|FR|SD|JD|SSOP)[\s._-]?([A-Z]{2})\b(?![\s._-]?\d)", re.I)


def _split_type_dept(text: str) -> tuple[str, str] | None:
    """Tách "FRHR" thành ("FR", "HR"), chỉ khi cả hai mã đều có thật."""
    for m in _TYPE_DEPT_RE.finditer(text or ""):
        kind, dept = m.group(1).upper(), m.group(2).upper()
        if kind in TYPE_NAME and dept in DEPT_NAME:
            return kind, dept
    return None


def _find_dept(text: str) -> str | None:
    """Nhận phòng ban qua tên gọi HOẶC mã phòng.

    DEPT_ALIAS chỉ chứa vài mã ("qa", "it", "pd"), thiếu "hr", "ac",
    "wh"… nên "phòng HR có bao nhiêu quy trình" không nhận ra phòng nào,
    rồi "hr" rơi xuống bộ lọc chủ đề và thành "không có tài liệu nào tên
    liên quan tới hr".

    Không nhét thẳng mọi mã vào DEPT_ALIAS: mã hai chữ cái dễ đụng từ
    thường ("ga" trong "áp suất ga", "bd", "sc"). Chỉ nhận mã khi nó đi
    sau từ chỉ phòng ban, hoặc khi người dùng VIẾT HOA nó — hai dấu hiệu
    cho thấy họ đang gọi tên phòng chứ không nói một từ bình thường.
    """
    got = _find(text, DEPT_ALIAS)
    if got:
        return got
    td = _split_type_dept(text)
    if td:
        return td[1]
    t = text or ""
    m = re.search(r"\b(?:phòng|bộ\s*phận|bên|của)\s+([A-Za-z]{2,3})\b", t, re.I)
    if m and m.group(1).upper() in DEPT_NAME:
        return m.group(1).upper()
    for m in re.finditer(r"\b([A-Z]{2,3})\b", t):   # giữ nguyên chữ hoa
        if m.group(1) in DEPT_NAME:
            return m.group(1)
    return None


# Danh từ chỉ ĐỐI TƯỢNG của sổ đăng ký. Bắt buộc phải có, nếu không thì
# "bao nhiêu độ C", "bao nhiêu khuẩn lạc" sẽ bị nhận nhầm là câu thống kê.
DOC_NOUN_RE = re.compile(
    r"\b(tài liệu|văn bản|quy trình|sop|biểu mẫu|form|hướng dẫn công việc|"
    r"hướng dẫn|mô tả công việc|sổ tay|phòng ban|bộ phận|iso|"
    # Tiếng Anh. Giao diện phục vụ người đọc cả hai thứ tiếng, nhưng toàn bộ
    # đường tra sổ đăng ký trước đây chỉ nhận tiếng Việt, nên câu hỏi tiếng
    # Anh rơi xuống RAG và bị đoán sai — đúng lỗi QA báo khi test.
    r"document|procedure|work instruction|record|manual|department|"
    r"specification|guideline|register)\b", re.I)


# Câu hỏi ĐỊNH DANH: muốn biết tài liệu nào, mã số bao nhiêu
ASK_IDENTITY_RE = re.compile(
    r"(là tài liệu (nào|gì)|là (quy trình|biểu mẫu|hướng dẫn|sổ tay) (nào|gì)|"
    r"mã (số )?(là )?(gì|bao nhiêu|nào)|tên tài liệu|ghi vào (biểu mẫu|form) nào|"
    r"theo (tài liệu|quy trình|biểu mẫu) nào|tài liệu nào|"
    # Tiếng Anh: "what is the document code for X", "code of X", "which document".
    r"document\s+(code|number|no\.?)|"
    r"(what|which)\s+(is\s+the\s+)?(code|document|procedure|form)\b|"
    r"code\s+(for|of)\s)", re.I)

# Câu hỏi TỒN TẠI: "có tài liệu nào về X không", "quy trình nào nói về X".
# Người hỏi muốn biết CÓ hay KHÔNG và là những tài liệu nào — không phải
# muốn đọc nội dung bên trong. Trước đây rơi xuống RAG: nó đi tìm nội
# dung, không thấy đoạn nào nói thẳng, rồi từ chối — trong khi sổ đăng ký
# có sẵn câu trả lời.
ASK_EXISTS_RE = re.compile(
    r"(có\s+(tài liệu|quy trình|biểu mẫu|hướng dẫn|sop|wi|form|văn bản)\s*(nào|gì)"
    r"|(tài liệu|quy trình|biểu mẫu|hướng dẫn|văn bản)\s+nào\s+(nói về|liên quan|về|đề cập)"
    r"|tìm\s+(tài liệu|quy trình|biểu mẫu|hướng dẫn)\s+(nào|về))", re.I)

# Câu hỏi NỘI DUNG: muốn biết bên trong nói gì — phải đi qua RAG, không tra sổ
ASK_CONTENT_RE = re.compile(
    r"(quy định (gì|như thế nào|ra sao)|gồm (những )?(bước|gì)|"
    # "có mấy bước", "bao nhiêu bước", "gồm mấy công đoạn" là hỏi NỘI DUNG
    # của một quy trình, không phải đếm số tài liệu trong sổ đăng ký.
    r"(mấy|bao nhiêu)\s*(bước|công đoạn|giai đoạn|thao tác|lần|phút|giờ)|"
    r"thực hiện (thế nào|ra sao|như thế nào)|làm (thế nào|sao|gì)|"
    r"bao nhiêu (độ|phút|giờ|ngày|lần|%|phần trăm)|"
    r"trách nhiệm (của ai|gì)|ai (chịu trách nhiệm|phê duyệt|thực hiện)|"
    r"các bước|trình tự|nội dung (gì|của)|yêu cầu (gì|như thế nào)|"
    # Tiếng Anh. Phải liệt kê ở ĐÂY, vì ASK_CONTENT_RE được kiểm trước đường
    # tra sổ: thiếu nó thì "what are the steps" sẽ bị nhận nhầm là hỏi định
    # danh (có chữ "what" + "procedure") và trả về một mã tài liệu.
    r"what\s+(are|is)\s+the\s+(steps|procedure\s+for|requirement|temperature|limit)|"
    r"how\s+(do|to|often|long|many\s+(steps|minutes|hours|days))|"
    r"who\s+(approves?|is\s+responsible|performs?|signs?)|"
    r"when\s+(do|should|must)\b)", re.I)


def is_stats_question(q: str) -> bool:
    """Câu thống kê = (có từ đếm/liệt kê) VÀ (nhắc tới đối tượng tài liệu),
    hoặc nhắc trực tiếp một mã tài liệu."""
    reg = _reg()
    if not reg:
        return False
    q = q or ""

    # Kiểm tra ĐẦU TIÊN: câu hỏi về NỘI DUNG luôn đi qua RAG, kể cả khi nó có
    # nhắc mã tài liệu hay từ đếm. "SP-QA-05 gồm mấy bước" hỏi bên trong tài
    # liệu, không phải đếm tài liệu trong sổ. Đặt phép kiểm tra này sau các
    # phép khác thì nó không bao giờ chạy tới — đúng lỗi vừa gặp: hỏi quy
    # trình có mấy bước lại nhận được "toàn nhà máy có 105 quy trình".
    if ASK_CAPABILITY_RE.search(q):
        return True
    if ASK_CONTENT_RE.search(q):
        return False

    # Hơn nhất / ít nhất: hỏi về CẤU TRÚC sổ đăng ký, không phải nội dung tài
    # liệu — phải tra sổ. Không nhận ở đây thì câu rơi xuống RAG và trả lời
    # "Tài liệu không nêu rõ điều này", dù con số đếm được chính xác.
    if SUPERLATIVE_RE.search(q):
        return True
    if CODE_RE.search(q):
        return True
    # Mã gõ sai phần loại ("FH-HR12"): CODE_RE đòi tiền tố hợp lệ nên
    # không khớp, và câu rơi xuống RAG rồi bị từ chối. Bộ nhận mã sửa
    # được, nhưng chỉ khi phòng ban và số khớp tuyệt đối và không mơ hồ.
    if re.search(r"\b[A-Z]{2,4}[\s._-]?[A-Z]{2,4}[\s._-]?\d{1,3}\b", q, re.I):
        from .code_resolver import tier2b_wrong_prefix
        if tier2b_wrong_prefix(q):
            return True
    if PREFIX_RE.search(q) and re.search(r"\b(là gì|nghĩa là|viết tắt|ký hiệu|ý nghĩa)\b", q, re.I):
        return True
    if ASK_EXISTS_RE.search(q):
        return True
    if COUNT_RE.search(q) and DOC_NOUN_RE.search(q):
        return True
    # "Có bao nhiêu FRHR" — mã loại+phòng gõ dính cũng là cách gọi tài
    # liệu, dù không có danh từ "biểu mẫu" hay "quy trình" nào.
    if COUNT_RE.search(q) and _split_type_dept(q):
        return True
    # Hỏi mô tả, không có mã. Phải phân biệt hai loại câu nghe rất giống nhau:
    #   ĐỊNH DANH: "sổ tay chất lượng là tài liệu nào?"   -> tra sổ đăng ký
    #   NỘI DUNG : "quy trình X quy định gì về trách nhiệm?" -> phải đi qua RAG
    # Chỉ dựa vào độ khớp tên là không đủ: sau khi sổ đăng ký có đủ 100% tên
    # thật, bộ khớp tên bắt đầu cướp cả câu hỏi nội dung.
    if ASK_IDENTITY_RE.search(q) and DOC_NOUN_RE.search(q):
        from .code_resolver import tier3_by_name
        if tier3_by_name(q, cutoff=0.70):
            return True
    return False


# Hỏi về chính HỆ THỐNG MÃ HOÁ tài liệu ("FR là gì?", "quy trình ISO SP là gì")
# — không phải hỏi một tài liệu cụ thể. Người dùng nhà máy hay nói kiểu này.
PREFIX_RE = re.compile(
    r"\b(QM|SP|WI|FR|SD|JD|SSOP)\b(?!\s*[-._]?\s*[A-Z]{2,4}\s*[-._]?\s*\d)", re.I)
PREFIX_DESC = {
    "QM": "Sổ tay (Manual) — tài liệu cấp cao nhất, mô tả toàn bộ hệ thống quản lý",
    "SP": "Quy trình (Standard Procedure) — mô tả trình tự thực hiện một hoạt động",
    "WI": "Hướng dẫn công việc (Work Instruction) — chỉ dẫn chi tiết từng thao tác",
    "FR": "Biểu mẫu (Form) — mẫu để ghi chép, tạo ra hồ sơ khi điền vào",
    "SD": "Tài liệu hỗ trợ (Supporting Document) — tiêu chuẩn, bảng tra kèm theo",
    "JD": "Mô tả công việc (Job Description) — trách nhiệm của một vị trí",
    "SSOP": "Quy phạm vệ sinh (Sanitation SOP) — thủ tục vệ sinh chuẩn",
}


# Hỏi về CHÍNH HỆ THỐNG: "bạn làm được gì", "hỏi gì được". Đây là câu
# đầu tiên người dùng mới gõ, và trước đây nó rơi xuống RAG rồi bị từ
# chối — ấn tượng đầu tiên là một lời từ chối.
ASK_CAPABILITY_RE = re.compile(
    r"(bạn|hệ thống|plantiq|mày|em)\s*(có\s*thể\s*)?"
    r"(làm|xử\s*lý|trả\s*lời|giúp|hỗ\s*trợ|biết)\s*(được\s*)?(gì|những\s*gì|ntn|thế\s*nào)"
    r"|(hỏi|tra)\s*(được\s*)?(gì|những\s*gì|như\s*thế\s*nào)"
    r"|(dùng|sử\s*dụng)\s*(như\s*thế\s*nào|thế\s*nào|ra\s*sao)", re.I)


def _answer_capability(reg: list) -> str:
    """Nói hệ thống trả lời được gì, bằng số liệu THẬT của sổ đăng ký.

    Không viết sẵn một đoạn giới thiệu: kho thay đổi theo từng lần nạp,
    đoạn viết sẵn sẽ sai dần mà không ai biết.
    """
    by_kind = collections.Counter(r["kind"] for r in reg)
    by_dept = collections.Counter(r["dept"] for r in reg)
    kinds = ", ".join(f"{TYPE_NAME.get(k, k)}: {n}"
                      for k, n in by_kind.most_common())
    return (
        f"Tôi tra cứu trên sổ đăng ký ISO của nhà máy — hiện có {len(reg)} tài liệu "
        f"kiểm soát thuộc {len(by_dept)} phòng ban.\n"
        f"Theo loại — {kinds}.\n\n"
        "Tôi trả lời được bốn kiểu câu hỏi:\n"
        "  • Tra mã tài liệu — \"FR-HR12 là gì\", \"SP-QA-05 là quy trình gì\"\n"
        "  • Đếm và liệt kê — \"phòng QA có bao nhiêu quy trình\", \"liệt kê quy trình phòng IT\"\n"
        "  • Tìm theo chủ đề — \"có tài liệu nào về vệ sinh không\"\n"
        "  • Hỏi nội dung — \"khi phát hiện sản phẩm lỗi thì báo cho ai\"\n\n"
        "Ba kiểu đầu trả lời dưới một giây vì tra thẳng sổ đăng ký. Kiểu thứ tư "
        "phải đọc tài liệu nên lâu hơn, và luôn kèm mã tài liệu nguồn.\n"
        "Tôi chỉ trả lời trong phạm vi tài liệu đã nạp; ngoài phạm vi thì tôi nói không biết."
    )


def _answer_prefix(q: str, reg: list) -> str | None:
    """Giải thích ký hiệu loại tài liệu, kèm số lượng thực tế trong sổ đăng ký."""
    if not re.search(r"\b(là gì|nghĩa là|viết tắt|ký hiệu|ý nghĩa)\b", q, re.I):
        return None
    m = PREFIX_RE.search(q)
    if not m:
        return None
    pre = m.group(1).upper()
    rows = [r for r in reg if r["kind"] == pre]
    if not rows:
        return None
    depts = sorted({r["dept"] for r in rows})
    ex = ", ".join(r["code"] for r in rows[:3])
    return (f"{pre} là ký hiệu loại tài liệu trong hệ thống ISO của nhà máy: "
            f"{PREFIX_DESC.get(pre, pre)}.\n"
            f"Hiện có {len(rows)} tài liệu loại {pre} thuộc {len(depts)} phòng ban "
            f"(ví dụ: {ex}).\n"
            f"Mã đầy đủ có dạng {pre}-<phòng ban>-<số thứ tự>. "
            f"Bạn muốn xem tài liệu {pre} nào cụ thể?")


# Từ bỏ đi khi tách CHỦ ĐỀ khỏi câu hỏi đếm
_TOPIC_STOP = {
    "có", "bao", "nhiêu", "mấy", "là", "gì", "của", "các", "những", "về",
    "trong", "cho", "và", "với", "thì", "nào", "liệt", "kê", "danh", "sách",
    "tất", "cả", "toàn", "nhà", "máy", "phòng", "ban", "bộ", "phận", "hệ",
    "thống", "iso", "tài", "liệu", "văn", "bản", "quy", "trình", "biểu",
    "mẫu", "hướng", "dẫn", "sổ", "tay", "sop", "wi", "form", "bộ", "công",
    "ty", "hiện", "nay", "đang", "được", "này", "đó", "ở", "tại",
    # Từ NỐI. Thiếu chúng thì "có bao nhiêu quy trình liên quan đến IT" đi tìm
    # tài liệu tên chứa "liên quan đến" — tất nhiên không có cái nào.
    "liên", "quan", "đến", "tới", "thuộc", "dành", "phục", "vụ", "nào",
    "gồm", "bao", "chứa", "ứng", "dụng", "sử", "dùng", "mà", "do", "bởi",
    "vậy", "ạ", "nhỉ", "không", "ko", "hay", "hoặc", "và", "cùng",
    # Động từ của câu hỏi tồn tại: "tài liệu nào NÓI VỀ chiết rót"
    "nói", "đề", "cập", "tìm", "xem", "biết", "vào", "ra", "lên", "xuống",
}


def _topic_terms_ordered(q: str) -> list[str]:
    """Như _topic_terms nhưng GIỮ thứ tự từ, để in ra đọc tự nhiên
    ("chiết rót" chứ không phải "rót chiết")."""
    seen, out = set(), []
    for w in re.findall(r"[0-9a-zA-ZÀ-ỹ]+", (q or "").lower()):
        if w not in _TOPIC_STOP and len(w) >= 2 and w not in seen:
            seen.add(w); out.append(w)
    return out


def _topic_terms(q: str) -> set[str]:
    """Phần CHỦ ĐỀ của câu hỏi đếm: bỏ từ đếm, từ chỉ loại tài liệu, từ chỉ
    phòng ban. Còn lại là nội dung người hỏi quan tâm (vd "chiết rót")."""
    words = re.findall(r"[0-9a-zA-ZÀ-ỹ]+", (q or "").lower())
    return {w for w in words if w not in _TOPIC_STOP and len(w) >= 2}


def _by_topic_relaxed(rows: list[dict], terms_ordered: list[str]) -> tuple[list, list]:
    """Tìm theo chủ đề, nới dần khi đòi đủ từ thì không ra gì.

    Đòi ĐỦ từ là đúng cho câu ĐẾM — con số phải chặt. Nhưng với câu hỏi
    TỒN TẠI thì quá chặt: hỏi "có quy trình nào về bỏ thùng vào máy đóng
    thùng không" sẽ không khớp gì, dù sổ đăng ký có 5 tài liệu về đóng
    thùng. Người hỏi muốn biết CÓ hay KHÔNG, không đòi khớp từng chữ.

    Nới bằng cách bỏ dần từ NGẮN NHẤT — từ dài thường mang nghĩa riêng
    của ngành ("thùng", "chiết"), từ ngắn thường là từ chung. Dừng ở hai
    từ: nới tới một từ thì "máy" trả về hàng trăm tài liệu, vô dụng.

    Trả kèm danh sách từ ĐÃ DÙNG, để câu trả lời nói rõ nó tìm theo gì —
    người đọc biết vì sao ra kết quả đó.
    """
    terms = [t for t in terms_ordered if t]
    while terms:
        got = _by_topic(rows, set(terms))
        if got:
            return got, terms
        if len(terms) <= 2:
            break
        terms = sorted(terms, key=len, reverse=True)[:len(terms) - 1]
        terms = [t for t in terms_ordered if t in terms]
    return [], terms


def _by_topic(rows: list[dict], terms: set[str]) -> list[dict]:
    """Lọc theo chủ đề: tên tài liệu phải chứa ĐỦ các từ chủ đề.

    Dùng "đủ" chứ không phải "có một trong số": hỏi "chiết rót" mà trả về cả
    tài liệu chỉ chứa chữ "rót" thì người dùng không tin được con số.
    """
    if not terms:
        return rows
    out = []
    for r in rows:
        nm = _strip_accents_keep(r.get("name") or "")
        if all(_strip_accents_keep(t) in nm for t in terms):
            out.append(r)
    return out


def _strip_accents_keep(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


# ── Ý hỏi hẹp: hơn nhất / phiên bản / ngày ban hành ───────────────────────
# Trước đây ba loại câu này đều rơi vào thẻ mô tả chung ("X là Quy trình của
# phòng Y"), tức trả lời đúng tài liệu nhưng SAI Ý HỎI. Người đọc tưởng hệ
# thống không có dữ liệu, trong khi hai loại đầu tra được chính xác.
SUPERLATIVE_RE = re.compile(
    r"(phòng|bộ\s*phận|loại|nhóm)\s*(ban\s*)?(nào|gì)\b.{0,40}?"
    r"(nhiều|lớn|cao|ít|nhỏ|thấp)\s*nhất"
    r"|(nhiều|ít)\s*(tài\s*liệu|quy\s*trình|biểu\s*mẫu)?\s*nhất"
    r"|which\s+(department|dept)\s+has\s+the\s+(most|fewest)", re.I)

ASK_VERSION_RE = re.compile(
    r"(lần\s*ban\s*hành|phiên\s*bản|version|revision|bản\s*(mới\s*nhất|hiện\s*hành))", re.I)

ASK_DATE_RE = re.compile(
    r"(ban\s*hành|hiệu\s*lực|áp\s*dụng|ký)\s*(từ\s*)?(ngày|năm|khi\s*nào|lúc\s*nào)"
    r"|(ngày|năm)\s*(ban\s*hành|hiệu\s*lực)"
    r"|when\s+was\s+.{0,30}\s+(issued|effective)", re.I)


def _answer_superlative(q: str, reg: list) -> str | None:
    """Phòng nào / loại nào có nhiều (ít) tài liệu nhất.

    Ba thứ phải đọc riêng, không gộp:
      - chiều so sánh: nhiều nhất hay ít nhất ("ít TÀI LIỆU nhất" có chữ đệm
        ở giữa nên không bắt bằng một cụm liền);
      - nhóm theo gì: phòng ban hay loại tài liệu;
      - có lọc theo loại không ("phòng nào nhiều QUY TRÌNH nhất" phải đếm
        riêng quy trình, không đếm cả 1.107 tài liệu).
    """
    if not SUPERLATIVE_RE.search(q):
        return None
    import collections
    least = bool(re.search(r"\b(ít|thấp|nhỏ|fewest|least)\b", q, re.I))
    by_type = bool(re.search(r"\b(loại|nhóm|kind|type)\b", q, re.I))
    kind = None if by_type else _find(q, TYPE_ALIAS)

    rows_src = [r for r in reg if (kind is None or r.get("kind") == kind)]
    if not rows_src:
        return None
    field = "kind" if by_type else "dept"
    names = TYPE_NAME if by_type else DEPT_NAME
    cnt = collections.Counter(r[field] for r in rows_src if r.get(field))
    if not cnt:
        return None
    rows = sorted(cnt.items(), key=lambda x: (x[1], x[0]), reverse=not least)
    top, n = rows[0]
    what = TYPE_NAME.get(kind, kind) if kind else "tài liệu kiểm soát"
    label = "Loại tài liệu" if by_type else "Phòng"
    word = "ÍT nhất" if least else "NHIỀU nhất"
    rest = ", ".join(f"{names.get(k, k)}: {v}" for k, v in rows[1:6])
    return (f"{label} có {word} {what} là {names.get(top, top)} ({top}) "
            f"với {n}, trên tổng {len(rows_src)} {what} trong sổ đăng ký ISO.\n"
            f"Tiếp theo — {rest}.")


def _answer_version(code: str, hit: dict) -> str:
    v = (hit.get("ver") or "").strip()
    nm = f' — "{hit["name"]}"' if hit.get("name") else ""
    if v:
        return (f"{code}{nm} đang ở lần ban hành {v} theo sổ đăng ký ISO. "
                f"Đây là bản hiệu lực; các bản cũ hơn đã được loại khỏi hệ thống.")
    return (f"{code}{nm} không ghi lần ban hành trong sổ đăng ký ISO. "
            f"Xin tra bản gốc để biết phiên bản hiện hành.")


def _answer_date(code: str, hit: dict) -> str:
    """Sổ đăng ký KHÔNG lưu ngày ban hành — nói thẳng thay vì trả thẻ chung.

    Ngày nằm trong khối tiêu đề của chính tài liệu, khâu nạp có bóc ra nhưng
    chưa lưu vào metadata của đoạn. Trả lời sai ý hỏi còn tệ hơn nói không có.
    """
    nm = f' — "{hit["name"]}"' if hit.get("name") else ""
    v = (hit.get("ver") or "").strip()
    ver = f" Lần ban hành hiện hành là {v}." if v else ""
    return (f"Sổ đăng ký ISO không lưu ngày ban hành, nên hệ thống không trả lời "
            f"được câu hỏi về thời gian của {code}{nm}.{ver} "
            f"Ngày ban hành nằm ở khối tiêu đề của bản gốc, xin mở tài liệu để xem.")


def answer(q: str) -> str | None:
    """Trả lời xác định từ sổ đăng ký; None nếu không phải câu thống kê."""
    reg = _reg()
    if not reg or not is_stats_question(q):
        return None

    if ASK_CAPABILITY_RE.search(q):
        return _answer_capability(reg)

    a = _answer_prefix(q, reg)
    if a:
        return a

    sup = _answer_superlative(q, reg)
    if sup:
        return sup

    # 1) Tra cứu theo MÃ cụ thể — qua bộ nhận diện xếp tầng
    from .code_resolver import resolve
    res = resolve(q)
    if res["tier"] == "absent":
        return (f"Không tồn tại tài liệu có mã {res['parsed']} trong sổ đăng ký ISO. "
                f"Vui lòng kiểm tra lại mã.")
    if res["code"]:
        code = res["code"]
        hit = next((r for r in reg if r["code"] == code), None)
        if not hit:
            return f"Không tồn tại tài liệu có mã {code} trong sổ đăng ký ISO."
        # Khớp gần/khớp tên thì phải nói rõ là hệ thống đã suy luận, không im lặng
        note = ""
        if res["tier"] == "fuzzy":
            note = f"\n(Hiểu mã bạn gõ là {code}; nếu không đúng xin gõ lại.)"
        elif res["tier"] == "name":
            note = f"\n(Suy ra từ mô tả, độ khớp {res['confidence']:.0%}.)"
        # Ý hỏi hẹp phải trả lời đúng ý, không trả thẻ mô tả chung.
        if ASK_DATE_RE.search(q):
            return _answer_date(code, hit) + note
        if ASK_VERSION_RE.search(q):
            return _answer_version(code, hit) + note
        d = DEPT_NAME.get(hit["dept"], hit["dept"]); t = TYPE_NAME.get(hit["kind"], hit["kind"])
        nm = f' — "{hit["name"]}"' if hit.get("name") else ""
        ver = f", lần ban hành {hit['ver']}" if hit.get("ver") else ""
        return f"{code} là {t} của phòng {d} ({hit['dept']}){nm}{ver}.{note}"

    dept = _find_dept(q)
    kind = _find(q, TYPE_ALIAS)
    if kind is None:
        td = _split_type_dept(q)
        if td:
            kind = td[0]

    # Quy tắc cứng đã xác định ĐÂY LÀ câu thống kê (hàm gọi tới đây nghĩa là
    # vậy) nhưng không bóc được phòng ban lẫn loại tài liệu → nhờ LLM bóc.
    # Chỉ gọi trong trường hợp này nên câu hỏi thường vẫn tức thì; và vì quy
    # tắc cứng đã quyết định đường đi, LLM không thể biến câu hỏi nội dung
    # thành câu đếm.
    _llm_topic = None
    # Câu hỏi đã nói rõ phạm vi là TOÀN BỘ thì không có gì để bóc — gọi LLM
    # chỉ tốn vài giây mà kết quả vẫn là con số tổng.
    _global = re.search(r"\b(nhà\s*máy|toàn\s*(bộ|nhà\s*máy)|tất\s*cả|hệ\s*thống"
                        r"|công\s*ty|tổng\s*(cộng|số))\b", q, re.I)
    if dept is None and kind is None and not _global:
        try:
            from .query_parse import parse as _parse
            got = _parse(q)
            if got:
                dept = got["dept"] or dept
                # CHỈ nhận loại tài liệu nếu câu hỏi thật sự nhắc tới một
                # loại. "nhà máy có bao nhiêu tài liệu" hỏi TỔNG, nhưng LLM
                # đoán thành "tài liệu kỹ thuật" (SD) và trả về 80 thay vì
                # 1.107 — con số sai mà nghe vẫn hợp lý.
                if got["kind"] and _TYPE_WORD_RE.search(q):
                    kind = got["kind"]
                _llm_topic = got["topic"]
        except Exception:
            pass
    rows = [r for r in reg
            if (dept is None or r["dept"] == dept) and (kind is None or r["kind"] == kind)]

    # Lọc theo CHỦ ĐỀ. Thiếu bước này thì "có bao nhiêu quy trình về chiết rót"
    # trả về số quy trình của TOÀN nhà máy — đúng kiểu con số nghe hợp lý mà
    # trả lời sai câu hỏi.
    # Giữ thứ tự từ như người dùng gõ, để câu trả lời đọc tự nhiên
    topic_list = _topic_terms_ordered(_llm_topic or q)
    # Trừ cả MÃ phòng/loại viết thường ("hr", "sp"): chúng là phạm vi, không
    # phải chủ đề. Sót lại thì thành "không có tài liệu nào tên liên quan
    # tới hr" — câu trả lời sai cho một câu hỏi hoàn toàn hợp lệ.
    _codes = {c.lower() for c in DEPT_NAME} | {k.lower() for k in TYPE_NAME}
    # Mã gõ dính ("frhr") đã được bóc thành loại + phòng ở trên; để nó
    # sót lại thì nó thành CHỦ ĐỀ và câu đếm trả về "không tìm thấy tài
    # liệu nào tên liên quan tới frhr".
    _codes |= {m.group(0).lower().replace(" ", "")
               for m in _TYPE_DEPT_RE.finditer(q)}
    _codes |= {w.lower() for m in _TYPE_DEPT_RE.finditer(q) for w in m.groups()}
    topic = set(topic_list) - set(DEPT_ALIAS) - set(TYPE_ALIAS) - _codes
    topic_txt = " ".join(w for w in topic_list if w in topic)
    scoped_by_topic = False

    if topic:
        scoped = _by_topic(rows, topic)
        # Câu hỏi TỒN TẠI đi tiếp xuống nhánh liệt kê, nơi có bộ nới dần.
        # Trả về sớm ở đây thì bộ nới không bao giờ chạy tới.
        if not scoped and ASK_EXISTS_RE.search(q):
            rows = []
        elif not scoped:
            # Không có tài liệu ĐÚNG LOẠI về chủ đề này. Nói "không tìm thấy"
            # là đúng kỹ thuật nhưng vô dụng: người hỏi "quy trình" theo nghĩa
            # thông thường, không theo mã loại. Tìm rộng ra rồi nói thứ CÓ.
            wider = _by_topic([r for r in reg
                               if dept is None or r["dept"] == dept], topic)
            if wider:
                by = collections.Counter(r["kind"] for r in wider)
                detail = ", ".join(f"{TYPE_NAME.get(k, k)}: {n}"
                                   for k, n in by.most_common())
                head = "\n".join(f"  • {r['code']} — {(r.get('name') or '')[:70]}"
                                 for r in wider[:8])
                more = (f"\n  … và {len(wider)-8} tài liệu khác."
                        if len(wider) > 8 else "")
                what = TYPE_NAME.get(kind, kind) if kind else "tài liệu"
                return (f"Không có {what} nào tên liên quan tới \"{topic_txt}\". "
                        f"Nhưng có {len(wider)} tài liệu khác về chủ đề này — "
                        f"{detail}:\n{head}{more}")
            # KHÔNG quay về đếm toàn cục. Chủ đề ở đây là từ có nghĩa (từ nối
            # đã bị loại từ trước), nên không khớp nghĩa là thật sự không có —
            # trả về con số toàn nhà máy sẽ là câu trả lời sai cho câu hỏi hẹp.
            return (f"Không tìm thấy tài liệu nào có tên liên quan tới "
                    f"\"{topic_txt}\" trong sổ đăng ký ISO. "
                    f"Thử từ khoá khác, hoặc hỏi theo mã tài liệu.")
        else:
            rows = scoped
            scoped_by_topic = True

    # 2) Liệt kê
    if re.search(r"\b(liệt kê|danh sách)\b", q, re.I) or ASK_EXISTS_RE.search(q):
        used = None
        # Câu hỏi TỒN TẠI: nếu đòi đủ từ mà không ra gì thì nới dần, rồi
        # nói rõ đã tìm theo từ nào — người đọc biết vì sao ra kết quả đó,
        # và biết phải đổi từ khoá nếu chưa đúng ý.
        if not rows and ASK_EXISTS_RE.search(q) and topic:
            base = [r for r in reg
                    if (dept is None or r["dept"] == dept)
                    and (kind is None or r["kind"] == kind)]
            rows, used = _by_topic_relaxed(base, topic_list)
            # Vẫn không ra: có thể chủ đề đúng nhưng LOẠI sai. Hỏi "có quy
            # trình nào về đóng thùng" mà tài liệu về đóng thùng toàn là
            # biểu mẫu và mô tả công việc thì trả lời "không có" là đúng
            # kỹ thuật nhưng vô dụng — người hỏi muốn biết có gì về chủ đề
            # đó, loại gì tính sau.
            if not rows and kind is not None:
                wider = [r for r in reg if dept is None or r["dept"] == dept]
                rows, used = _by_topic_relaxed(wider, topic_list)
                if rows:
                    kind = None
        if not rows:
            return ("Không tìm thấy tài liệu nào có tên liên quan tới "
                    f"\"{topic_txt}\" trong sổ đăng ký ISO. "
                    "Thử từ khoá khác, hoặc hỏi theo mã tài liệu."
                    if topic_txt else
                    "Không có tài liệu nào khớp tiêu chí trong sổ đăng ký.")
        head = rows[:25]
        lines = "\n".join(f"  • {r['code']} — {r.get('name') or ''}".rstrip() for r in head)
        more = f"\n  … và {len(rows)-len(head)} tài liệu khác." if len(rows) > len(head) else ""
        what = f"{TYPE_NAME.get(kind, 'tài liệu')}" + (f" của phòng {DEPT_NAME.get(dept, dept)}" if dept else "")
        note = ""
        if used and len(used) < len(topic_list):
            note = (f"\n(Không có tài liệu nào khớp đủ \"{topic_txt}\"; "
                    f"đây là kết quả tìm theo \"{' '.join(used)}\".)")
        return f"Có {len(rows)} {what} trong sổ đăng ký ISO:\n{lines}{more}{note}"

    # 3) Đếm
    if dept and kind:
        return (f"Phòng {DEPT_NAME.get(dept, dept)} ({dept}) có {len(rows)} "
                f"{TYPE_NAME.get(kind, kind)} trong sổ đăng ký ISO.")
    if dept:
        by = collections.Counter(r["kind"] for r in rows)
        detail = ", ".join(f"{TYPE_NAME.get(k, k)}: {n}" for k, n in by.most_common())
        return (f"Phòng {DEPT_NAME.get(dept, dept)} ({dept}) có tổng cộng {len(rows)} "
                f"tài liệu kiểm soát. Chi tiết — {detail}.")
    if kind:
        by = collections.Counter(r["dept"] for r in rows)
        top = ", ".join(f"{DEPT_NAME.get(d, d)}: {n}" for d, n in by.most_common(6))
        # Nêu rõ chủ đề, nếu không con số nghe như của TOÀN nhà máy
        scope = f" có tên liên quan tới \"{topic_txt}\"" if scoped_by_topic else ""
        head = "Có" if scoped_by_topic else "Toàn nhà máy có"
        return (f"{head} {len(rows)} {TYPE_NAME.get(kind, kind)}{scope}. "
                f"Nhiều nhất — {top}.")
    by = collections.Counter(r["dept"] for r in reg)
    top = ", ".join(f"{d}: {n}" for d, n in by.most_common(6))
    return (f"Hệ thống ISO của nhà máy có tổng cộng {len(reg)} tài liệu kiểm soát "
            f"thuộc {len(by)} phòng ban. Nhiều nhất — {top}.")
