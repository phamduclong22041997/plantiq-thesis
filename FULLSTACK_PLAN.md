# PlantIQ — FULL-STACK PLAN

> Dự án kép: **luận văn tốt nghiệp** (scope nhỏ, data SOP) + **sản phẩm công ty** (production).
> Kiến trúc 3 tầng dùng chung 1 lõi Python RAG.

---

## 1. KIẾN TRÚC TỔNG THỂ

```
┌─────────────┐   HTTP/WS   ┌──────────────┐   HTTP    ┌─────────────────────┐
│  Angular    │────────────▶│  Node.js API │──────────▶│  Python Engine      │
│  (web/)     │◀────────────│  (api/)      │◀──────────│  (engine/)          │
└─────────────┘             └──────────────┘           └─────────────────────┘
   Production UI              BFF / Gateway              RAG + LLM + async
   - chat, sources            - auth, session            - ingestion pipeline
   - upload, dashboard        - rate limit, log          - hybrid retrieval
   - streaming answer         - stream proxy             - Ollama/Qwen, BGE-M3
                                                          - Chroma, BM25
```

**Nguyên tắc phân tầng:**
- **engine/ (Python)** = mọi thứ AI/nặng: embedding, retrieval, rerank, LLM, indexing bất đồng bộ. LÕI luận văn.
- **api/ (Node.js)** = cổng vào: xác thực, phiên, giới hạn, log, proxy streaming từ engine → web.
- **web/ (Angular)** = giao diện người dùng cuối.

---

## 2. MONOREPO STRUCTURE (đích)

```
PlantIQ/
├── engine/                 # Python RAG (code hiện tại chuyển vào đây)
│   ├── ingestion/ indexing/ retrieval/ serving/ prompts/ evaluation/
│   ├── scripts/ tests/ data/ config.py requirements.txt
│   └── serving/api.py      # FastAPI nội bộ (engine API)
├── api/                    # Node.js (Express/NestJS) - BFF
│   ├── src/  package.json
│   └── routes: /auth /ask /ask/stream /documents /health
├── web/                    # Angular
│   ├── src/app/  package.json
│   └── features: chat, sources, upload, admin
├── docker-compose.yml      # engine + api + web + ollama + chromadb
└── docs/                   # API contract, kiến trúc
```

---

## 3. TECH STACK

| Tầng | Công nghệ | Ghi chú |
|------|-----------|---------|
| Engine | Python 3.12, FastAPI, BGE-M3, ChromaDB, rank-bm25, Ollama/Qwen2.5, RAGAS | CPU-only (Mac test light, server bge) |
| Async | FastAPI BackgroundTasks / Celery + Redis | cho indexing 1TB, embedding lô lớn |
| API | Node.js 20, NestJS (hoặc Express), JWT auth | BFF, stream SSE/WebSocket |
| Web | Angular 17+, TypeScript, RxJS | SPA, streaming answer |
| Hạ tầng | Docker Compose, VM Ubuntu (server R740) | on-premise |

---

## 4. API CONTRACT (engine ⇄ api ⇄ web)

```
POST /ask            { question, department? }        → { answer, sources[] }
POST /ask/stream     { question, department? }        → text/event-stream (token)
POST /documents      (upload)                          → { job_id }        (async index)
GET  /documents/:id  status                            → { status, progress }
GET  /health                                           → { status, indexed_chunks }
POST /auth/login     { user, pass }                    → { token }
```
> Node giữ nguyên contract, chỉ thêm auth/session; engine expose contract lõi qua FastAPI.

---

## 5. LỘ TRÌNH PHÁT TRIỂN (theo ưu tiên deadline luận văn)

### PHASE A — Engine vững (ƯU TIÊN, cho luận văn)  🎓
- [x] RAG core chạy end-to-end (đã xong)
- [ ] Chuyển code vào `engine/`
- [ ] Async indexing (BackgroundTasks/Celery) cho lô lớn
- [ ] Hoàn thiện FastAPI: /ask, /ask/stream, /documents, /health
- [ ] Kết nối nguồn thật: SQL Server (pyodbc), MongoDB (pymongo)
- [ ] **Bộ đánh giá + chạy thực nghiệm SOP → Chương 6 report**  ← đường găng thesis

### PHASE B — Node.js API (BFF)  🏢
- [ ] Scaffold NestJS/Express trong `api/`
- [ ] JWT auth + session
- [ ] Proxy /ask, /ask/stream tới engine (SSE/WebSocket streaming)
- [ ] Rate limit, logging, error handling
- [ ] RBAC: kiểm quyền trước khi gọi engine

### PHASE C — Angular Web  🏢
- [ ] Scaffold Angular trong `web/`
- [ ] Trang Chat (hỏi–đáp, hiển thị nguồn, streaming)
- [ ] Trang Upload tài liệu (async, xem tiến độ index)
- [ ] Trang Admin/Dashboard (thống kê, quản lý nguồn)
- [ ] Auth flow (login, token)

### PHASE D — Tích hợp & triển khai
- [ ] docker-compose: engine + api + web + ollama + chromadb
- [ ] Deploy lên VM Ubuntu (server R740)
- [ ] CI/CD (GitHub Actions) — production

---

## 6. RANH GIỚI LUẬN VĂN vs CÔNG TY

| Hạng mục | Luận văn (thesis) | Công ty (production) |
|----------|:---:|:---:|
| Python Engine (RAG) | ✅ TRỌNG TÂM (đánh giá Ch.6) | ✅ |
| Data | Nhỏ: SOP/ISO/GMP/bảo trì | Đầy đủ ~1TB, đa nguồn |
| Model | Qwen 3B (CPU) | 3B/7B, có thể GPU |
| Node API | Mô tả (deployment) | ✅ Xây đầy đủ |
| Angular | Demo (nếu kịp) | ✅ Xây đầy đủ |
| Đánh giá RAGAS/IR | ✅ Bắt buộc | Tuỳ chọn |

> **Luận văn chỉ cần Phase A** (engine + đánh giá). Phase B/C/D là giá trị cho công ty,
> mô tả trong report như "system/deployment architecture", làm song song/sau.

---

## 7. MILESTONES
- **M1** ✅ Engine RAG chạy (đã đạt)
- **M2** Engine + async + nguồn thật + Chương 6 (thesis xong phần cốt lõi)
- **M3** Node API + Angular (full-stack demo)
- **M4** Deploy production trên server công ty

## 8. THỨ TỰ KHUYẾN NGHỊ
**Phase A trước** (thesis deadline gần) → **B → C** (song song sau) → **D** (deploy).
Không làm Angular/Node trước khi engine + đánh giá xong, kẻo loãng trọng tâm luận văn.
