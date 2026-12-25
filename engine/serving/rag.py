"""Orchestration RAG: retrieve -> rerank -> prompt -> generate (grounded + trích dẫn).

Nguyên tắc: chỉ trả lời dựa trên ngữ cảnh; từ chối khi không đủ căn cứ (chống ảo giác).
"""
from __future__ import annotations

import re

from dataclasses import dataclass
from pathlib import Path

from config import settings
from prompts import load_prompt
from retrieval.hybrid import hybrid_search
from retrieval.rerank import rerank
from serving import llm

# Cờ chế độ đổi được lúc chạy (khởi tạo từ config; toggle qua API /mode)
_STRICT = settings.strict_mode
PROMPT = load_prompt("answer_template")


def set_strict(value: bool) -> None:
    global _STRICT
    _STRICT = bool(value)


def get_strict() -> bool:
    return _STRICT


def _system() -> str:
    """Chọn system prompt theo chế độ hiện tại (strict = chỉ tài liệu | open = mở)."""
    return load_prompt("rag_system_strict" if _STRICT else "rag_system_open")


REFUSAL_MSG = "Không tìm thấy thông tin trong tài liệu."


@dataclass
class Answer:
    text: str
    sources: list[dict]


def _relevance(question: str, departments: list[str] | None) -> float:
    """Độ liên quan cao nhất (dense cosine) của câu hỏi với kho — dùng cho relevance gating."""
    from indexing.embeddings import embed_query
    from indexing.vectorstore import query as dense_query
    where = None
    if departments is not None:
        allowed = set(departments) | {"", "ALL"}
        conds = [{"department": d} for d in allowed]
        where = conds[0] if len(conds) == 1 else {"$or": conds}
    hits = dense_query(embed_query(question), 3, where=where)
    return max((h.get("score", 0.0) for h in hits), default=0.0)


def _entity_refusal(question: str) -> str | None:
    """Chặn câu hỏi nhắc tới mã KHÔNG tồn tại (tài liệu, thiết bị, bồn chứa).

    Đây là cổng XÁC ĐỊNH, không phải so độ tương đồng. Lý do: đo trên index
    5.037 chunk cho thấy câu hỏi bịa thực thể nhưng dùng đúng từ vựng nhà máy
    đạt điểm liên quan 0.612-0.702, nằm gọn trong dải của câu hỏi thật
    (0.516-0.716). Không ngưỡng nào tách được hai nhóm đó — chỉ tra sổ đăng ký
    mới phân biệt được "SP-QA-05" với "SP-QA-99".
    """
    try:
        from retrieval import entity_gate
        r = entity_gate.check(question)
        if not r["ok"]:
            return entity_gate.refusal_message(r["unknown"])
    except Exception:
        pass          # thiếu sổ đăng ký thì bỏ qua, không được làm hỏng câu trả lời
    return None


def _gated(question: str, departments: list[str] | None) -> bool:
    """True nếu strict mode bật và độ liên quan dưới ngưỡng → chặn (từ chối) không cần LLM."""
    return _STRICT and _relevance(question, departments) < settings.strict_gate_threshold


# Cắt mỗi đoạn còn bao nhiêu ký tự khi đưa vào prompt.
#
# Đọc prompt là chặng tốn nhất: ~100 token/giây trên CPU này, nên 2.100 token
# mất gần 18 giây — chính là khoảng người dùng ngồi nhìn màn hình trống.
#
# Đo trên 100 câu có nhãn: từ khoá liên quan nằm dồn ở ĐẦU đoạn (trung vị vị
# trí 0,03; 80% nằm trước 0,12). Cắt còn 1.200 ký tự thì 100/100 câu vẫn giữ
# được nội dung liên quan — không mất gì, mà đoạn trung bình 1.650 ký tự nên
# tiết kiệm ~450 ký tự mỗi đoạn.
CTX_CHARS = 1200


# Mảnh ĐẦU TRANG lặp trên MỌI trang của MỌI tài liệu kiểm soát: khối mã số,
# lần ban hành, ngày ban hành, số trang. Chúng có trong gần như mọi đoạn văn
# được truy hồi, chiếm token và lọt vào câu trả lời dưới dạng rác
# ("Bins và Sản xuất LBH/Tssuance :01"). Xoá ở nguồn đáng tin hơn là dặn mô
# hình đừng chép — và tiết kiệm token thay vì tốn thêm.
_HDR_RE = re.compile(
    r"^\s*(?:s[ốô]\s*hi[ệe]u\s*/?\s*code|lbh\s*/?\s*[it]ssuance|nbh\s*/?\s*[it]ssuance"
    r"|ng[àa]y\s+ban\s+h[àa]nh|l[ầa]n\s+ban\s+h[àa]nh|s[ốô]\s*trang\s*/?\s*page"
    r"|page\(s\)|issuance\s+date)\b.*$",
    re.I | re.M)


# ── Ca biên đầu vào ──────────────────────────────────────────────────────
EMPTY_MSG = "Bạn chưa nhập câu hỏi. Hãy gõ câu hỏi về tài liệu quy trình của nhà máy."


def _is_empty(question: str) -> bool:
    """Rỗng / chỉ khoảng trắng / quá ngắn để có nghĩa.

    Đo được: đầu vào rỗng vẫn chạy hết 11 giây qua LLM rồi trích ba tài liệu
    ngẫu nhiên. Chặn ở đây rẻ hơn và không gây hiểu nhầm.
    """
    return len((question or "").strip()) < 2


def _known_codes(question: str) -> list[str]:
    """Mã tài liệu CÓ THẬT trong sổ mà câu hỏi nhắc tới."""
    try:
        from retrieval import entity_gate
        return [c for c in entity_gate.check(question)["known"]
                if entity_gate.CODE_RE.fullmatch(c)]
    except Exception:
        return []


def _register_card(code: str) -> str | None:
    """Thông tin tài liệu lấy thẳng từ sổ đăng ký (không qua LLM)."""
    try:
        from serving.stats import _reg
        hit = next((r for r in _reg() if r["code"].upper() == code.upper()), None)
    except Exception:
        return None
    if not hit:
        return None
    name = (hit.get("name") or "").strip()
    dept = hit.get("dept") or ""
    ver = hit.get("version")
    bits = [f"{code}"]
    if name:
        bits.append(f'— "{name}"')
    if dept:
        bits.append(f"(phòng {dept})")
    if ver not in (None, ""):
        bits.append(f", lần ban hành {ver}")
    return " ".join(bits)


def _multi_code_answer(codes: list[str]) -> str | None:
    """Câu hỏi so sánh nhiều mã: trả thông tin CẢ HAI, không chỉ mã đầu tiên.

    Trước đây nhánh tra sổ khớp mã đầu rồi return luôn, nên câu
    "SP-IT-01 và SP-IT-02 khác nhau thế nào?" chỉ trả lời về SP-IT-01.
    """
    cards = [(c, _register_card(c)) for c in codes]
    cards = [(c, t) for c, t in cards if t]
    if len(cards) < 2:
        return None
    lines = "\n".join(f"  • {t}" for _, t in cards)
    return ("Các tài liệu bạn hỏi, theo sổ đăng ký ISO:\n" + lines +
            "\n\n(Để so sánh nội dung chi tiết, xin hỏi riêng từng tài liệu.)")


def _not_indexed_msg(code: str) -> str:
    card = _register_card(code)
    head = card or code
    return (f"{head}\n\nTài liệu này CÓ trong sổ đăng ký ISO nhưng nội dung chưa "
            f"được nạp vào hệ thống, nên không thể trả lời chi tiết. "
            f"Xin tra cứu bản gốc, hoặc đề nghị bộ phận quản lý tài liệu nạp bổ sung.")


def _sources_cover(code: str, sources: list[dict]) -> bool:
    """Ngữ cảnh lấy về có thực sự chứa tài liệu được hỏi không."""
    want = (code or "").upper()
    return any(str((s or {}).get("doc_code", "")).upper() == want for s in (sources or []))


def _is_junk(line: str) -> bool:
    """Dòng rác do OCR đọc sai chữ Thái/Việt thành chuỗi ký tự dính liền.

    Dấu hiệu đáng tin nhất là MẤT DẤU CÁCH: văn bản thật luôn có khoảng trắng,
    còn OCR hỏng cho ra những chuỗi như "đ¬huấunâanuể5iđluilaaatsfarinaaa".
    """
    t = line.strip()
    if not t:
        return True
    if len(t) < 3:
        return True
    # Quá ít ký tự có nghĩa. Đếm TỔNG chữ-số chứ không đòi 3 ký tự LIỀN nhau:
    # mã tài liệu "FR-QA-31" không có chuỗi 3 ký tự liền nào, nhưng là nội dung
    # quan trọng bậc nhất ở đây.
    if len(re.findall(r"[0-9a-zA-ZÀ-ỹ]", t)) < 3:
        return True
    # Từ dài nhất quá 22 ký tự -> gần như chắc chắn là chữ dính liền
    longest = max((len(w) for w in t.split()), default=0)
    if longest > 22:
        return True
    # Hơn 40% ký tự không phải chữ, số, dấu câu thông thường
    odd = sum(1 for c in t if not (c.isalnum() or c.isspace() or c in ".,;:()/-–—%°+"))
    return odd / len(t) > 0.4


def _denoise(text: str) -> str:
    """Bỏ khối đầu trang và dòng rác OCR khỏi đoạn văn trước khi dựng prompt."""
    t = _HDR_RE.sub("", text or "")
    keep = [ln for ln in t.splitlines() if not _is_junk(ln)]
    return "\n".join(keep)


def _trim(text: str, limit: int = CTX_CHARS) -> str:
    """Cắt ở ranh giới câu gần nhất để không chặt giữa chừng một ý."""
    t = (text or "").strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    for sep in ("\n", ". ", "; "):
        i = cut.rfind(sep)
        if i > limit * 0.6:          # chỉ lùi nếu không mất quá nhiều
            return cut[:i + len(sep)].rstrip() + " […]"
    return cut.rstrip() + " […]"


# Bộ dọn câu trả lời nằm ở serving/clean.py — xử lý chuỗi thuần tuý, tách
# ra để kiểm thử được mà không cần numpy hay mô hình. Nhập lại ở đây để
# chỗ gọi không phải đổi.
from serving.clean import clean_answer  # noqa: E402,F401


def _format_context(chunks: list[dict]) -> str:
    blocks = []
    for i, c in enumerate(chunks, 1):
        m = c.get("meta", {})
        code = m.get("doc_code", "")
        ver = m.get("version", "")
        tag = code + (f" v{ver}" if ver else "") if code else Path(m.get("source_path", "?")).name
        blocks.append(f"[{i}] (nguồn: {tag})\n{_trim(_denoise(c['text']))}")
    return "\n\n".join(blocks)


def _reg_name(code: str) -> str:
    """Tên chính thức của tài liệu trong sổ đăng ký ISO, "" nếu không có."""
    if not code:
        return ""
    try:
        from serving.stats import _reg
        return next((r.get("name") or "" for r in _reg()
                     if r["code"] == code.upper()), "")
    except Exception:
        return ""


def _format_history(history: list[dict] | None) -> str:
    """Định dạng vài lượt hội thoại gần nhất để LLM hiểu câu hỏi nối tiếp."""
    if not history:
        return ""
    lines = []
    for m in history[-6:]:  # giới hạn 6 lượt gần nhất
        role = "Người dùng" if m.get("role") == "user" else "PlantIQ"
        lines.append(f"{role}: {m.get('content', '').strip()}")
    return "\nLỊCH SỬ HỘI THOẠI:\n" + "\n".join(lines) + "\n"


def _scope_departments(question: str, departments: list[str] | None) -> list[str] | None:
    """Thu hẹp phạm vi tìm về phòng ban mà CÂU HỎI nhắc tới.

    Vì sao cần: kho có 5.037 đoạn, trong đó phòng Sản xuất chiếm phần
    lớn. Hỏi "quy trình bảo trì máy tính" mà tìm trên toàn kho thì tài
    liệu bảo trì MÁY MÓC của phòng Sản xuất luôn thắng về điểm — câu trả
    lời nghe hợp lý nhưng nói về chuyện khác hẳn.

    Đây chính là đòn bẩy Chương 8 đo được: lọc theo phòng ban nâng Hit@3
    từ 27,7% lên 51,0%. Trước đây nó chỉ được dùng cho phân quyền, chưa
    bao giờ suy ra từ câu hỏi.

    CHỈ THU HẸP, không bao giờ mở rộng: người dùng bị giới hạn phòng ban
    nào thì vẫn chỉ thấy đúng phòng đó. Thu hẹp sai còn cứu được bằng
    bước lùi ở build_prompt; mở rộng sai là rò rỉ quyền xem.
    """
    try:
        from serving.stats import _find_dept
        d = _find_dept(question or "")
    except Exception:
        return departments
    if not d:
        return departments
    if departments is not None and d not in set(departments):
        return departments          # không được phép xem phòng đó
    return [d]


def build_prompt(question: str, departments: list[str] | None = None,
                 history: list[dict] | None = None,
                 doc_types: list[str] | None = None,
                 boost_codes: set | None = None,
                 retrieve_as: str | None = None) -> tuple[str, list[dict]]:
    # Câu hỏi nối tiếp được dựng lại để ĐI TÌM, còn câu đưa vào prompt vẫn
    # là câu người dùng gõ — LLM phải trả lời đúng câu họ hỏi.
    rq = retrieve_as or question
    scoped = _scope_departments(rq, departments)
    candidates = hybrid_search(rq, departments=scoped, doc_types=doc_types)
    # Lùi lại nếu thu hẹp quá tay: phòng ban đúng nhưng không có tài liệu
    # nào khớp thì thà tìm rộng còn hơn trả về rỗng.
    if not candidates and scoped is not departments:
        candidates = hybrid_search(rq, departments=departments, doc_types=doc_types)
    top = rerank(rq, candidates, boost_codes=boost_codes)
    prompt = PROMPT.format(system=_system(), context=_format_context(top),
                           history=_format_history(history), question=question)
    sources = []
    for i, c in enumerate(top):
        m = c.get("meta", {})
        # Tên CHÍNH THỨC lấy từ sổ đăng ký ISO, không lấy từ tiêu đề đoạn
        # văn hay tên tệp: hai thứ đó là kết quả OCR, hay sai và hay cụt.
        # Người đọc nhìn "QM-MR-05" thì không biết đó là tài liệu gì.
        # Che danh tính phải phủ cả PHẦN NGUỒN, không riêng câu trả lời.
        # Thẻ trích dẫn hiển thị `doc_name`/`title` ngay trên màn hình, và
        # nhiều tiêu đề tài liệu có nhãn hiệu thương mại ngay trong tên tệp.
        # Che mỗi câu trả lời thì nhãn hiệu vẫn hiện ở thẻ nguồn ngay bên dưới.
        from serving.redact import redact
        sources.append({
            "n": i + 1, "source_path": redact(m.get("source_path", "")),
            "doc_name": redact(_reg_name(m.get("doc_code", "")) or m.get("title", "")),
            "title": redact(m.get("title", "")), "score": c.get("rerank_score"),
            "doc_code": m.get("doc_code", ""), "version": m.get("version", ""),
            "doc_type": m.get("doc_type", ""), "iso_standard": m.get("iso_standard", ""),
        })
    return prompt, sources


def _learning(question: str):
    """Trả (q_emb, faq_hit, boost_codes) cho learning loop. Lỗi thì bỏ qua (an toàn)."""
    try:
        from indexing.embeddings import embed_query
        from serving import feedback
        qv = embed_query(question)
        qv_list = qv.tolist() if hasattr(qv, "tolist") else list(qv)
        return qv_list, feedback.faq_lookup(qv_list), feedback.boosted_codes(qv_list)
    except Exception:
        return None, None, None


def _resolved(question: str, history: list[dict] | None) -> str:
    """Câu dùng để ĐỊNH TUYẾN và TRUY HỒI — câu hỏi nối tiếp được dựng lại.

    Câu hiển thị cho người dùng vẫn là câu họ gõ; chỉ thứ đem đi tìm mới
    đổi. Lỗi gì cũng lùi về câu gốc: dựng lại là tiện ích, không được
    phép làm hỏng đường đi chính.
    """
    try:
        from serving.followup import resolve
        return resolve(question, history) or question
    except Exception:
        return question


def ask(question: str, departments: list[str] | None = None, history: list[dict] | None = None,
        doc_types: list[str] | None = None) -> Answer:
    if _is_empty(question):
        return Answer(text=EMPTY_MSG, sources=[])
    _q = _resolved(question, history)
    # --- Cổng TỒN TẠI THỰC THỂ: phải chạy TRƯỚC nhánh tra sổ ---
    # Thứ tự ở đây là thứ tự an toàn, không phải tuỳ ý. Câu hỏi trộn một mã
    # THẬT với một mã BỊA — "SP-QA-05 và SP-QA-99 khác nhau thế nào?" — sẽ
    # khớp nhánh tra sổ ở mã thật rồi return luôn, nên cổng chặn không bao giờ
    # được gọi và mã bịa lọt qua im lặng. Chặn trước, đếm sau.
    _ent = _entity_refusal(question) or _entity_refusal(_q)
    if _ent:
        return Answer(text=_ent, sources=[])
    # Câu hỏi nhắc TỪ HAI mã thật trở lên: trả thông tin cả hai.
    _kc = _known_codes(question) or _known_codes(_q)
    if len(_kc) >= 2:
        _mc = _multi_code_answer(_kc)
        if _mc:
            return Answer(text=_mc, sources=[])
    # --- Câu hỏi THỐNG KÊ: trả lời xác định từ sổ đăng ký, không qua LLM ---
    # RAG đếm không đáng tin (nó chỉ thấy vài đoạn văn). Phép đếm phải chạy trên
    # toàn bộ sổ đăng ký để ra con số đúng và lặp lại được.
    try:
        from serving.stats import answer as _stats_answer
        _st = _stats_answer(_q)
        if _st:
            return Answer(text=_st, sources=[])
    except Exception:
        pass
    if _gated(question, departments):
        return Answer(text=REFUSAL_MSG, sources=[])
    _, faq, boost = _learning(question)
    if faq:                                # Cấp 1: câu đã được duyệt (👍) → trả ngay
        src = [{"n": 1, "doc_code": faq.get("good_source", ""), "cached": True}]
        # Phải che Ở ĐÂY nữa. Câu trong kho FAQ được lưu lại từ lúc người dùng
        # bấm 👍, có thể là TRƯỚC khi bật che danh tính — trả thẳng ra thì lọt
        # nguyên văn. Che ở đầu ra nghĩa là MỌI nhánh trả lời đều phải đi qua,
        # không riêng nhánh gọi mô hình.
        from serving.redact import redact
        return Answer(text=redact(faq["answer"]), sources=src)
    prompt, sources = build_prompt(question, departments, history, doc_types,
                                   boost_codes=boost, retrieve_as=_q)
    # Câu hỏi nêu đích danh một tài liệu CÓ THẬT, nhưng ngữ cảnh lấy về không
    # chứa tài liệu đó: 273/1.107 tài liệu trong sổ chưa có đoạn nào được nạp.
    # Không chốt ở đây thì mô hình trả lời bằng tài liệu KHÁC và vẫn ghi nguồn
    # đàng hoàng — người hỏi tài liệu A nhận nội dung tài liệu B.
    if len(_kc) == 1 and not _sources_cover(_kc[0], sources):
        return Answer(text=_not_indexed_msg(_kc[0]), sources=[])
    from serving.redact import redact
    return Answer(text=redact(clean_answer(llm.generate(prompt))), sources=sources)


def ask_stream(question: str, departments: list[str] | None = None, history: list[dict] | None = None,
               doc_types: list[str] | None = None):
    if _is_empty(question):
        def _empty_gen():
            yield EMPTY_MSG
        return _empty_gen(), []
    _q = _resolved(question, history)
    # KHÔNG dùng yield ở đây: một yield duy nhất sẽ biến CẢ hàm này thành
    # generator, khiến mọi nhánh "return gen, sources" bên dưới không còn trả
    # về tuple — và toàn bộ đường streaming hỏng, không riêng câu thống kê.
    # --- Cổng TỒN TẠI THỰC THỂ: phải chạy TRƯỚC nhánh tra sổ ---
    # Thứ tự ở đây là thứ tự an toàn, không phải tuỳ ý. Câu hỏi trộn một mã
    # THẬT với một mã BỊA — "SP-QA-05 và SP-QA-99 khác nhau thế nào?" — sẽ
    # khớp nhánh tra sổ ở mã thật rồi return luôn, nên cổng chặn không bao giờ
    # được gọi và mã bịa lọt qua im lặng. Chặn trước, đếm sau.
    _ent = _entity_refusal(question) or _entity_refusal(_q)
    if _ent:
        def _ent_gen(text=_ent):
            yield text
        return _ent_gen(), []
    # Câu hỏi nhắc TỪ HAI mã thật trở lên: trả thông tin cả hai.
    _kc = _known_codes(question) or _known_codes(_q)
    if len(_kc) >= 2:
        _mc = _multi_code_answer(_kc)
        if _mc:
            def _multi_gen(text=_mc):
                yield text
            return _multi_gen(), []
    try:
        from serving.stats import answer as _stats_answer
        _st = _stats_answer(_q)
        if _st:
            def _stats_gen(text=_st):
                yield text
            return _stats_gen(), []
    except Exception:
        pass
    if _gated(question, departments):
        def _refuse():
            yield REFUSAL_MSG
        return _refuse(), []
    _, faq, boost = _learning(question)
    if faq:
        def _cached():
            from serving.redact import redact
            yield redact(faq["answer"])   # xem chú thích cùng nhánh trong ask()
        return _cached(), [{"n": 1, "doc_code": faq.get("good_source", ""), "cached": True}]
    prompt, sources = build_prompt(question, departments, history, doc_types,
                                   boost_codes=boost, retrieve_as=_q)
    # Tài liệu được hỏi có thật nhưng chưa nạp nội dung — xem chú thích ở ask().
    if len(_kc) == 1 and not _sources_cover(_kc[0], sources):
        def _ni_gen(text=_not_indexed_msg(_kc[0])):
            yield text
        return _ni_gen(), []
    # Streaming: không dọn được giữa chừng vì chữ chảy ra dần. Dọn phần ĐẦU
    # ngay khi gom đủ câu đầu tiên — đó là chỗ câu kể lể nằm.
    def _cleaned_stream(gen=llm.stream(prompt)):
        from serving.redact import StreamRedactor
        red = StreamRedactor()
        head, done = "", False
        for tok in gen:
            if done:
                out = red.feed(tok)
                if out:
                    yield out
                continue
            head += tok
            # Đợi hết câu đầu (hoặc 240 ký tự) rồi dọn một lần
            if len(head) >= 240 or any(c in head for c in ".\n") and len(head) > 40:
                out = clean_answer(head)
                done = True
                if out:
                    out = red.feed(out)
                    if out:
                        yield out
        if not done and head:
            out = red.feed(clean_answer(head))
            if out:
                yield out
        tail = red.flush()
        if tail:
            yield tail

    return _cleaned_stream(), sources
