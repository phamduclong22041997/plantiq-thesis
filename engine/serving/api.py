"""FastAPI: endpoint hỏi-đáp (thường + streaming) + healthcheck + metrics."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from serving import rag

import os
import re

from fastapi.staticfiles import StaticFiles
from pathlib import Path

app = FastAPI(title="PlantIQ", version="0.1.0")


# Ảnh trang tài liệu đã kết xuất. Thư mục này nằm trong /app/data nên được
# gắn từ /data ngoài host — ảnh sống qua các lần dựng lại image.
_PAGES = Path(__file__).parent.parent / "data" / "page_cache"
_PAGES.mkdir(parents=True, exist_ok=True)
app.mount("/pages", StaticFiles(directory=str(_PAGES)), name="pages")


@app.on_event("startup")
def _build_bm25_on_startup():
    """Nạp BM25 từ các chunk đã index trong ChromaDB (BM25 in-memory, dựng lúc start)."""
    try:
        from indexing.vectorstore import get_collection
        from retrieval.hybrid import build_bm25
        col = get_collection().get(include=["documents", "metadatas"])
        corpus = [{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])]
        if corpus:
            build_bm25(corpus)
            print(f"[startup] BM25 built from {len(corpus)} chunks")
    except Exception as e:
        print(f"[startup] BM25 skip: {e}")


class Turn(BaseModel):
    role: str
    content: str


class AskRequest(BaseModel):
    question: str
    departments: list[str] | None = None   # RBAC: phòng ban được phép (None = admin, xem tất cả)
    history: list[Turn] | None = None      # vài lượt hội thoại gần nhất (nhớ ngữ cảnh)
    doc_types: list[str] | None = None      # lọc theo loại tài liệu (SP/WI/GMP/Form/Manual…)


class DocRequest(BaseModel):
    title: str
    text: str
    department: str | None = "Production"


@app.post("/documents")
def add_document(doc: DocRequest):
    """Nạp 1 tài liệu (text) vào kho: chunk -> embed -> ChromaDB, rồi dựng lại BM25."""
    from ingestion.chunking import chunk_text
    from indexing.embeddings import embed_texts
    from indexing.vectorstore import add_chunks, get_collection, count
    from retrieval.hybrid import build_bm25

    chunks = chunk_text(doc.text)
    if not chunks:
        return {"ok": False, "error": "empty document"}
    ids = [f"upload::{doc.title}::{i}" for i in range(len(chunks))]
    metas = [{"source_path": doc.title, "filename": doc.title, "department": doc.department or ""} for _ in chunks]
    add_chunks(ids, embed_texts(chunks), chunks, metas)
    # dựng lại BM25 từ toàn bộ KB
    col = get_collection().get(include=["documents", "metadatas"])
    build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])
    return {"ok": True, "added_chunks": len(chunks), "total_chunks": count()}


class ModeRequest(BaseModel):
    strict: bool


@app.get("/mode")
def get_mode():
    return {"strict": rag.get_strict()}


@app.post("/mode")
def set_mode(req: ModeRequest):
    rag.set_strict(req.strict)
    return {"strict": rag.get_strict()}


@app.post("/reindex")
def reindex_bm25():
    """Nạp lại BM25 từ ChromaDB — gọi sau khi pipeline (tiến trình khác) thêm/sửa/xóa tài liệu."""
    from indexing.vectorstore import get_collection, count
    from retrieval.hybrid import build_bm25
    col = get_collection().get(include=["documents", "metadatas"])
    if col["ids"]:
        build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])
    return {"ok": True, "chunks": count()}


class FeedbackRequest(BaseModel):
    question: str
    rating: str                 # 'up' | 'down'
    good_source: str | None = ""
    answer: str | None = ""


@app.post("/feedback")
def submit_feedback(req: FeedbackRequest):
    """Ghi phản hồi 👍/👎 (learning loop). Tính embedding câu hỏi để FAQ/boost dùng lại."""
    from serving import feedback
    from indexing.embeddings import embed_query
    qv = embed_query(req.question)
    feedback.record(req.question, req.rating, req.good_source or "", req.answer or "",
                    q_emb=(qv.tolist() if hasattr(qv, "tolist") else list(qv)))
    return {"ok": True, **feedback.stats()}


@app.get("/feedback/stats")
def feedback_stats():
    from serving import feedback
    return feedback.stats()


@app.get("/feedback/export")
def feedback_export():
    """Cấp 3: xuất cặp (query, nguồn đúng) để fine-tune reranker."""
    from serving import feedback
    return {"pairs": feedback.export_training_pairs()}


@app.get("/chunks")
def browse_chunks(limit: int = 50, offset: int = 0, q: str = ""):
    """Duyệt các chunk trong ChromaDB (tool xem database). Lọc theo từ khóa q nếu có."""
    from indexing.vectorstore import get_collection
    col = get_collection().get(include=["documents", "metadatas"])
    rows = []
    for cid, doc, meta in zip(col["ids"], col["documents"], col["metadatas"]):
        rows.append({"id": cid, "text": doc or "", "meta": meta or {}})
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r["text"].lower() or ql in str(r["meta"]).lower()]
    total = len(rows)
    page = [{"id": r["id"], "preview": r["text"][:400],
             "doc_code": r["meta"].get("doc_code", ""), "doc_type": r["meta"].get("doc_type", ""),
             "department": r["meta"].get("department", ""), "version": r["meta"].get("version", ""),
             "filename": r["meta"].get("filename", "")} for r in rows[offset:offset + limit]]
    return {"total": total, "chunks": page}


@app.get("/feedback/list")
def feedback_list(limit: int = 50):
    """Danh sách phản hồi gần nhất (tool xem database)."""
    from serving import feedback
    items = feedback._load()[-limit:][::-1]
    return {"items": [{"ts": d.get("ts"), "question": d.get("question"),
                       "rating": d.get("rating"), "good_source": d.get("good_source")} for d in items]}


@app.get("/documents")
def list_documents():
    """Danh sách tài liệu đã nạp (gom theo source_path)."""
    from indexing.vectorstore import list_documents
    return {"documents": list_documents()}


class DeleteRequest(BaseModel):
    source_path: str


@app.delete("/documents")
def delete_document(req: DeleteRequest):
    """Xóa 1 tài liệu + dựng lại BM25 từ phần còn lại."""
    from indexing.vectorstore import delete_document, get_collection
    from retrieval.hybrid import build_bm25
    remaining = delete_document(req.source_path)
    col = get_collection().get(include=["documents", "metadatas"])
    corpus = [{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])]
    build_bm25(corpus) if corpus else None
    return {"ok": True, "total_chunks": remaining}


@app.get("/documents/file")
def document_file(code: str):
    """Tải TỆP GỐC của tài liệu kiểm soát.

    Công nhân cần cầm bản hướng dẫn ra chuyền, hoặc mở trên máy tính bảng.
    Trả đúng tệp đã được phê duyệt, không phải bản in lại từ câu trả lời —
    bản in lại không có giá trị khi đánh giá ISO.
    """
    from fastapi.responses import FileResponse
    from indexing.vectorstore import get_collection

    col = get_collection()
    d = col.get(where={"doc_code": code.upper()}, include=["metadatas"], limit=1)
    if not d["metadatas"]:
        raise HTTPException(404, f"Không có tài liệu {code} trong kho.")
    src = Path((d["metadatas"][0] or {}).get("source_path", ""))

    # Chốt chặn: chỉ phục vụ tệp NẰM TRONG thư mục tài liệu. Đường dẫn lấy từ
    # database chứ không từ người dùng, nhưng vẫn kiểm tra — một bản ghi hỏng
    # hoặc bị sửa sẽ không biến endpoint này thành cửa đọc mọi tệp trên máy.
    root = Path(os.environ.get("ISO_DIR", "/data/iso")).resolve()
    try:
        real = src.resolve()
        real.relative_to(root)
    except (ValueError, OSError):
        raise HTTPException(403, "Tệp nằm ngoài thư mục tài liệu.")
    if not real.is_file():
        raise HTTPException(404, f"Không tìm thấy tệp gốc của {code}.")

    # Tên tệp tải về phải tự nói nó là gì. Tên trên đĩa thường là chuỗi
    # quét từ máy scan ("SKM_C25824070911300.pdf") — tải mươi tài liệu về
    # là không còn phân biệt được tệp nào với tệp nào.
    from serving.rag import _reg_name
    nice = _reg_name(code)
    if nice:
        safe = re.sub(r'[\\/:*?"<>|\r\n]+', " ", nice).strip()
        if len(safe) > 90:
            # Cắt ở ranh giới TỪ. Cắt giữa chữ cho ra "...machine in F.pdf",
            # nhìn như tệp hỏng chứ không như tên bị rút gọn.
            safe = safe[:90].rsplit(" ", 1)[0].rstrip(" ,-")
        name = f"{code.upper()} - {safe}{real.suffix}"
    else:
        name = real.name
    return FileResponse(str(real), filename=name)


@app.get("/figures")
def figures(code: str, figs: str = "", pages: str = "", q: str = ""):
    """Kết xuất TRANG GỐC của tài liệu để người dùng xem hình ảnh thật.

    Không sinh hình bằng AI: tài liệu hướng dẫn chứa ảnh chụp thiết bị thật,
    công nhân cần nhìn đúng cái máy của mình.
    """
    from indexing.vectorstore import get_collection
    from serving.figures import render

    col = get_collection()
    d = col.get(where={"doc_code": code.upper()}, include=["metadatas"], limit=1)
    if not d["metadatas"]:
        return {"ok": False, "images": [],
                "reason": f"Không có tài liệu {code} trong kho."}
    src = (d["metadatas"][0] or {}).get("source_path", "")

    def _nums(x):
        return [int(v) for v in x.split(",") if v.strip().isdigit()]

    # Nếu câu trả lời không nhắc số hình nào (chuyện thường gặp), tìm trang
    # nguồn theo chính nội dung các đoạn văn đã dùng để trả lời. Lấy đoạn
    # bằng truy hồi lại chính câu hỏi — rẻ hơn nhiều so với bắt giao diện
    # gửi kèm toàn bộ văn bản ngữ cảnh.
    snippets = []
    if q and not _nums(figs) and not _nums(pages):
        try:
            from retrieval.hybrid import hybrid_search
            snippets = [c.get("text", "") for c in hybrid_search(q)
                        if (c.get("meta") or {}).get("doc_code", "").upper()
                        == code.upper()][:3]
        except Exception:
            snippets = []

    return render(src, code.upper(), figures=_nums(figs),
                  pages=_nums(pages), snippets=snippets)


@app.get("/admin/overview")
def admin_overview(missing_limit: int = 200):
    """Số liệu quản lý, trọng tâm là đối soát index với sổ đăng ký ISO."""
    from serving.overview import overview
    return overview(missing_limit=missing_limit)


@app.get("/health")
def health():
    from indexing.vectorstore import count
    from config import settings
    llm_model = settings.openai_model if settings.llm_backend == "openai" else settings.llm_model
    try:
        return {
            "status": "ok",
            "indexed_chunks": count(),
            "llm_backend": settings.llm_backend,
            "llm_model": llm_model,
            "embed_backend": settings.embed_backend,
            "strict": rag.get_strict(),
        }
    except Exception as e:
        return {"status": "degraded", "error": str(e)}


def _history(req: AskRequest) -> list[dict] | None:
    return [t.model_dump() for t in req.history] if req.history else None


@app.post("/ask")
def ask(req: AskRequest):
    ans = rag.ask(req.question, departments=req.departments, history=_history(req), doc_types=req.doc_types)
    return {"answer": ans.text, "sources": ans.sources}


@app.post("/ask/stream")
def ask_stream(req: AskRequest):
    """Stream: dòng đầu là JSON nguồn (kết bằng ký tự \\f), sau đó là các token trả lời."""
    import json
    gen, sources = rag.ask_stream(req.question, departments=req.departments, history=_history(req), doc_types=req.doc_types)

    def _emit():
        yield json.dumps({"sources": sources}, ensure_ascii=False) + "\f"
        got = False
        try:
            for tok in gen:
                got = True
                yield tok
        except Exception as e:
            if not got:
                # Dự phòng: chưa ra chữ nào (thường do 503 lúc mở stream) → sinh KHÔNG streaming
                try:
                    ans = rag.ask(req.question, departments=req.departments, history=_history(req))
                    yield ans.text
                    return
                except Exception as e2:
                    e = e2
            yield f"\n\n⚠️ Máy chủ AI đang bận ({type(e).__name__}). Vui lòng thử lại."
    return StreamingResponse(_emit(), media_type="text/plain; charset=utf-8")
