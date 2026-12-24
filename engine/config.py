"""Cấu hình tập trung cho hệ RAG. Đọc từ biến môi trường / .env."""
from __future__ import annotations

import os
from pathlib import Path

import os, pathlib
# Thư mục gốc dự án: đặt qua biến môi trường PLANTIQ_ROOT,
# mặc định suy ra từ vị trí file này.
ROOT = pathlib.Path(os.environ.get("PLANTIQ_ROOT",
        pathlib.Path(__file__).resolve().parents[3]))


ROOT = Path(__file__).resolve().parent

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
    _HAS_PYDANTIC = True
except ImportError:  # fallback nhẹ khi chưa cài pydantic-settings
    _HAS_PYDANTIC = False

    class BaseSettings:  # type: ignore
        def __init__(self):
            for name, val in type(self).__dict__.items():
                if name.startswith("_") or callable(val):
                    continue
                env = os.environ.get(name.upper())
                if env is not None:
                    val = type(val)(env) if not isinstance(val, tuple) else tuple(env.split(","))
                setattr(self, name, val)

    def SettingsConfigDict(**kw):  # type: ignore
        return kw


class Settings(BaseSettings):
    if _HAS_PYDANTIC:
        model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Embedding & Reranker ---
    embed_backend: str = "bge"          # "bge" (server, chuẩn) | "light" (Mac, test logic)
    embed_model: str = "BAAI/bge-m3"
    embed_model_light: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    # bge-reranker-BASE chứ không phải v2-m3: nhỏ hơn một nửa, vẫn đa ngôn ngữ
    # (bắt buộc, vì tài liệu nhà máy là tiếng Việt). Đo trên 16 vCPU của server.
    reranker_model: str = "BAAI/bge-reranker-base"
    embed_device: str = "cpu"
    embed_max_length: int = 512      # khớp chunk 2048 ký tự (~512 token)

    # --- Chunking ---
    chunk_size: int = 512
    chunk_overlap: int = 64

    # --- Vector store (cắm rút: chroma | qdrant) ---
    vector_backend: str = "chroma"        # "chroma" (nhẹ, mặc định) | "qdrant" (có dashboard, scale)
    chroma_host: str = "localhost"
    chroma_port: int = 8000
    chroma_collection: str = "plantiq_kb"
    persist_dir: str = str(ROOT / "data" / "chroma")
    # Qdrant: để trống qdrant_url → chạy nhúng (file local); có url → chạy server (kèm dashboard :6333)
    qdrant_url: str = ""                  # vd http://localhost:6333
    qdrant_path: str = str(ROOT / "data" / "qdrant")
    qdrant_collection: str = "plantiq_kb"

    # --- Retrieval ---
    top_k_dense: int = 20      # ứng viên dense
    top_k_bm25: int = 20       # ứng viên lexical
    # Rerank tách RỜI khỏi lựa chọn embedding: cross-encoder tốn ~21.8s/truy vấn trên CPU
    # (đo ở RQ2) nên mặc định TẮT; chỉ bật khi có GPU.
    # BẬT. Kho tăng từ 724 lên 5.037 chunk khiến ứng viên chen lấn nhau và
    # Hit@3 tụt từ ~83% xuống 45%. Cross-encoder tồn tại để chữa đúng việc đó.
    # Đo thật trên server (60 câu có nhãn, có lọc phòng ban):
    #     ứng viên   Hit@1            Hit@3            chi phí
    #     không      23.3%            45.0%            0
    #      5         38.3%            46.7%            1.6s
    #     10         46.7%  <- chọn   60.0%  <- chọn   3.2s
    #     20         38.3%            55.0%            6.3s
    # 10 tốt hơn 20 ở CẢ hai mặt: ít ứng viên thì reranker ít bị nhiễu bởi
    # các đoạn gây rối, mà lại nhanh gấp đôi.
    rerank_enabled: bool = True
    top_k_rerank: int = 3      # top-k đưa vào LLM (giới hạn để giảm prefill trên CPU)
    rerank_candidates: int = 10   # số ứng viên đưa cho cross-encoder chấm lại
    rrf_k: int = 60            # hằng số Reciprocal Rank Fusion

    # --- Chế độ trả lời ---
    strict_mode: bool = False   # True: chỉ tài liệu (chống ảo giác, luận văn) | False: mở (chat tự do, demo)
    # Ngưỡng độ liên quan (dense) để chặn câu ngoài phạm vi.
    # 0.35 được chọn khi index còn 724 chunk; đo lại trên 5.037 chunk cho thấy
    # nó chỉ còn chặn 12% câu ngoài phạm vi — kho lớn hơn thì câu hỏi nào cũng
    # tìm được đoạn "hơi giống". 0.50 chặn 46% mà vẫn trả lời 100% câu trong
    # phạm vi (dải điểm câu thật đo được: 0.516-0.716).
    # Không nâng cao hơn: nhóm bịa thực thể đạt 0.612-0.702, trùng dải câu thật
    # nên không ngưỡng nào tách được — việc đó thuộc về cổng kiểm tra thực thể.
    strict_gate_threshold: float = 0.50

    # --- LLM ---
    llm_backend: str = "ollama"                 # "ollama" (on-premise, luận văn) | "openai" (cloud, bản cty)
    llm_max_tokens: int = 512
    llm_temperature: float = 0.1
    # Phạt lặp. Mặc định của Ollama là 1.1 — quá yếu khi ngữ cảnh lấy về không
    # liên quan: đo được mô hình lặp nguyên một dòng tám lần liên tiếp, và nhại
    # lại câu hỏi thay vì trả lời. 1.18 dập được cả hai mà không làm hỏng câu
    # trả lời bình thường (tài liệu QMS vốn lặp nhiều thuật ngữ).
    llm_repeat_penalty: float = 1.18
    llm_repeat_last_n: int = 256

    # --- Che danh tính trong câu trả lời (mặc định TẮT) ---
    # Tài liệu gốc có tên pháp nhân của nhà máy nên mô hình chép ra trong câu
    # trả lời. Với người dùng trong nhà máy điều đó bình thường; khi quay clip
    # hoặc trình trước người ngoài thì không. Đặt REDACT_TERMS="Tên A,Tên B".
    redact_terms: str = ""
    redact_as: str = "[Công ty]"

    # Ollama (CPU-first)
    ollama_host: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:3b-instruct"      # mô hình chính (nhanh trên CPU)
    llm_model_hq: str = "qwen2.5:7b-instruct"   # bản chất lượng cao (chậm hơn)
    llm_num_thread: int = 16                    # giới hạn luồng, chừa cho tác vụ khác

    # OpenAI (hoặc endpoint tương thích: DeepSeek/Groq/Together…)
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"

    # --- Định dạng file được index (lọc rác trong 1TB) ---
    allowed_extensions: tuple[str, ...] = (
        ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".txt", ".md", ".csv", ".pptx",
    )

    # --- Ngưỡng dedup ---
    dedup_similarity: float = 0.95   # >= coi là trùng/phiên bản

    # --- OCR (đọc PDF scan / ảnh) ---
    ocr_enabled: bool = True
    ocr_lang: str = "vie+eng"        # gói ngôn ngữ Tesseract
    ocr_dpi: int = 200
    ocr_max_pages: int = 15          # giới hạn trang OCR/PDF (kiểm soát thời gian)
    ocr_min_chars: int = 30          # text trích < ngưỡng → coi là scan → OCR


settings = Settings()
