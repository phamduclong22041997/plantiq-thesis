# Vector Database — So sánh & lựa chọn (Chroma / Qdrant / Milvus)

PlantIQ thiết kế **vector store cắm-rút** (pluggable): đổi backend chỉ bằng 1 biến môi trường
`VECTOR_BACKEND`, **không sửa code** — nhờ lớp adapter (`indexing/qdrant_store.py` giả lập API của Chroma).

## Bảng so sánh

| Tiêu chí | **ChromaDB** | **Qdrant** | **Milvus** |
|----------|--------------|------------|------------|
| Kiểu | Nhúng/thư viện | Nhúng **hoặc** server | Server (cluster) |
| Cài đặt | `pip`, không cần server | `pip` (nhúng) / Docker (server) | Docker/K8s, nặng hơn |
| Dashboard | ❌ (không có GUI chính thức) | ✅ **Web UI sẵn** (`:6333/dashboard`) | ✅ **Attu** (GUI riêng) |
| Quy mô | Nhỏ–vừa (< vài triệu vector) | Vừa–lớn, có cluster | Rất lớn (tỷ vector) |
| Lọc metadata | Tốt | **Rất mạnh** (payload filter) | Mạnh |
| Tài nguyên | Nhẹ nhất | Trung bình | Nặng (nhiều thành phần) |
| Phù hợp | **Luận văn / on-prem nhẹ** | **Bản công ty (scale + dashboard)** | Doanh nghiệp rất lớn |

**Kết luận cho PlantIQ:**
- **Luận văn / demo on-premise**: dùng **ChromaDB** (mặc định) — nhẹ, không cần server, đủ tốt.
- **Bản công ty khi dữ liệu lớn**: chuyển **Qdrant** — có dashboard xem/quản lý trực quan, filter payload mạnh, scale được.
- **Milvus**: cân nhắc khi lên hàng trăm triệu–tỷ vector (thường quá mức nhà máy).

## Cách chuyển backend (không sửa code)

### ChromaDB (mặc định)
```bash
export VECTOR_BACKEND=chroma        # hoặc bỏ trống
```

### Qdrant — chế độ NHÚNG (file local, không cần server)
```bash
export VECTOR_BACKEND=qdrant
export QDRANT_PATH=./data/qdrant     # lưu tại đây
```

### Qdrant — chế độ SERVER (kèm dashboard trực quan)
```bash
# 1) Chạy Qdrant server (Docker) — có sẵn Web UI
docker run -p 6333:6333 -v $(pwd)/data/qdrant:/qdrant/storage qdrant/qdrant

# 2) Trỏ engine vào server
export VECTOR_BACKEND=qdrant
export QDRANT_URL=http://localhost:6333

# 3) Mở dashboard xem dữ liệu trực quan:
#    http://localhost:6333/dashboard
```

> Sau khi đổi backend, **nạp lại dữ liệu** (`ingestion.pipeline … --reset`) vì mỗi backend lưu riêng.

## Ghi chú kỹ thuật (adapter)
- `indexing/qdrant_store.py` cung cấp `QdrantCollection` mô phỏng API Chroma (`add/get/delete/count/query`).
- ID chuỗi của ta (vd `sid::0`) → ánh xạ sang UUID (uuid5) cho Qdrant; ID gốc lưu trong payload.
- Điều kiện lọc kiểu Chroma (`$or/$and/$in/eq`) được dịch sang `qdrant Filter` → RBAC & lọc loại tài liệu chạy y hệt.
- Điểm tương đồng: Qdrant trả cosine score; adapter quy về `distance = 1 - score` để `vectorstore.query` dùng chung.
