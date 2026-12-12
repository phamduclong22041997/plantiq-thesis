"""Pipeline nạp dữ liệu vào Vector DB — nối trọn các bước xử lý.

Luồng:  crawl thư mục → trích xuất text (PDF/Word/Excel/txt/csv)
        → làm sạch → khử trùng lặp (hash) → chunk → embed → ChromaDB → dựng BM25.

CLI:
  PYTHONPATH=. python -m ingestion.pipeline <thư_mục> [--department QA] [--reset] [--tag]
  PYTHONPATH=. python -m ingestion.pipeline <file.pdf> --department Production
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import hashlib

from config import settings
from ingestion.chunking import chunk_text
from ingestion.crawler import crawl_folder
from ingestion.dedup import content_hash
from ingestion.loader import load_text
from indexing.embeddings import embed_texts
from indexing.vectorstore import add_chunks, delete_document, get_collection
from retrieval.hybrid import build_bm25


def _doc_id(source_path: str) -> str:
    """ID ổn định theo đường dẫn đầy đủ (tránh trùng khi 2 file cùng tên khác thư mục)."""
    return hashlib.md5(source_path.encode("utf-8")).hexdigest()[:12]


# ─────────────────────────── Bước LÀM SẠCH ───────────────────────────
_VOWELS = set("aeiouyàáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ")


_SUSPICIOUS = set("£¢§ø±¿¡‰¤×÷þ¬")     # ký tự gần như không xuất hiện trong tài liệu VN/EN


def _token_bad(tok: str) -> bool:
    """Token có vẻ là rác OCR: trộn chữ-số nhiều lần, hoặc chuỗi số dài dính chữ."""
    if len(tok) < 4:
        return False
    trans = sum(1 for i in range(1, len(tok))
                if tok[i].isdigit() != tok[i - 1].isdigit()
                and (tok[i].isalnum() and tok[i - 1].isalnum()))
    if trans >= 4:                               # 4ñøa1n1aø34111a kiểu này
        return True
    if re.search(r"\d{6,}", tok) and any(c.isalpha() for c in tok):
        return True
    return False


def _is_gibberish(line: str) -> bool:
    """Đoán 1 dòng là nhiễu OCR (logo/mộc/chữ ký đọc sai) để loại bỏ."""
    s = line.strip()
    if len(s) < 3:
        return False
    if sum(1 for c in s if c in _SUSPICIOUS) >= 1 and len(s) < 40:
        return True
    letters = [c for c in s.lower() if c.isalpha()]
    if not letters:
        return not any(c.isdigit() for c in s) and len(s) > 6
    nonword = sum(1 for c in s if not (c.isalnum() or c.isspace() or c in ".,:;/()-%°&+#"))
    if nonword / len(s) > 0.35:
        return True
    vr = sum(1 for c in letters if c in _VOWELS) / len(letters)
    if vr < 0.14 or vr > 0.88:
        return True
    toks = s.split()
    if toks and sum(1 for t in toks if _token_bad(t)) / len(toks) >= 0.4:
        return True
    for tok in toks:
        if len(tok) > 28 and sum(c.isalpha() for c in tok) > 15:
            return True
    return False


def clean_text(text: str) -> str:
    """Chuẩn hóa + lọc nhiễu OCR: bỏ ký tự điều khiển, gộp khoảng trắng, loại dòng rác."""
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    lines = [ln for ln in text.split("\n") if not _is_gibberish(ln)]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


@dataclass
class IngestStats:
    files_seen: int = 0
    files_indexed: int = 0
    files_skipped_dup: int = 0
    files_skipped_done: int = 0
    files_skipped_obsolete: int = 0
    files_skipped_oldver: int = 0
    files_empty: int = 0
    chunks_added: int = 0


# ─────────────────────────── QUÉT THỬ (dry-run) ───────────────────────────
def scan_folder(root: str | Path, max_size_mb: float | None = None) -> dict:
    """Chỉ đếm, KHÔNG index. Báo cáo số file theo định dạng, dung lượng, ước lượng chunk/thời gian."""
    records = crawl_folder(root)
    by_ext: dict[str, dict] = {}
    total_kb = 0
    skip_big = 0
    for r in records:
        if max_size_mb and r.size_kb / 1024 > max_size_mb:
            skip_big += 1
            continue
        d = by_ext.setdefault(r.ext, {"count": 0, "size_kb": 0})
        d["count"] += 1
        d["size_kb"] += r.size_kb
        total_kb += r.size_kb
    # Ước lượng: ~1 chunk / 2KB text; embed ~15ms/chunk (MiniLM CPU) hoặc ~60ms (BGE)
    est_chunks = int(total_kb * 1024 / 2048)
    est_min_light = est_chunks * 0.015 / 60
    est_min_bge = est_chunks * 0.060 / 60
    return {
        "files": sum(v["count"] for v in by_ext.values()),
        "total_gb": round(total_kb / 1024 / 1024, 2),
        "by_ext": by_ext,
        "skipped_too_big": skip_big,
        "est_chunks": est_chunks,
        "est_embed_min_light": round(est_min_light, 1),
        "est_embed_min_bge": round(est_min_bge, 1),
    }


def print_scan(root: str | Path, max_size_mb: float | None = None):
    s = scan_folder(root, max_size_mb)
    print(f"\n─── QUÉT THỬ: {root} ───")
    print(f"  Tổng: {s['files']} file hợp lệ · {s['total_gb']} GB")
    if s["skipped_too_big"]:
        print(f"  (bỏ {s['skipped_too_big']} file > {max_size_mb}MB)")
    print("  Theo định dạng:")
    for ext, v in sorted(s["by_ext"].items(), key=lambda x: -x[1]["size_kb"]):
        print(f"    {ext:6} {v['count']:>6} file  ·  {v['size_kb']/1024/1024:.2f} GB")
    print(f"  Ước lượng: ~{s['est_chunks']:,} đoạn (chunk)")
    print(f"  Thời gian embed (ước tính): ~{s['est_embed_min_light']} phút (MiniLM) / ~{s['est_embed_min_bge']} phút (BGE-M3)")
    print("  * Chưa index gì cả — chỉ đếm để anh quyết định phạm vi.")
    return s


# ─────────────────────────── Chuẩn bị 1 FILE (chưa embed) ───────────────────────────
_DEPT_CODES = {"MR", "MX", "PD", "QA", "EH", "SC", "SM", "HR", "GA", "IT",
               "AC", "BD", "WH", "PC", "IE", "FE", "QMR", "BOD"}
_DEPT_FROM_CODE = re.compile(r"^(?:QM|SP|WI|FR|SD|JD|SSOP)-([A-Z]{2,4})-\d+$", re.I)


def _dept_from_code(code: str) -> str:
    """FR-QA-01 -> 'QA'. Rỗng nếu mã không hợp lệ (để bên gọi dùng phương án dự phòng)."""
    m = _DEPT_FROM_CODE.match((code or "").strip().upper())
    return m.group(1).upper() if m and m.group(1).upper() in _DEPT_CODES else ""


def _prepare_file(path, department, tag, seen_hashes, stats):
    """Trích xuất→làm sạch→dedup→chunk→build ids/metas. UPSERT xóa bản cũ. KHÔNG embed.
    Trả về (ids, chunks, metas) hoặc None nếu bỏ (rỗng/trùng)."""
    path = Path(path)
    text = clean_text(load_text(path))
    if not text:
        stats.files_empty += 1
        return None

    h = content_hash(text)
    if seen_hashes is not None:
        if h in seen_hashes:
            stats.files_skipped_dup += 1
            return None
        seen_hashes.add(h)

    chunks = chunk_text(text)
    if not chunks:
        stats.files_empty += 1
        return None

    title, tags = path.stem, ""
    if tag:
        try:
            from ingestion.tagging import auto_tag
            ai = auto_tag(text)
            title = ai.get("title") or title
            tags = ",".join(ai.get("tags", []))
        except Exception:
            pass

    # Bóc metadata ISO/QMS từ mã + tên + nội dung
    from ingestion.metadata import parse_doc_meta
    md = parse_doc_meta(path.name, text)
    if md["status"] == "obsolete":        # phát hiện thu hồi qua nội dung → bỏ
        stats.files_skipped_obsolete += 1
        return None

    # Phòng ban: ƯU TIÊN suy từ mã tài liệu, KHÔNG tin tên thư mục.
    # Lý do: cấu trúc thật là "5. QA/SP/..." nên suy từ thư mục sẽ lấy nhầm
    # tầng con ("SP" là LOẠI tài liệu) thay vì tầng phòng ban ("QA") — làm hỏng
    # toàn bộ phân quyền RBAC vốn lọc theo phòng ban.
    department = _dept_from_code(md["doc_code"]) or department

    delete_document(str(path))            # UPSERT: thay sạch bản cũ của file này
    sid = _doc_id(str(path))
    ids = [f"{sid}::{i}" for i in range(len(chunks))]
    metas = [{"source_path": str(path), "filename": path.name, "title": title,
              "department": department, "tags": tags, "content_hash": h,
              "doc_code": md["doc_code"], "doc_type": md["doc_type"],
              "iso_standard": md["iso_standard"], "version": md["version"],
              "status": "effective"} for _ in chunks]
    return ids, chunks, metas


def _flush(buf_ids, buf_chunks, buf_metas):
    """Embed + ghi cả LÔ vào ChromaDB (nhồi batch → nhanh hơn nhiều so với từng file)."""
    if not buf_chunks:
        return
    add_chunks(buf_ids, embed_texts(buf_chunks), buf_chunks, buf_metas)


def ingest_file(path: str | Path, department: str = "", *, seen_hashes: set | None = None,
                tag: bool = False, stats: IngestStats | None = None) -> int:
    """Nạp 1 file (đơn lẻ) — dùng cho CLI 1 file."""
    stats = stats or IngestStats()
    prepared = _prepare_file(path, department, tag, seen_hashes, stats)
    if not prepared:
        return 0
    ids, chunks, metas = prepared
    _flush(ids, chunks, metas)
    stats.files_indexed += 1
    stats.chunks_added += len(chunks)
    return len(chunks)


# ─────────────────────────── Nạp cả THƯ MỤC ───────────────────────────
import json

MANIFEST = Path(settings.persist_dir).parent / "ingest_manifest.json"


def _load_manifest() -> dict:
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_manifest(m: dict):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")


def ingest_folder(root: str | Path, department: str = "", *, reset: bool = False,
                  tag: bool = False, resume: bool = False, max_size_mb: float | None = None,
                  save_every: int = 500, batch_size: int = 128,
                  rebuild_bm25: bool = True) -> IngestStats:
    """Đọc → xử lý → INSERT ChromaDB theo LÔ. Chịu được hàng chục ngàn file / hàng ngàn thư mục.

    - batch_size: gom N chunk mới embed + ghi 1 lần (nhồi batch → nhanh hơn nhiều)
    - resume: bỏ file đã index (theo mtime) → dừng/tiếp bất cứ lúc nào
    - progress: in tiến độ theo % để biết chạy tới đâu
    """
    stats = IngestStats()
    seen: set[str] = set()

    if reset:
        col = get_collection()
        existing = col.get()
        if existing["ids"]:
            col.delete(ids=existing["ids"])
        print(f"[pipeline] reset: xóa {len(existing['ids'])} chunk cũ")
        if MANIFEST.exists():
            MANIFEST.unlink()

    manifest = _load_manifest() if resume else {}
    print(f"[pipeline] đang quét thư mục '{root}'…")
    records = crawl_folder(root)
    stats.files_seen = len(records)

    # ── Giải quyết phiên bản: chỉ giữ bản HIỆU LỰC MỚI NHẤT mỗi mã tài liệu ──
    # Đọc NHANH phần đầu mỗi file để bóc mã/phiên bản/trạng thái (kể cả khi tên file không chuẩn).
    from ingestion.metadata import parse_doc_meta, resolve_effective
    from ingestion.loader import load_header
    print(f"[pipeline] đọc tiêu đề {len(records)} file để bóc mã ISO…")
    items = []
    for r in records:
        try:
            header = load_header(r.path)
        except Exception:
            header = ""
        items.append({"record": r, "meta": parse_doc_meta(r.filename, header)})
    keep, dropped = resolve_effective(items)
    keep_paths = {it["record"].path for it in keep}
    for it in dropped:
        if "thu hồi" in it.get("drop_reason", ""):
            stats.files_skipped_obsolete += 1
        else:
            stats.files_skipped_oldver += 1
    if dropped:
        print(f"[pipeline] lọc phiên bản: bỏ {stats.files_skipped_obsolete} bản thu hồi, "
              f"{stats.files_skipped_oldver} bản cũ (giữ bản mới nhất)")
    records = [it["record"] for it in keep]
    total = len(records)
    print(f"[pipeline] {total} file cần index (sau lọc phiên bản) · batch={batch_size}")

    buf_ids, buf_chunks, buf_metas = [], [], []

    def flush():
        if buf_chunks:
            _flush(buf_ids, buf_chunks, buf_metas)
            buf_ids.clear(); buf_chunks.clear(); buf_metas.clear()

    processed = 0
    for r in records:
        processed += 1
        if max_size_mb and r.size_kb / 1024 > max_size_mb:
            continue
        if resume and manifest.get(r.path, {}).get("mtime") == r.modified:
            stats.files_skipped_done += 1
            continue

        dept = department or r.department
        try:
            prepared = _prepare_file(r.path, dept, tag, seen, stats)
            if prepared:
                ids, chunks, metas = prepared
                buf_ids += ids; buf_chunks += chunks; buf_metas += metas
                stats.files_indexed += 1
                stats.chunks_added += len(chunks)
                manifest[r.path] = {"mtime": r.modified, "chunks": len(chunks)}
                if len(buf_chunks) >= batch_size:      # đầy lô → embed + ghi
                    flush()
        except Exception as e:
            print(f"  ✗ {r.filename}: {str(e)[:80]}")

        # Tiến độ + lưu manifest định kỳ
        if processed % save_every == 0 or processed == total:
            flush()
            if resume:
                _save_manifest(manifest)
            pct = processed * 100 // max(total, 1)
            print(f"  … {pct:3d}%  ({processed}/{total} file · {stats.chunks_added} chunk · "
                  f"bỏ {stats.files_skipped_done} đã có, {stats.files_skipped_dup} trùng)")

    flush()
    if resume:
        _save_manifest(manifest)

    if rebuild_bm25:
        col = get_collection().get(include=["documents", "metadatas"])
        if col["ids"]:
            build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])
        print(f"[pipeline] BM25 dựng lại từ {len(col['ids'])} chunk trong ChromaDB")
    return stats


def _ping_reindex():
    """Báo engine (nếu đang chạy) nạp lại BM25. Bỏ qua nếu không gọi được."""
    import os
    url = os.environ.get("ENGINE_URL", "http://localhost:8000")
    try:
        import requests
        requests.post(f"{url}/reindex", timeout=10)
    except Exception:
        pass


def prune_missing(root: str | Path) -> int:
    """Xóa chunk của file đã bị xóa khỏi thư mục (đồng bộ DB với đĩa)."""
    root = str(Path(root).resolve())
    col = get_collection().get(include=["metadatas"])
    paths = {m.get("source_path", "") for m in (col["metadatas"] or [])}
    removed = 0
    for sp in paths:
        if sp and sp.startswith(root) and not Path(sp).exists():
            delete_document(sp)
            removed += 1
            print(f"  🗑️  prune (file đã xóa): {Path(sp).name}")
    return removed


def watch_folder(root: str | Path, interval: int = 30, department: str = "",
                 max_size_mb: float | None = None, prune: bool = True):
    """Theo dõi thư mục: cứ mỗi `interval` giây quét & nạp file mới/sửa, dọn file đã xóa.
    Dừng bằng Ctrl+C. Phù hợp folder chung ai cũng thả file vào.
    """
    import time
    print(f"[watch] Theo dõi '{root}' mỗi {interval}s (Ctrl+C để dừng)…")
    try:
        while True:
            s = ingest_folder(root, department, resume=True, max_size_mb=max_size_mb,
                              rebuild_bm25=False)   # để engine tự nạp lại qua /reindex
            if prune:
                n = prune_missing(root)
                if n: print(f"[watch] đã dọn {n} file bị xóa")
            new = s.files_indexed
            if new:
                _ping_reindex()   # báo engine nạp lại BM25 để tìm kiếm từ khóa cập nhật ngay
                print(f"[watch] ✓ cập nhật {new} file mới/sửa lúc {time.strftime('%H:%M:%S')}")
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[watch] Đã dừng.")


def _print_stats(s: IngestStats):
    print("\n─── KẾT QUẢ NẠP ───")
    print(f"  File quét:        {s.files_seen}")
    print(f"  File đã index:    {s.files_indexed}")
    print(f"  Bỏ (đã index):    {s.files_skipped_done}")
    print(f"  Bỏ (thu hồi):     {s.files_skipped_obsolete}")
    print(f"  Bỏ (bản cũ):      {s.files_skipped_oldver}")
    print(f"  Bỏ (trùng lặp):   {s.files_skipped_dup}")
    print(f"  Bỏ (rỗng):        {s.files_empty}")
    print(f"  Tổng chunk thêm:  {s.chunks_added}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Nạp dữ liệu vào Vector DB")
    ap.add_argument("path", help="Đường dẫn thư mục hoặc file (đọc trực tiếp, kể cả ổ cứng rời /Volumes/…)")
    ap.add_argument("--department", default="", help="Gán phòng ban (mặc định suy từ thư mục)")
    ap.add_argument("--reset", action="store_true", help="Xóa toàn bộ kho trước khi nạp")
    ap.add_argument("--resume", action="store_true", help="Bỏ qua file đã index (chạy lại kho lớn không làm lại từ đầu)")
    ap.add_argument("--tag", action="store_true", help="Tự sinh tag/tiêu đề bằng LLM (chậm hơn)")
    ap.add_argument("--scan", action="store_true", help="CHỈ quét đếm & ước lượng, KHÔNG index")
    ap.add_argument("--prune", action="store_true", help="Xóa chunk của file đã bị xóa khỏi thư mục")
    ap.add_argument("--watch", type=int, default=0, metavar="GIÂY",
                    help="Theo dõi thư mục, tự nạp file mới/sửa mỗi N giây (Ctrl+C dừng)")
    ap.add_argument("--max-size", type=float, default=None, help="Bỏ file lớn hơn N MB")
    ap.add_argument("--batch", type=int, default=128, help="Số chunk gom mỗi lô embed (mặc định 128)")
    args = ap.parse_args()

    p = Path(args.path)
    if args.scan:
        print_scan(p, args.max_size)
    elif args.watch:
        watch_folder(p, args.watch, args.department, args.max_size)
    elif p.is_dir():
        # --prune là BỔ TRỢ, không phải hành động thay thế: đồng bộ index với
        # thư mục nghĩa là vừa gỡ bản đã bị thu hồi vừa nạp bản mới ban hành.
        # Nếu prune chạy rồi thoát, lịch chạy đêm sẽ chỉ xoá dần mà không bao
        # giờ thêm — index teo lại trong im lặng.
        if args.prune:
            n = prune_missing(p); print(f"Đã dọn {n} file mồ côi.")
        _print_stats(ingest_folder(p, args.department, reset=args.reset, tag=args.tag,
                                   resume=args.resume, max_size_mb=args.max_size, batch_size=args.batch))
    elif args.prune:
        n = prune_missing(p); print(f"Đã dọn {n} file mồ côi.")
    else:
        st = IngestStats(); st.files_seen = 1
        seen: set[str] = set()
        n = ingest_file(p, args.department, seen_hashes=seen, tag=args.tag, stats=st)
        col = get_collection().get(include=["documents", "metadatas"])
        build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])
        _print_stats(st)
