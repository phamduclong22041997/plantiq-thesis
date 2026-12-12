# PlantIQ — Hướng dẫn chạy Full-Stack

Kiến trúc: **Angular (web) → Node API (BFF) → Python Engine (RAG)** + Ollama + ChromaDB.

## Yêu cầu (đã cài trên máy dev)
- Python 3.12 + venv ở `engine/.venv`
- Node.js (brew) ở `/usr/local/opt/node/bin`
- Ollama (server) + model `qwen2.5:1.5b-instruct`

---

## Chạy thủ công (3 terminal)

### 1) Ollama (LLM server)
```bash
ollama serve                       # nếu chưa chạy
ollama pull qwen2.5:1.5b-instruct  # 1 lần
```

### 2) Engine — Python RAG (port 8000)
```bash
cd engine
export EMBED_BACKEND=light LLM_MODEL=qwen2.5:1.5b-instruct OLLAMA_HOST=http://localhost:11434
# Index dữ liệu mẫu (1 lần)
PYTHONPATH=. ./.venv/bin/python scripts/run_index.py --source data/sample --no-tag
# Chạy API engine
PYTHONPATH=. ./.venv/bin/python -m uvicorn serving.api:app --host 127.0.0.1 --port 8000
```

### 3) Node API — BFF (port 3000)
```bash
cd api
export PATH="/usr/local/opt/node/bin:$PATH"
ENGINE_URL=http://localhost:8000 PORT=3000 node src/server.js
```

### 4) Angular — Web UI (port 4200)
```bash
cd web
export PATH="/usr/local/opt/node/bin:$PATH"
npx ng serve        # mở http://localhost:4200
```

→ Mở trình duyệt `http://localhost:4200`, gõ câu hỏi (vd "Quy trình vệ sinh máy E-201?").
Luồng: Web → Node(:3000) → Engine(:8000) → Ollama → trả lời có trích dẫn.

---

## Cấu hình Mac (nhẹ) vs Server (nặng)
| | Mac (test logic) | Server (production) |
|---|---|---|
| `EMBED_BACKEND` | `light` (MiniLM) | `bge` (BGE-M3) |
| `LLM_MODEL` | `qwen2.5:1.5b-instruct` | `qwen2.5:3b-instruct` (hoặc 7b) |
| Reranker | bỏ (light) | BGE-reranker-v2-m3 |

Đổi trong `engine/.env`.

---

## Kiểm tra nhanh (không cần UI)
```bash
curl http://localhost:3000/health
curl -X POST http://localhost:3000/ask -H "Content-Type: application/json" \
  -d '{"question":"Nhật ký vệ sinh ghi vào biểu mẫu nào?"}'
```

## Trạng thái
- Engine ✅ · Node API ✅ · Angular ✅ (walking skeleton chạy end-to-end)
- TODO tiếp: async indexing, auth JWT thật, trang Upload/Admin (Angular), docker-compose full.
