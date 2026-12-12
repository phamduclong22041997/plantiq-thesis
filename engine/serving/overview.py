# -*- coding: utf-8 -*-
"""Số liệu cho màn hình quản lý.

Phần quan trọng nhất là ĐỐI SOÁT với Master List: sổ đăng ký ISO là chuẩn
pháp lý về việc nhà máy có những tài liệu nào. So nó với index cho biết tài
liệu nào ĐANG THIẾU — thứ mà bản thân hệ thống không tự biết.

Lý do cần: trong hai ngày triển khai đã có bốn lần index thiếu tài liệu mà
mọi dấu hiệu đều báo "thành công" (manifest lệch kho, OCR tắt câm, metadata
sai phòng ban, bản sửa đổi cũ). Không có lớp đối soát này thì những lần sau
cũng sẽ không ai phát hiện.
"""
from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

REG_PATH = Path(__file__).parent.parent / "evaluation" / "results" / "iso_register.json"
ISO_DIR = Path(os.environ.get("ISO_DIR", "/data/iso"))

DEPT_NAME = {
    "MR": "Đại diện lãnh đạo", "QMR": "Đại diện lãnh đạo", "BOD": "Ban giám đốc",
    "PD": "Sản xuất", "MX": "Phối trộn", "QA": "Đảm bảo chất lượng",
    "EH": "An toàn & Môi trường", "SC": "Chuỗi cung ứng", "SM": "Kinh doanh",
    "HR": "Nhân sự", "GA": "Hành chính", "IT": "Công nghệ thông tin",
    "AC": "Kế toán", "FE": "Cơ điện", "BD": "Phát triển kinh doanh",
    "WH": "Kho", "PC": "Kế hoạch", "IE": "Kỹ thuật công nghiệp",
}
TYPE_NAME = {"QM": "Sổ tay", "SP": "Quy trình", "WI": "Hướng dẫn công việc",
             "FR": "Biểu mẫu", "SD": "Tài liệu hỗ trợ", "JD": "Mô tả công việc",
             "SSOP": "Quy phạm vệ sinh"}


@lru_cache(maxsize=1)
def _register() -> list[dict]:
    if not REG_PATH.exists():
        return []
    return json.load(open(REG_PATH, encoding="utf-8"))


def _indexed() -> tuple[set[str], int, Counter, Counter, str | None]:
    """Đọc index: mã tài liệu có mặt, số chunk, phân bố, và thời điểm mới nhất."""
    from indexing.vectorstore import get_collection
    col = get_collection()
    n = col.count()
    d = col.get(include=["metadatas"], limit=n) if n else {"metadatas": []}
    metas = [m or {} for m in d["metadatas"]]
    codes = {m.get("doc_code") for m in metas if m.get("doc_code")}
    by_dept = Counter(m.get("department", "?") for m in metas)
    by_type = Counter(m.get("doc_type", "?") for m in metas)
    return codes, n, by_dept, by_type, None


def _sync_info() -> dict:
    """Trạng thái bản sao tài liệu cục bộ."""
    if not ISO_DIR.exists():
        return {"ok": False, "reason": f"Không thấy {ISO_DIR}"}
    newest, nfiles, nbytes = 0.0, 0, 0
    for p in ISO_DIR.rglob("*"):
        if p.is_file():
            nfiles += 1
            try:
                st = p.stat()
                nbytes += st.st_size
                newest = max(newest, st.st_mtime)
            except OSError:
                pass
    return {
        "ok": True,
        "files": nfiles,
        "size_gb": round(nbytes / 1024 ** 3, 2),
        "newest_doc": datetime.fromtimestamp(newest, timezone.utc).isoformat()
        if newest else None,
    }


def overview(missing_limit: int = 200) -> dict:
    reg = _register()
    codes, nchunks, by_dept, by_type, _ = _indexed()

    reg_codes = {r["code"] for r in reg}
    present = reg_codes & codes
    missing = sorted(reg_codes - present)

    # Đối soát theo từng phòng ban — để MR biết phòng nào đang hổng
    per_dept = {}
    for r in reg:
        d = r["dept"]
        slot = per_dept.setdefault(d, {"dept": d, "name": DEPT_NAME.get(d, d),
                                       "total": 0, "indexed": 0})
        slot["total"] += 1
        if r["code"] in present:
            slot["indexed"] += 1
    for s in per_dept.values():
        s["missing"] = s["total"] - s["indexed"]
        s["pct"] = round(100 * s["indexed"] / s["total"], 1) if s["total"] else 0.0

    reg_by_code = {r["code"]: r for r in reg}
    missing_rows = [{
        "code": c,
        "name": reg_by_code[c].get("name", ""),
        "dept": reg_by_code[c]["dept"],
        "dept_name": DEPT_NAME.get(reg_by_code[c]["dept"], reg_by_code[c]["dept"]),
        "type": TYPE_NAME.get(reg_by_code[c]["kind"], reg_by_code[c]["kind"]),
    } for c in missing[:missing_limit]]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "chunks": nchunks,
        "register_total": len(reg_codes),
        "indexed_docs": len(present),
        "missing_docs": len(missing),
        "coverage_pct": round(100 * len(present) / len(reg_codes), 1) if reg_codes else 0.0,
        "by_department": sorted(per_dept.values(), key=lambda s: -s["missing"]),
        "chunks_by_department": dict(by_dept.most_common()),
        "chunks_by_type": dict(by_type.most_common()),
        "missing_sample": missing_rows,
        "missing_truncated": len(missing) > missing_limit,
        "sync": _sync_info(),
    }
