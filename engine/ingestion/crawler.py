"""Quét nguồn dữ liệu, thu thập metadata, lọc theo định dạng.

Không di chuyển file gốc — chỉ ghi lại đường dẫn (Source Path).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

from config import settings


@dataclass
class FileRecord:
    filename: str
    path: str
    ext: str
    size_kb: int
    created: str
    modified: str
    department: str = ""          # suy ra từ đường dẫn / metadata
    meta: dict = field(default_factory=dict)


def _department_from_path(p: Path) -> str:
    """Heuristic: lấy tên thư mục cấp cao làm phòng ban (điều chỉnh theo thực tế)."""
    parts = [x for x in p.parts if x not in ("/", "\\")]
    return parts[0] if parts else ""


def crawl_folder(root: str | Path, allowed=None) -> list[FileRecord]:
    """Duyệt đệ quy thư mục, trả về danh sách file hợp lệ kèm metadata."""
    root = Path(root)
    allowed = allowed or settings.allowed_extensions
    records: list[FileRecord] = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext not in allowed:          # lọc rác: ảnh, video, zip, exe...
            continue
        st = p.stat()
        records.append(
            FileRecord(
                filename=p.name,
                path=str(p),
                ext=ext,
                size_kb=round(st.st_size / 1024),
                created=dt.datetime.fromtimestamp(st.st_ctime).isoformat(timespec="seconds"),
                modified=dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                department=_department_from_path(p.relative_to(root)),
            )
        )
    return records


if __name__ == "__main__":  # smoke test
    import sys
    recs = crawl_folder(sys.argv[1] if len(sys.argv) > 1 else settings.persist_dir)
    print(f"Tìm thấy {len(recs)} file hợp lệ")
    for r in recs[:5]:
        print(" -", r.filename, "|", r.department, "|", r.size_kb, "KB")
