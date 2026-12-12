# Triển khai PlantIQ bằng Docker (on-premise)

Đóng gói trọn bộ 4 dịch vụ, chạy trên server (Dell R740 · CPU) chỉ với vài lệnh.

```
web (nginx :80)  →  api (Node BFF :3000)  →  engine (Python RAG :8000)  →  ollama (Qwen :11434)
```

## Yêu cầu
- Docker Engine + Docker Compose v2 (`docker compose version`)
- Server CPU, RAM ≥ 16GB (khuyến nghị 32GB+ cho BGE-M3 + Qwen 7B)

## Các bước

```bash
cd PlantIQ

# 1. Cấu hình
cp .env.example .env
#   Mở .env: đổi JWT_SECRET, chọn LLM_BACKEND (ollama | openai), model…

# 2. Build & chạy toàn bộ
docker compose up -d --build

# 3. (Chỉ lần đầu, nếu dùng Ollama on-premise) kéo model LLM về
docker compose --profile init up ollama-pull
#   Xong sẽ tự tắt. Đổi model bằng biến LLM_MODEL trong .env.

# 4. Mở trình duyệt
#   http://<IP-server>:8080   (đổi cổng bằng WEB_PORT trong .env)
```

Đăng nhập demo: `admin/<SET_ON_INSTALL>`, `long/<SET_ON_INSTALL>`, `qa/<SET_ON_INSTALL>`.

## Lệnh vận hành
```bash
docker compose ps                 # trạng thái
docker compose logs -f engine     # xem log 1 dịch vụ
docker compose restart api        # khởi động lại 1 dịch vụ
docker compose down               # dừng (giữ dữ liệu)
docker compose down -v            # dừng + XÓA dữ liệu (chroma, user, session)
```

## Dữ liệu bền (volume)
| Volume | Chứa gì |
|--------|--------|
| `ollama_models` | Model LLM đã kéo |
| `engine_chroma` | Vector store (tài liệu đã index) |
| `api_data` | Tài khoản user + lịch sử hội thoại |

## Dùng LLM cloud (Gemini/OpenAI) thay Ollama
Trong `.env`:
```
LLM_BACKEND=openai
OPENAI_API_KEY=AIza...
OPENAI_MODEL=gemini-3.6-flash
OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
```
Rồi `docker compose up -d`. Khi đó không cần bước kéo model Ollama.

## Kiến trúc mạng nội bộ
- Chỉ **web** mở ra ngoài (cổng `WEB_PORT`). api/engine/ollama giao tiếp nội bộ trong mạng compose → an toàn.
- nginx trong `web` reverse-proxy các route `/auth /ask /sessions /documents /admin…` sang `api` (cùng origin → không lo CORS, hỗ trợ streaming).

## Ghi chú
- Lần build đầu tải torch + BGE-M3 khá lâu (vài phút) và ảnh engine lớn (~vài GB) — bình thường với RAG CPU.
- Muốn chạy nhẹ để test: đặt `EMBED_BACKEND=light` và `LLM_MODEL=qwen2.5:1.5b-instruct`.
