"""Thống kê corpus THẬT từ Qdrant cho luận văn (mục 3 & 4):
  - Phân bố độ dài chunk (hist) + số liệu mô tả
  - Chunk theo phòng ban / loại tài liệu / định dạng nguồn
  - Tỷ lệ chunk từ file scan (OCR) vs file có sẵn text
  - Bảng phụ lục: 132 tài liệu (code, dept, type, định dạng, số chunk)
Xuất: reference/charts/chunk_dist.pdf, /tmp/doc_inventory.tex, /tmp/corpus_stats.json
"""
from __future__ import annotations
import json, statistics, collections
from pathlib import Path
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from qdrant_client import QdrantClient

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))


OUT = Path(ROOT/"reference/charts"); OUT.mkdir(parents=True, exist_ok=True)
QURL = "http://localhost:6333"; COL = "plantiq_kb"

# định dạng nguồn -> có cần OCR không (pdf scan mới cần; xlsx/docx có text sẵn)
TEXT_NATIVE = {".xlsx", ".xls", ".docx", ".doc", ".pptx", ".ppt", ".csv"}


def fetch():
    c = QdrantClient(url=QURL); rows, off = [], None
    while True:
        batch, off = c.scroll(COL, with_payload=True, with_vectors=False, limit=1000, offset=off)
        rows.extend(batch)
        if off is None:
            break
    return [r.payload or {} for r in rows]


def ext_of(p: dict) -> str:
    fn = (p.get("filename") or "").lower()
    return ("." + fn.rsplit(".", 1)[1]) if "." in fn else "?"


def main():
    P = fetch()
    print(f"chunks: {len(P)}")

    # ---- độ dài chunk ----
    lens = [len((p.get("_document") or "").split()) for p in P]
    lens = [l for l in lens if l > 0]
    desc = dict(n=len(lens), mean=statistics.mean(lens), median=statistics.median(lens),
                p10=sorted(lens)[int(.10 * len(lens))], p90=sorted(lens)[int(.90 * len(lens))],
                mn=min(lens), mx=max(lens),
                sd=statistics.pstdev(lens))
    print("chunk words:", {k: round(v, 1) for k, v in desc.items()})

    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.hist(lens, bins=40, color="#2563EB", alpha=.85, edgecolor="white")
    ax.axvline(desc["mean"], color="#D91E2A", ls="--", lw=2, label=f"mean = {desc['mean']:.0f} words")
    ax.axvline(desc["median"], color="#10B981", ls="-.", lw=2, label=f"median = {desc['median']:.0f} words")
    ax.set_xlabel("Chunk length (words)"); ax.set_ylabel("Number of chunks")
    ax.set_title(f"Chunk length distribution (n={len(lens)} chunks)", fontweight="bold")
    ax.legend(); ax.grid(axis="y", alpha=.3)
    fig.tight_layout(); fig.savefig(OUT / "chunk_dist.pdf", bbox_inches="tight"); plt.close(fig)

    # ---- theo phòng ban / loại / định dạng ----
    by_dept = collections.Counter(p.get("department") or "?" for p in P)
    by_type = collections.Counter(p.get("doc_type") or "?" for p in P)
    by_ext = collections.Counter(ext_of(p) for p in P)
    ocr_chunks = sum(v for k, v in by_ext.items() if k not in TEXT_NATIVE)
    print("dept:", dict(by_dept)); print("type:", dict(by_type)); print("ext:", dict(by_ext))
    print("OCR-path chunks:", ocr_chunks, f"({100*ocr_chunks/len(P):.1f}%)")

    # độ dài trung bình theo nguồn (scan vs native) — minh chứng ảnh hưởng OCR
    l_scan = [len((p.get("_document") or "").split()) for p in P if ext_of(p) not in TEXT_NATIVE]
    l_nat = [len((p.get("_document") or "").split()) for p in P if ext_of(p) in TEXT_NATIVE]
    l_scan = [x for x in l_scan if x]; l_nat = [x for x in l_nat if x]
    print(f"avg words scan/OCR={statistics.mean(l_scan):.0f} (n={len(l_scan)}), native={statistics.mean(l_nat):.0f} (n={len(l_nat)})")

    # ---- bảng kiểm kê tài liệu ----
    docs = {}
    for p in P:
        code = (p.get("doc_code") or "?").upper()
        d = docs.setdefault(code, dict(code=code, dept=p.get("department") or "?",
                                       typ=p.get("doc_type") or "?", ext=ext_of(p),
                                       ver=p.get("version") or "-", n=0))
        d["n"] += 1
    print("distinct doc_code:", len(docs))

    def esc(s):
        for a, b in [("&", r"\&"), ("%", r"\%"), ("_", r"\_"), ("#", r"\#")]:
            s = s.replace(a, b)
        return s

    rows = []
    for d in sorted(docs.values(), key=lambda x: (x["dept"], x["code"])):
        rows.append(f"{esc(d['code'])} & {d['dept']} & {esc(d['typ'])} & {esc(d['ext'])} & {d['n']} \\\\")
    Path("/tmp/doc_inventory.tex").write_text("\n".join(rows), encoding="utf-8")

    stats = dict(chunks=len(P), desc=desc, by_dept=dict(by_dept), by_type=dict(by_type),
                 by_ext=dict(by_ext), ocr_chunks=ocr_chunks, n_docs=len(docs),
                 avg_scan=statistics.mean(l_scan), avg_native=statistics.mean(l_nat),
                 n_scan=len(l_scan), n_native=len(l_nat))
    json.dump(stats, open("/tmp/corpus_stats.json", "w"), indent=2, default=float)
    print("✓ chunk_dist.pdf + /tmp/doc_inventory.tex + /tmp/corpus_stats.json")


if __name__ == "__main__":
    main()
