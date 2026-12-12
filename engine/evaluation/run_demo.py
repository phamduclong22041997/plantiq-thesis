"""Chạy bộ câu hỏi demo QA trên kho hiện tại. In câu trả lời + nguồn (mã tài liệu).
Chạy:  PYTHONPATH=. python evaluation/run_demo.py [--strict]
"""
from __future__ import annotations
import json, sys
from pathlib import Path

from retrieval import hybrid
from indexing.vectorstore import get_collection
from serving import rag

# Dựng BM25 trong tiến trình này
col = get_collection().get(include=["documents", "metadatas"])
hybrid.build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])
print(f"Kho: {len(col['ids'])} chunk\n")

strict = "--strict" in sys.argv
rag.set_strict(strict)
print(f"Chế độ: {'STRICT (chỉ tài liệu)' if strict else 'MỞ'}\n" + "=" * 60)

data = json.loads((Path(__file__).parent / "qa_demo_questions.json").read_text(encoding="utf-8"))
labels = {"A_tra_cuu_danh_muc": "A. TRA CỨU DANH MỤC",
          "B_noi_dung_quy_trinh": "B. NỘI DUNG QUY TRÌNH",
          "C_phien_ban_trang_thai": "C. PHIÊN BẢN / TRẠNG THÁI",
          "D_chong_ao_giac_ngoai_pham_vi": "D. CHỐNG ẢO GIÁC (ngoài phạm vi)"}

for key, title in labels.items():
    print(f"\n### {title}\n")
    for q in data[key]:
        ans = rag.ask(q)
        srcs = []
        for s in ans.sources[:2]:
            code = s.get("doc_code") or Path(s.get("source_path", "")).name[:32]
            srcs.append(code)
        print(f"❓ {q}")
        print(f"   → {ans.text.strip()[:180]}")
        if srcs:
            print(f"   📎 {srcs}")
        print()
