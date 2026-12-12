# -*- coding: utf-8 -*-
"""Nhờ LLM bóc chi tiết câu hỏi thống kê — CHỈ khi quy tắc cứng bí.

PHÂN CÔNG:
  - Quy tắc cứng quyết định ĐÂY CÓ PHẢI câu thống kê không. Nó bảo thủ:
    nghi ngờ thì đẩy sang RAG. Nhờ vậy câu hỏi nội dung không bao giờ bị
    biến thành câu đếm.
  - LLM chỉ bóc CHI TIẾT (phòng ban, loại, chủ đề) khi quy tắc cứng đã
    xác định là câu thống kê mà không bóc được gì.

Vì sao không để LLM quyết định luôn: đo trên 6 câu thật, mô hình 1,5 tỷ
hiểu đúng 3, và một trong những câu sai là "quy trình ... gồm mấy bước"
bị xếp thành câu ĐẾM. Đó đúng là lỗi mà cách chia việc này tồn tại để
ngăn — nên không thể giao cho chính nó canh.

Chỉ gọi khi cần nên câu hỏi thường vẫn trả lời trong vài chục mili-giây.
"""
from __future__ import annotations

import json

from config import settings

DEPTS = {"MR", "QMR", "BOD", "PD", "MX", "QA", "EH", "SC", "SM",
         "HR", "GA", "IT", "AC", "FE", "BD", "WH", "PC", "IE"}
KINDS = {"QM", "SP", "WI", "FR", "SD", "JD", "SSOP"}

_PROMPT = """Phân tích câu hỏi về tài liệu ISO của nhà máy. Trả JSON, không giải thích.

{"dept":"<mã phòng hoặc null>","kind":"<loại hoặc null>","topic":"<chủ đề hoặc null>"}

dept: MR QMR BOD PD MX QA EH SC SM HR GA IT AC FE BD WH PC IE
  (sản xuất=PD, pha chế=MX, chất lượng=QA, nhân sự=HR, kế toán=AC,
   cơ điện=FE, kho=WH, an toàn môi trường=EH, mua hàng=SC)
kind: QM=sổ tay SP=quy trình WI=hướng dẫn FR=biểu mẫu SD=tài liệu hỗ trợ JD=mô tả công việc
topic: chủ đề nội dung. Bỏ từ nối ("liên quan đến", "về", "của", "phục vụ cho").
  Không có chủ đề riêng thì null.

Q: có bao nhiêu quy trình liên quan đến IT
{"dept":"IT","kind":"SP","topic":null}
Q: danh sách hướng dẫn của phòng sản xuất
{"dept":"PD","kind":"WI","topic":null}
Q: tổng số biểu mẫu phục vụ cho việc vệ sinh
{"dept":null,"kind":"FR","topic":"vệ sinh"}

Q: """


def parse(question: str, timeout: int = 8) -> dict | None:
    """Trả {dept, kind, topic} hoặc None nếu không dùng được.

    Chờ tối đa 8 giây: câu thống kê vốn trả lời trong vài chục mili-giây,
    để nó treo lâu hơn khi Ollama bận thì thà bỏ qua phần bóc chi tiết.

    Lỗi gì cũng trả None — bóc không được thì bên gọi dùng kết quả của quy
    tắc cứng, chứ không được làm hỏng câu trả lời.
    """
    try:
        import requests
        r = requests.post(
            f"{settings.ollama_host.rstrip('/')}/api/generate",
            timeout=timeout,
            json={"model": settings.llm_model,
                  "prompt": _PROMPT + (question or "").strip() + "\n",
                  "stream": False, "format": "json",
                  "options": {"num_thread": settings.llm_num_thread,
                              "num_predict": 60, "temperature": 0}})
        d = json.loads((r.json().get("response") or "").strip())
    except Exception:
        return None

    if not isinstance(d, dict):
        return None

    # Kiểm tra lại từng trường: mô hình hay trả mã không tồn tại
    dept = (d.get("dept") or "").strip().upper() or None
    kind = (d.get("kind") or "").strip().upper() or None
    topic = (d.get("topic") or "").strip() or None

    if dept not in DEPTS:
        dept = None
    if kind not in KINDS:
        kind = None
    # Chủ đề quá dài là dấu hiệu mô hình chép lại cả câu hỏi
    if topic and (len(topic) > 40 or len(topic.split()) > 5):
        topic = None

    if not (dept or kind or topic):
        return None
    return {"dept": dept, "kind": kind, "topic": topic}
