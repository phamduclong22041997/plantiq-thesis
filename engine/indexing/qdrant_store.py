"""Adapter Qdrant giả lập API collection của Chroma (get/add/delete/count/query).

Nhờ vậy toàn bộ code (pipeline, api, rag…) không cần sửa — chỉ đổi VECTOR_BACKEND=qdrant.
Qdrant chạy 2 chế độ: nhúng (file local, không cần server) hoặc server (kèm dashboard :6333).
"""
from __future__ import annotations

import uuid
from functools import lru_cache

from config import settings

_NS = uuid.UUID("12345678-1234-5678-1234-567812345678")   # namespace cố định để id ổn định


def _pid(sid: str) -> str:
    return str(uuid.uuid5(_NS, sid))                        # id chuỗi của ta → UUID cho Qdrant


def _to_filter(where: dict | None):
    """Dịch điều kiện where (kiểu Chroma) sang Qdrant Filter cho các trường hợp ta dùng."""
    if not where:
        return None
    from qdrant_client import models as qm

    def cond(field, value):
        if isinstance(value, dict) and "$in" in value:
            return qm.FieldCondition(key=field, match=qm.MatchAny(any=list(value["$in"])))
        return qm.FieldCondition(key=field, match=qm.MatchValue(value=value))

    if "$or" in where:
        return qm.Filter(should=[_to_filter(c) for c in where["$or"]])
    if "$and" in where:
        subs = [_to_filter(c) for c in where["$and"]]
        must = []
        for s in subs:                                     # gộp các must
            must.extend(s.must or [])
            if s.should:
                must.append(qm.Filter(should=s.should))
        return qm.Filter(must=must)
    # {field: value} hoặc {field: {$in:[..]}}
    field, value = next(iter(where.items()))
    c = cond(field, value)
    return qm.Filter(must=[c])


class QdrantCollection:
    """Mô phỏng subset API của Chroma collection."""

    def __init__(self, client, name):
        self.client = client
        self.name = name
        self._dim = None

    def _ensure(self, dim):
        from qdrant_client import models as qm
        if self._dim is not None:
            return
        exists = self.client.collection_exists(self.name)
        if not exists:
            self.client.create_collection(
                self.name, vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE))
        self._dim = dim

    def add(self, ids, embeddings, documents, metadatas):
        from qdrant_client import models as qm
        self._ensure(len(embeddings[0]))
        points = []
        for sid, emb, doc, meta in zip(ids, embeddings, documents, metadatas):
            payload = dict(meta or {})
            payload["_document"] = doc
            payload["_sid"] = sid
            points.append(qm.PointStruct(id=_pid(sid), vector=list(emb), payload=payload))
        self.client.upsert(self.name, points=points)

    def get(self, include=None):
        """Trả toàn bộ điểm dạng {ids, documents, metadatas} (như Chroma)."""
        ids, docs, metas = [], [], []
        if not self.client.collection_exists(self.name):
            return {"ids": [], "documents": [], "metadatas": []}
        offset = None
        while True:
            rows, offset = self.client.scroll(self.name, with_payload=True, limit=1000, offset=offset)
            for r in rows:
                p = r.payload or {}
                ids.append(p.get("_sid", str(r.id)))
                docs.append(p.get("_document", ""))
                metas.append({k: v for k, v in p.items() if k not in ("_document", "_sid")})
            if offset is None:
                break
        return {"ids": ids, "documents": docs, "metadatas": metas}

    def delete(self, ids=None, where=None):
        from qdrant_client import models as qm
        if ids:
            self.client.delete(self.name, points_selector=qm.PointIdsList(points=[_pid(i) for i in ids]))
        elif where:
            self.client.delete(self.name, points_selector=qm.FilterSelector(filter=_to_filter(where)))

    def count(self):
        if not self.client.collection_exists(self.name):
            return 0
        return self.client.count(self.name, exact=True).count

    def query(self, query_embeddings, n_results, where=None, include=None):
        """Trả kết quả dạng Chroma: documents/metadatas/distances (distance = 1 - cosine)."""
        if not self.client.collection_exists(self.name):
            return {"documents": [[]], "metadatas": [[]], "distances": [[]]}
        resp = self.client.query_points(self.name, query=list(query_embeddings[0]),
                                        limit=n_results, query_filter=_to_filter(where), with_payload=True)
        hits = resp.points
        docs, metas, dists = [], [], []
        for h in hits:
            p = h.payload or {}
            docs.append(p.get("_document", ""))
            metas.append({k: v for k, v in p.items() if k not in ("_document", "_sid")})
            dists.append(1.0 - float(h.score))         # để vectorstore.query tính 1 - dist = cosine
        return {"documents": [docs], "metadatas": [metas], "distances": [dists]}


@lru_cache(maxsize=1)
def get_qdrant_collection():
    from qdrant_client import QdrantClient
    if settings.qdrant_url:
        client = QdrantClient(url=settings.qdrant_url)          # server (có dashboard)
    else:
        client = QdrantClient(path=settings.qdrant_path)        # nhúng, file local
    return QdrantCollection(client, settings.qdrant_collection)
