# PlantIQ Engine (Python RAG · FastAPI) — CPU-only, on-premise.
FROM python:3.12-slim

WORKDIR /app

# Thư viện hệ thống:
#   build-essential, libgomp1 : biên dịch + chạy torch
#   curl                      : healthcheck
#   tesseract-ocr{,-vie}      : OCR cho PDF scan — PHẢI có gói tiếng Việt,
#                               thiếu nó thì tài liệu nhà máy OCR ra rác
#   poppler-utils             : pdf2image cần pdftoppm để dựng ảnh từ PDF
#   libreoffice-*             : đọc .doc/.ppt/.xls cũ (390 file .doc trong kho)
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential libgomp1 curl \
      tesseract-ocr tesseract-ocr-vie tesseract-ocr-eng \
      poppler-utils \
      libreoffice-writer libreoffice-calc libreoffice-impress \
    && rm -rf /var/lib/apt/lists/*

# torch bản CPU (nhẹ, không kéo CUDA) rồi tới các gói còn lại
# Nâng pip/setuptools trước: bản đi kèm image nền có lỗ hổng đã công bố.
# Đây là công cụ lúc build, không chạy khi phục vụ, nhưng vá được thì vá.
RUN pip install --no-cache-dir --upgrade "pip>=26.2" "setuptools>=83.0.0" wheel

COPY requirements.docker.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.docker.txt

COPY . .

ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    LLM_BACKEND=ollama
# KHÔNG ghi cứng EMBED_BACKEND ở đây. Mô hình mã hoá phải TRÙNG với mô hình
# đã dùng lúc xây index: index hiện tại là 384 chiều (light/MiniLM), ép sang
# bge (1024 chiều) sẽ khiến câu hỏi và tài liệu nằm ở hai không gian vector
# khác nhau — tìm kiếm trả về kết quả vô nghĩa mà không báo lỗi gì.
# Giá trị thật do docker-compose truyền vào, khớp với .env của từng máy.

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s \
  CMD curl -sf http://localhost:8000/health || exit 1

CMD ["python", "-m", "uvicorn", "serving.api:app", "--host", "0.0.0.0", "--port", "8000"]
