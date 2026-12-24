# PlantIQ — On-premise RAG assistant for ISO documents in a manufacturing plant

Source code accompanying the Master's thesis
**"On-premise Retrieval-Augmented Generation for ISO document lookup in manufacturing"**
(FSB — FPT University, MSE programme, 2026).

## What this is

A fully on-premise, CPU-only question-answering assistant over a factory's ISO/QMS
document set. No data leaves the plant network: documents, embeddings and the LLM all
run on one internal server.

A query takes one of three paths, and **the order is a safety property, not a style choice**:

```
query
  ├─ entity-existence gate  -> a document/machine/tank code that is not in the ISO
  │                            register is REFUSED outright (~0 ms), before anything
  │                            is retrieved or generated
  ├─ deterministic register lookup -> codes, counts, lists, revisions, dates
  │                            (< 0.5 s, no LLM call)
  └─ RAG -> hybrid retrieval (dense BGE-M3 + BM25) -> Reciprocal Rank Fusion ->
            cross-encoder reranking (bge-reranker-base, 10 candidates) ->
            grounded prompt -> local LLM (Qwen2.5 via Ollama) -> answer + citations
```

The gate must run **before** the register lookup: a question mixing one real code with
one fabricated code would otherwise match on the real code and be answered, letting the
fabricated one through silently.

**Why the gate is a lookup and not a similarity threshold.** Measured on the real index,
questions that invent an entity but use correct plant vocabulary score *as high as* genuine
questions (mean 0.638 vs 0.638). The two distributions overlap completely, so no threshold
separates them: at τ=0.55 the system keeps 80% of genuine questions and blocks **0%** of
fabricated-entity ones. Only checking the register distinguishes a real code from an
invented one. This is the thesis's central finding.

There are three answer states, not two: *not in the register* -> refuse, naming the kind of
entity; *in the register and indexed* -> answer with citations; *in the register but not yet
indexed* -> say exactly that, and never answer from a different document.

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

## Reranking: dropped, re-measured, kept

The pilot measured `BGE-reranker-v2-m3` on a 4-core laptop at **21.8 s/query** and concluded
reranking needed a GPU. On the 16-vCPU deployment server, re-measured with the smaller
`bge-reranker-base` and a candidate sweep: **3.2 s/query** at 10 candidates, raising Hit@1
from **23.3% to 46.7%**. The original conclusion was true of that model on that machine but
false as a general claim, so the reranker **is in the deployed path**. Ten candidates beat
twenty on both accuracy and time.

## Notable environment variables

| Variable | Default | Meaning |
|---|---|---|
| `EMBED_BACKEND` | `bge` | `bge` (server) or `light` (MiniLM, low-spec machines) |
| `STRICT_MODE` | `False` | similarity-threshold gating — measured to be **insufficient**, see above |
| `LLM_REPEAT_PENALTY` | `1.18` | Ollama's 1.1 default is too weak; the model repeats a whole line on off-topic context |
| `REDACT_TERMS` | *(empty)* | output-boundary redaction for demos and external presentations; empty = no behaviour change |
| `REDACT_AS` | `[Company]` | replacement string for the above |
| `ADMIN_PASSWORD` | *(required)* | no default password; the API refuses to start without it |

## Security

There are **no default passwords**. On first start the backend requires
`ADMIN_PASSWORD` (minimum 10 characters) in the environment and creates a single
`admin` account; it refuses to start otherwise. Copy `.env.example` to `.env`
and set your own values before running.

## Author

Phạm Đức Long — MSA29HCM, FSB, FPT University.
Supervisors: TS. Lê Thanh Hải · PGS. TS. Đặng Ngọc Minh Đức.
