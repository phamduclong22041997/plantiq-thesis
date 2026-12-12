# PlantIQ — On-premise RAG assistant for ISO documents in a manufacturing plant

Source code accompanying the Master's thesis
**"On-premise Retrieval-Augmented Generation for ISO document lookup in manufacturing"**
(FSB — FPT University, MSE programme, 2026).

## What this is

A fully on-premise, CPU-only question-answering assistant over a factory's ISO/QMS
document set. No data leaves the plant network: documents, embeddings and the LLM all
run on one internal server.

Pipeline: hybrid retrieval (dense BGE-M3 + BM25) -> Reciprocal Rank Fusion ->
cross-encoder reranking -> relevance gate -> grounded prompt -> local LLM (Qwen2.5 via Ollama).
Deterministic register lookups answer questions about document codes, counts and lists;
the LLM is used only for prose content.

## Layout

| Folder | Contents |
|---|---|
| `engine/` | Python 3.12 RAG engine: ingestion, retrieval, serving, evaluation |
| `api/` | Node.js backend-for-frontend: JWT auth, sessions, RBAC |
| `web/` | Angular user interface |
| `ops/` | Puppeteer scripts for screenshots and demos |
| `data_demo/` | Small synthetic ISO documents, so the system can be run without real data |

Start here: `RUN.md` (local) or `DOCKER.md` (containers).

## About the data

**No real plant documents are included in this repository**, and none ever were.
The document corpus, the ISO register, the evaluation question set and the retrieval
traces are internal company information and are not published. What ships here is the
code, plus a small set of synthetic demo documents in `data_demo/`.

Evaluation scripts under `engine/evaluation/` therefore contain generic placeholder
document titles. Run them against your own register to reproduce the methodology.

Aggregate measurements (hit rates, MRR, latency percentiles) are kept in
`engine/evaluation/results/` as numbers only.

## Security

There are **no default passwords**. On first start the backend requires
`ADMIN_PASSWORD` (minimum 10 characters) in the environment and creates a single
`admin` account; it refuses to start otherwise. Copy `.env.example` to `.env`
and set your own values before running.

## Author

Phạm Đức Long — MSA29HCM, FSB, FPT University.
Supervisor: TS. Lê Thanh Hải.
