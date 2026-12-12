# -*- coding: utf-8 -*-
"""GÓI TÁI LẬP — in ra mọi con số được trích dẫn trong luận văn, kèm nguồn gốc.

Mục đích: bất kỳ ai (thầy hướng dẫn, phản biện) chạy một lệnh duy nhất là
kiểm chứng được toàn bộ số liệu Chương 8, không cần chạy lại thí nghiệm nặng.

    python -m evaluation.reproduce            # in bảng đối chiếu
    python -m evaluation.reproduce --verify   # kiểm tra khớp với giá trị in trong luận văn

Mỗi dòng gồm: chỉ số · giá trị · file kết quả gốc · thí nghiệm sinh ra nó.
"""
from __future__ import annotations
import json, sys, collections
from pathlib import Path

RES = Path(__file__).parent / "results"


def load(name):
    p = RES / name
    return json.load(open(p, encoding="utf-8")) if p.exists() else None


def rows():
    """(nhóm, chỉ số, giá trị, file nguồn, giá trị in trong luận văn)"""
    out = []
    def add(g, k, v, src, thesis=None):
        out.append((g, k, v, src, thesis))

    # ---- Corpus ----
    cs = load("corpus_stats.json")
    if cs:
        add("Corpus", "Tổng chunk (bản chụp gốc)", cs["chunks"], "corpus_stats.json", 724)
        add("Corpus", "Số tài liệu", cs["n_docs"], "corpus_stats.json", 132)
        add("Corpus", "Độ dài chunk trung bình (từ)", round(cs["desc"]["mean"]), "corpus_stats.json", 333)
        add("Corpus", "Chunk từ PDF/OCR", cs["ocr_chunks"], "corpus_stats.json", 637)
    reg = load("iso_register.json")
    if reg:
        add("Corpus", "Tài liệu trong sổ đăng ký ISO", len(reg), "iso_register.json", 1112)

    # ---- RQ5: embedding ----
    r5 = load("rq5.json")
    if r5:
        add("RQ5", "MiniLM Hit@3", round(r5["minilm"]["hit3"], 3), "rq5.json", 0.583)
        add("RQ5", "BGE-M3 Hit@3", round(r5["bgem3"]["hit3"], 3), "rq5.json", 0.833)
        add("RQ5", "MiniLM ms/chunk", round(r5["minilm"]["sec_per_chunk"] * 1000), "rq5.json", 52)
        add("RQ5", "BGE-M3 ms/chunk", round(r5["bgem3"]["sec_per_chunk"] * 1000), "rq5.json", 2243)

    # ---- RQ2: reranking ----
    r2 = load("rq2.json"); tm = load("rq2_timing.json")
    if r2:
        add("RQ2", "RRF Hit@1", round(r2["baseline"]["hit1"], 3), "rq2.json", 0.470)
        add("RQ2", "+reranker Hit@1", round(r2["rerank"]["hit1"], 3), "rq2.json", 0.652)
    if tm:
        add("RQ2", "Độ trễ rerank (s/truy vấn)", round(tm["sec_per_query"], 1), "rq2_timing.json", 21.8)

    # ---- RQ6: chunk size ----
    r6 = load("rq6.json")
    if r6:
        h3 = [o["hit3"] for o in r6]
        add("RQ6", "Biên độ Hit@3 (256-4096 ký tự)", round(max(h3) - min(h3), 3), "rq6.json", 0.053)

    # ---- Pipeline trên index BGE-M3 ----
    bp = load("b_pipeline.json")
    if bp:
        for k, th in (("dense", 0.833), ("bm25", 0.644), ("hybrid", 0.750)):
            add("Index BGE-M3", f"{k} Hit@3", round(bp["pipeline"][k]["hit3"], 3), "b_pipeline.json", th)

    # ---- Gating ----
    gc = load("gate_calibration.json")
    if gc:
        add("Gating", "τ tối ưu", round(gc["tau_best"], 2), "gate_calibration.json", 0.57)
        add("Gating", "τ=0.35 từ chối out-scope", f'{gc["tau_old_out_refuse"]:.0%}', "gate_calibration.json", "0%")
        add("Gating", "τ tối ưu: nhận in-scope", f'{gc["tau_best_in_rate"]:.1%}', "gate_calibration.json", "84.8%")

    # ---- Bộ câu hỏi sinh ----
    ge = load("generated_eval.json")
    if ge:
        add("Bộ câu hỏi", "Từ tiêu đề Hit@3", round(ge["old"]["hit3"], 3), "generated_eval.json", 0.833)
        add("Bộ câu hỏi", "Từ nội dung Hit@3", round(ge["new"]["hit3"], 3), "generated_eval.json", 0.832)

    # ---- Mở rộng corpus ----
    ex = load("expanded_eval.json")
    if ex:
        for k, v in ex.items():
            tag, name = k.split("|")
            if "Hit@3" or True:
                add("Mở rộng", f"{tag.strip()} · {name}", round(v["hit3"], 3), "expanded_eval.json", None)

    # ---- Phân loại lỗi ----
    et = load("error_taxonomy.json")
    if et:
        n = et["n"]
        for k, v in sorted(et["counts"].items(), key=lambda x: -x[1]):
            add("Phân loại lỗi", k, f"{v} ({100*v/n:.1f}%)", "error_taxonomy.json", None)
    return out


def main():
    verify = "--verify" in sys.argv
    data = rows()
    if not data:
        print("Không tìm thấy file kết quả nào trong", RES); return 1
    w = max(len(r[1]) for r in data) + 2
    cur = None; bad = 0
    print(f"\n{'='*92}\nGÓI TÁI LẬP — số liệu luận văn PlantIQ\n{'='*92}")
    for grp, k, v, src, th in data:
        if grp != cur:
            print(f"\n── {grp} " + "─" * (84 - len(grp))); cur = grp
        line = f"  {k:<{w}} {str(v):>12}   ({src})"
        if verify and th is not None:
            ok = str(v) == str(th)
            bad += 0 if ok else 1
            line += f"   luận văn={th} {'✓' if ok else '✗ LỆCH'}"
        print(line)
    print(f"\n{'='*92}")
    if verify:
        print(f"KẾT QUẢ KIỂM TRA: {'TẤT CẢ KHỚP ✓' if bad == 0 else f'{bad} chỉ số LỆCH ✗'}")
    else:
        print("Chạy lại với --verify để đối chiếu với giá trị in trong luận văn.")
    return 1 if (verify and bad) else 0


if __name__ == "__main__":
    sys.exit(main())
