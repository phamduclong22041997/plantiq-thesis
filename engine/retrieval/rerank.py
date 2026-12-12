"""Tái xếp hạng ứng viên bằng cross-encoder, giữ top-k (mặc định 3).

Dùng BAAI/bge-reranker-base (nhỏ hơn một nửa v2-m3, vẫn đa ngôn ngữ — bắt
buộc vì tài liệu nhà máy là tiếng Việt). Đo trên server 16 vCPU, 60 câu có
nhãn, có lọc phòng ban:

    ứng viên    Hit@1              Hit@3              chi phí
    không       23.3%              45.0%              0
     5          38.3%              46.7%              1.6s
    10          46.7%  <- đang dùng  60.0%            3.2s
    20          38.3%              55.0%              6.3s

10 ứng viên tốt hơn 20 ở CẢ hai mặt — thêm ứng viên chỉ thêm đoạn gây nhiễu
cho mô hình chấm, mà lại tốn gấp đôi thời gian.
"""
import re

import numpy as np
from functools import lru_cache

from config import settings

_CODE_IN_QUERY = re.compile(r"\b([A-Z]{2,5}(?:-[A-Z0-9]+){1,4})\b", re.I)
# File danh mục/liệt kê (mention mọi mã) → hạ ưu tiên cho câu hỏi định nghĩa
_CATALOG_HINT = re.compile(r"list of|master list|danh mục|danh sách", re.I)


@lru_cache(maxsize=1)
def _reranker():
    """Cross-encoder qua sentence-transformers (FlagEmbedding không có trong môi trường
    triển khai, và dùng chung thư viện với phần đánh giá RQ2 để kết quả nhất quán)."""
    from sentence_transformers import CrossEncoder
    return CrossEncoder(settings.reranker_model, device=settings.embed_device, max_length=512)


def _code_boost(query: str, cands: list[dict], boost_codes: set | None = None) -> list[dict]:
    """Ưu tiên: (1) chunk khớp mã trong câu hỏi, (2) mã được 👍 từ phản hồi (learning loop);
    đẩy file danh mục/biểu mẫu-liệt-kê xuống sau."""
    m = _CODE_IN_QUERY.search(query.upper())
    query_code = m.group(1).upper() if m else None
    boost = {c.upper() for c in boost_codes} if boost_codes else set()

    def is_catalog(c):
        meta = c.get("meta", {})
        return bool(_CATALOG_HINT.search(meta.get("filename", "") or meta.get("source_path", "")))

    def prio(c):
        code = c.get("meta", {}).get("doc_code", "").upper()
        if query_code and code == query_code:
            return 0                      # khớp mã trong câu hỏi → cao nhất
        if code and code in boost:
            return 1                      # được người dùng 👍 trước đó
        return 2

    return sorted(cands, key=lambda c: (prio(c), is_catalog(c)))


def rerank(query: str, candidates: list[dict], top_k: int | None = None,
           boost_codes: set | None = None) -> list[dict]:
    top_k = top_k or settings.top_k_rerank
    if not candidates:
        return []
    # Quan trọng: KHÔNG gắn rerank vào embed_backend. Nâng embedding là rẻ (chạy 1 lần
    # lúc nạp), còn cross-encoder tốn ~21.8s/truy vấn trên CPU — hai quyết định độc lập.
    if not settings.rerank_enabled:
        return _code_boost(query, candidates, boost_codes)[:top_k]
    # Chỉ chấm N ứng viên đầu. Chi phí cross-encoder tăng tuyến tính theo số
    # ứng viên, mà đo thật cho thấy 10 CHÍNH XÁC HƠN 20 — thêm ứng viên chỉ
    # thêm đoạn gây nhiễu cho mô hình chấm.
    pool = candidates[:settings.rerank_candidates]
    rest = candidates[settings.rerank_candidates:]
    pairs = [[query, c["text"]] for c in pool]
    scores = _reranker().predict(pairs)
    # CrossEncoder trả về mảng numpy, không phải list. Đoạn kiểm tra cũ
    # (`if not isinstance(scores, list): scores = [scores]`) gói CẢ mảng vào
    # một phần tử, nên zip chỉ ghép được 1 cặp rồi float() vỡ. Lỗi này nằm
    # sẵn trong mã nhưng chưa bao giờ lộ, vì rerank chưa từng được bật.
    scores = [float(x) for x in np.asarray(scores).reshape(-1)]
    if len(scores) != len(pool):
        # Không khớp số lượng thì bỏ rerank còn hơn xếp hạng sai thứ tự
        return _code_boost(query, candidates, boost_codes)[:top_k]
    for c, s in zip(pool, scores):
        c["rerank_score"] = s
    # Ứng viên không được chấm xếp sau toàn bộ nhóm đã chấm
    ranked = sorted(pool, key=lambda c: c["rerank_score"], reverse=True) + rest
    return _code_boost(query, ranked, boost_codes)[:top_k]
