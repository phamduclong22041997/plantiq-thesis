"""Chạy riêng phần chống ảo giác (strict mode) với model mạnh (Gemini) — giãn cách tránh rate-limit.
Cập nhật lại eval_results.json + chapter6_results.md.
"""
import json, time
from pathlib import Path
from retrieval import hybrid
from indexing.vectorstore import get_collection
from serving import rag

HERE = Path(__file__).parent
REFUSAL = "không tìm thấy thông tin trong tài liệu"

col = get_collection().get(include=["documents", "metadatas"])
hybrid.build_bm25([{"text": d, "meta": m} for d, m in zip(col["documents"], col["metadatas"])])

golden = json.loads((HERE / "golden.json").read_text(encoding="utf-8"))
rag.set_strict(True)
refused, detail = 0, []
for item in golden["out_of_scope"]:
    ans = ""
    for i in range(6):
        try: ans = rag.ask(item["question"]).text; break
        except Exception as e: print(f"  retry {i+1}: {str(e)[:50]}"); time.sleep(8 * (i + 1))
    ok = REFUSAL in ans.lower()
    refused += ok
    detail.append({"q": item["question"], "refused": ok, "answer": ans[:80]})
    print(("✓" if ok else "✗"), item["question"][:40], "→", ans[:60])
    time.sleep(8)
rag.set_strict(False)

n = len(golden["out_of_scope"])
result = {"refusal_rate": round(refused / n, 4), "refused": refused, "total": n, "detail": detail}
print(f"\n== Chống ảo giác: {refused}/{n} = {refused/n:.1%} ==")

# Cập nhật kết quả
rf = HERE / "results" / "eval_results.json"
if rf.exists():
    data = json.loads(rf.read_text(encoding="utf-8"))
    data["anti_hallucination"] = result
    data["anti_hallucination_model"] = "openai:gemini-3.6-flash"
    rf.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Đã cập nhật eval_results.json")
