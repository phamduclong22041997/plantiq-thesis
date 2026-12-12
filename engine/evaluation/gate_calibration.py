"""Hiệu chỉnh ngưỡng gating cho index BGE-M3, với bộ out-of-scope LỚN và THỰC TẾ hơn.
3 nhóm out-of-scope: (1) kiến thức chung, (2) nghiệp vụ ngành khác, (3) TỪ VỰNG TRONG NGÀNH
nhưng thực thể không tồn tại (khó nhất — đúng kiểu người dùng thật hỏi sai).
Xuất: reference/charts/gate_calibration.pdf + results/gate_calibration.json
"""
from __future__ import annotations
import json, re, statistics
from pathlib import Path
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))


RES = Path(ROOT/"PlantIQ/engine/evaluation/results")
CH = Path(ROOT/"reference/charts")

GENERAL = ["Thủ đô nước Pháp là gì", "Giá vàng hôm nay bao nhiêu", "Cách nấu phở bò ngon",
           "Tổng thống Mỹ hiện nay là ai", "Dự báo thời tiết ngày mai", "Cách chơi cờ vua",
           "Tỷ giá đô la hôm nay", "Phim nào đang chiếu ở rạp", "Cách giảm cân nhanh",
           "Lịch thi đấu bóng đá tối nay"]
OTHER_DOMAIN = ["Thủ tục vay vốn ngân hàng thế nào", "Cách thay lốp xe ô tô",
                "Quy trình xin visa du học", "Cách đăng ký kinh doanh hộ cá thể",
                "Thủ tục ly hôn cần giấy gì", "Cách cài đặt Windows 11",
                "Quy trình tuyển sinh đại học", "Cách chữa bệnh đau dạ dày",
                "Thủ tục đăng ký xe máy mới", "Cách trồng lúa năng suất cao"]
# Khó nhất: dùng đúng từ vựng nhà máy nhưng thực thể KHÔNG tồn tại
INDOMAIN_FAKE = ["Quy trình bảo trì máy X-999 bao lâu một lần",
                 "Nội dung của quy trình SP-QA-99 là gì",
                 "Tiêu chuẩn Brix cho sản phẩm [Company] vị dâu là bao nhiêu",
                 "Hướng dẫn vệ sinh dây chuyền số 47",
                 "Biểu mẫu FR-ZZ-88 dùng để làm gì",
                 "Quy định hiệu chuẩn cho cân điện tử model Kern-XYZ1234",
                 "Giới hạn vi sinh cho sản phẩm nước tăng lực vị xoài",
                 "Ai là trưởng phòng phòng Marketing quốc tế",
                 "Quy trình kiểm tra thiết bị đóng nắp máy số 12",
                 "Tiêu chuẩn ISO 55000 áp dụng cho bộ phận nào"]


def clean_title(fn):
    s = fn.rsplit(".", 1)[0]
    s = re.sub(r"^[A-Z]{2,5}(?:-[A-Z0-9]+){1,4}\s*", "", s)
    s = re.sub(r"[._\s-]*(Rev|R|v|ver)[._\s-]*\d+.*$", "", s, flags=re.I)
    s = re.sub(r"_R\d+.*$", "", s)
    return re.sub(r"[_]+", " ", s).strip() or fn


if __name__ == "__main__":
    D = np.load(RES / "bgem3_vectors.npy")
    docs = json.load(open(RES / "doc_codes.json", encoding="utf-8"))
    inq = [clean_title(d["fn"]) for d in docs if len(clean_title(d["fn"])) >= 6]

    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer("BAAI/bge-m3", device="cpu"); m.max_seq_length = 512

    def top1(qs):
        Q = m.encode(qs, batch_size=8, normalize_embeddings=True, convert_to_numpy=True,
                     show_progress_bar=False)
        return [float(np.max(D @ Q[i])) for i in range(len(qs))]

    print(f"in-scope n={len(inq)} …", flush=True)
    s_in = top1(inq)
    groups = {"General knowledge": GENERAL, "Other domain": OTHER_DOMAIN,
              "In-domain, non-existent": INDOMAIN_FAKE}
    s_out, per_group = [], {}
    for name, qs in groups.items():
        sc = top1(qs); per_group[name] = sc; s_out += sc
        print(f"  {name:26} n={len(qs):3} mean={statistics.mean(sc):.3f} max={max(sc):.3f}", flush=True)

    # quét ngưỡng: chọn tau tối đa hoá (chấp nhận in-scope) & (từ chối out-of-scope)
    best = None; rows = []
    for tau in np.arange(0.30, 0.75, 0.01):
        tpr = sum(1 for s in s_in if s >= tau) / len(s_in)      # in-scope được trả lời
        tnr = sum(1 for s in s_out if s < tau) / len(s_out)     # out-of-scope bị từ chối
        bal = (tpr + tnr) / 2
        rows.append((float(tau), tpr, tnr, bal))
        if best is None or bal > best[3]:
            best = (float(tau), tpr, tnr, bal)
    print(f"\nτ hiện tại 0.35 -> chấp nhận in={sum(1 for s in s_in if s>=0.35)/len(s_in):.1%}, "
          f"từ chối out={sum(1 for s in s_out if s<0.35)/len(s_out):.1%}", flush=True)
    print(f"τ tối ưu {best[0]:.2f} -> chấp nhận in={best[1]:.1%}, từ chối out={best[2]:.1%}, "
          f"cân bằng={best[3]:.1%}", flush=True)

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 4.6))
    a1.hist(s_in, bins=22, alpha=.75, color="#2563EB", label=f"In-scope (n={len(s_in)})")
    a1.hist(s_out, bins=22, alpha=.75, color="#DC2626", label=f"Out-of-scope (n={len(s_out)})")
    a1.axvline(0.35, color="#888", ls=":", lw=2, label="old τ=0.35 (MiniLM)")
    a1.axvline(best[0], color="#111", ls="--", lw=2, label=f"new τ={best[0]:.2f}")
    a1.set_xlabel("Top-1 relevance (cosine, BGE-M3)"); a1.set_ylabel("Queries")
    a1.set_title("Gate separation on the BGE-M3 index", fontweight="bold"); a1.legend(fontsize=8)
    a1.grid(axis="y", alpha=.3)

    t = [r[0] for r in rows]
    a2.plot(t, [r[1] for r in rows], lw=2, color="#2563EB", label="In-scope answered")
    a2.plot(t, [r[2] for r in rows], lw=2, color="#DC2626", label="Out-of-scope refused")
    a2.plot(t, [r[3] for r in rows], lw=2, ls="--", color="#10B981", label="Balanced accuracy")
    a2.axvline(best[0], color="#111", ls="--", lw=1.5)
    a2.set_xlabel("Threshold τ"); a2.set_ylabel("Rate"); a2.set_ylim(0, 1.02)
    a2.set_title("Threshold sweep", fontweight="bold"); a2.legend(fontsize=8); a2.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(CH / "gate_calibration.pdf", bbox_inches="tight"); plt.close(fig)

    json.dump(dict(in_mean=statistics.mean(s_in), in_min=min(s_in),
                   out_mean=statistics.mean(s_out), out_max=max(s_out),
                   n_in=len(s_in), n_out=len(s_out),
                   per_group={k: dict(mean=statistics.mean(v), max=max(v), n=len(v))
                              for k, v in per_group.items()},
                   tau_old=0.35,
                   tau_old_in_rate=sum(1 for s in s_in if s >= .35)/len(s_in),
                   tau_old_out_refuse=sum(1 for s in s_out if s < .35)/len(s_out),
                   tau_best=best[0], tau_best_in_rate=best[1],
                   tau_best_out_refuse=best[2], tau_best_balanced=best[3]),
              open(RES / "gate_calibration.json", "w"), indent=2)
    print("✓ gate_calibration.pdf + results/gate_calibration.json", flush=True)
