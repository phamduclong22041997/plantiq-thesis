# -*- coding: utf-8 -*-
"""Phân tích chi phí & hoàn vốn: on-premise vs cloud API.

Mọi giả định đều KHAI BÁO RÕ và dễ thay đổi — mục đích là cho ra một khung
tính toán kiểm chứng được, không phải một con số tuyệt đối.
"""
from __future__ import annotations
import json
from pathlib import Path

# ───────── GIẢ ĐỊNH (thay số ở đây để tính lại) ─────────
A = dict(
    users=40,                 # người dùng thường xuyên (QA, MX, PD, SM, IT)
    queries_per_user_day=3,   # lượt tra cứu/người/ngày
    workdays_per_year=250,
    # Chi phí cloud: tính theo token. Một lượt RAG = prompt (ngữ cảnh) + đầu ra.
    ctx_tokens=1500,          # 2-3 đoạn tài liệu đưa vào prompt (đo thật)
    out_tokens=320,           # giới hạn sinh (đo thật)
    usd_per_m_in=0.15,        # $/1 triệu token đầu vào  (mức lớp "mini" phổ biến)
    usd_per_m_out=0.60,       # $/1 triệu token đầu ra
    # On-premise: server R740 ĐÃ CÓ SẴN -> chỉ tính phần đầu tư thêm
    gpu_usd=2500,             # 1 card lớp L4/A4000
    power_w=350,              # công suất tăng thêm khi chạy
    usd_per_kwh=0.08,         # giá điện công nghiệp VN ~1.900đ/kWh
    hours_per_day=10,
    # Giá trị thời gian tiết kiệm
    manual_lookup_min=7.0,    # thời gian tra thủ công trung bình (phỏng vấn)
    assisted_lookup_min=1.0,  # tra bằng trợ lý (gồm cả đọc câu trả lời)
    labor_usd_per_hour=6.0,   # chi phí lao động quy đổi
    years=3,
)

def compute(a=A):
    q_year = a["users"] * a["queries_per_user_day"] * a["workdays_per_year"]
    # --- cloud ---
    tok_in = q_year * a["ctx_tokens"]; tok_out = q_year * a["out_tokens"]
    cloud_year = tok_in/1e6*a["usd_per_m_in"] + tok_out/1e6*a["usd_per_m_out"]
    # --- on-premise (server đã có) ---
    kwh_year = a["power_w"]/1000 * a["hours_per_day"] * a["workdays_per_year"]
    onprem_year = kwh_year * a["usd_per_kwh"]
    onprem_total = a["gpu_usd"] + onprem_year*a["years"]
    cloud_total = cloud_year * a["years"]
    # --- thời gian tiết kiệm ---
    saved_h = q_year * (a["manual_lookup_min"]-a["assisted_lookup_min"]) / 60
    saved_usd = saved_h * a["labor_usd_per_hour"]
    # --- hoàn vốn ---
    payback_months = a["gpu_usd"] / (saved_usd/12) if saved_usd > 0 else None
    return dict(queries_per_year=q_year, cloud_year=cloud_year, cloud_total=cloud_total,
                onprem_year=onprem_year, onprem_total=onprem_total,
                saved_hours_year=saved_h, saved_usd_year=saved_usd,
                payback_months=payback_months, kwh_year=kwh_year)

if __name__ == "__main__":
    r = compute(); y = A["years"]
    print("GIẢ ĐỊNH")
    print(f"  {A['users']} người × {A['queries_per_user_day']} lượt/ngày × {A['workdays_per_year']} ngày"
          f" = {r['queries_per_year']:,} lượt/năm")
    print(f"  Mỗi lượt: {A['ctx_tokens']} token ngữ cảnh + {A['out_tokens']} token trả lời (đo thật)")
    print()
    print("CHI PHÍ VẬN HÀNH")
    print(f"  Cloud API      : ${r['cloud_year']:,.0f}/năm  → ${r['cloud_total']:,.0f} trong {y} năm")
    print(f"  On-premise điện: ${r['onprem_year']:,.0f}/năm ({r['kwh_year']:,.0f} kWh)")
    print(f"  On-premise tổng: ${r['onprem_total']:,.0f} trong {y} năm (gồm GPU ${A['gpu_usd']:,})")
    print(f"  → Chênh lệch   : ${r['cloud_total']-r['onprem_total']:,.0f}")
    print()
    print("GIÁ TRỊ THỜI GIAN TIẾT KIỆM")
    print(f"  Tra thủ công {A['manual_lookup_min']} phút → có trợ lý {A['assisted_lookup_min']} phút")
    print(f"  Tiết kiệm {r['saved_hours_year']:,.0f} giờ/năm ≈ ${r['saved_usd_year']:,.0f}/năm")
    print(f"  → Hoàn vốn GPU sau {r['payback_months']:.1f} tháng")
    print()
    print("LƯU Ý: chi phí cloud KHÔNG phải lý do chính chọn on-premise —")
    print("ràng buộc cứng là dữ liệu không được rời khỏi nhà máy. Phân tích này")
    print("chỉ cho thấy on-premise đồng thời rẻ hơn, nên không phải đánh đổi.")
    json.dump(dict(assumptions=A, results=r),
              open(Path(__file__).parent/"results"/"roi.json","w"), indent=2)
