# LLM Wiki

[한국어](./README.md)

**Andrej Karpathy**, co-founder of OpenAI and former AI lead at Tesla, proposed querying data locally with an LLM Wiki built from structured Markdown. The idea is to explore and synthesize a local corpus as a **knowledge graph** without requiring RAG or a vector database.

**llm-wiki** turns that idea into a **web Agent + automatic Conversation Map**.

| What this project does | Description |
|------------------------|-------------|
| Conversational Agent | Chat via FastAPI + React UI with a LangGraph ReAct Agent (Skills · MCP · Bedrock/LiteLLM) |
| Knowledge accumulation | Persist chats, uploads, and `contents` docs as a turn corpus; extract entities and relations with an LLM |
| Conversation Map | Per-user `graph.json` / `graph.html` — Force Atlas · Neo4j Explore · Holistic View |
| Document search | Graph traversal (BFS/DFS) + source-body excerpts (no vector DB) |

You can still use vector search (RAG) in parallel, but the default knowledge path is **markdown wiki · graph traversal**.

### Core Loop

```
Raw data ingestion → LLM compiles & maintains wiki/graph → Query → Output saved back to wiki → Compound knowledge accumulation
```

| Item | Description |
|------|-------------|
| Storage format | Structured **Markdown files** (Obsidian-compatible) |
| Infrastructure | RAG pipeline not required; vector DB not required |
| Automation | Index, summaries, topic backlinks and communities |
| Linting | Detect inconsistencies; surface gaps that need new articles |
| Output formats | Markdown reports, Marp slides, Matplotlib charts, interactive graph HTML |
| Long-term vision | Synthetic data + fine-tuning → Internalize the corpus into model weights |

---

## Table of contents

1. [Overview](#overview)
2. [Operation Architecture](#operation-architecture)
3. [LLM Wiki vs RAG](#️-llm-wiki-vs-rag--when-to-use-which)
4. [graphify](#graphify) — corpus → graph pipeline
5. [Graph](#graph) — visualization patterns · pros/cons
6. [How to Search](#how-to-search) — `/graphify` CLI
7. [Document search](#document-search) — in-app Ask panel
8. [Context Window Management](#context-window-management)
9. [How to Run](#how-to-run)
10. [Execution Results](#execution-results)
11. [Reference](#reference)

---

## Overview

The Web UI is **FastAPI + React**. The Agent runs as **LangGraph in the same process** — no separate AgentCore Runtime is required for local use.

| Area | Path | Role |
|------|------|------|
| Web UI | `application/server.py`, `application/web/` | Task · Chat · Skill/MCP settings, SSE streaming |
| Agent | `application/chat.py` → `langgraph_agent.py` | LangGraph ReAct + MCP + Skills |
| Graph pipeline | `graph/` | tasks.db → corpus → LLM extract → `graph.html` |
| Graph API | `application/api/routes_graph.py`, `graph_query.py` | Serve HTML · document search · rebuild |
| Config | `application/config.json`, `mcp.list`, `skills.list` | Defaults for model · MCP · Skill · LiteLLM gateway |

```text
Browser (React :8501)
    │  REST + SSE (/api/...)
    ▼
FastAPI (application/server.py)
    │  chat.run_agent(...)
    ▼
LangGraph (langgraph_agent) + MCP + Skills + Bedrock / LiteLLM
```

### Main user flows

1. **Chat** — Create a Task, pick Skills/MCP, ask questions. Replies stream over SSE and land in `tasks.db`.
2. **Open Conversation Map** — Click the sidebar brand **LLM Wiki (user)** → modal iframe loads `GET /api/graph` HTML.
3. **Switch pattern** — In the graph UI choose Force Atlas / Neo4j Explore / Holistic View → save `graph_pattern` in `settings.json` and re-render HTML only.
4. **Document search** — In the graph **Document search** panel, ask in natural language → related nodes + corpus body excerpts.
5. **Manual / incremental extract** — As chats accumulate, refresh corpus/graph via a background job or `graph/run_pipeline.py`.

### Directory layout (summary)

```text
llm-wiki/
├── application/          # FastAPI · LangGraph · React web · Skills
│   ├── server.py
│   ├── chat.py / langgraph_agent.py
│   ├── graph_query.py / graph_jobs.py
│   ├── api/routes_graph.py
│   └── web/              # React SPA
├── graph/                # Standalone Conversation Map pipeline
│   ├── run_pipeline.py
│   ├── export_corpus.py / run_extract.py / publish_out.py
│   └── lib/              # semantic, patterns, ask_panel, …
├── contents/             # Wiki / reference Markdown corpus
├── README.md / README_en.md
└── requirements.txt
```

Per-user session data (chat DB, graph corpus/out, settings) usually lives under session storage at `{user}/`. Graphs are published as `{user}/graph/out/graph.html`. See [graph/README.md](./graph/README.md) for path details.

## Operation Architecture

```mermaid
flowchart TB
  subgraph UI["Web UI FastAPI + React"]
    SPA["web/ React SPA"]
    API["server.py / api/*"]
    TS[task_store SQLite]
  end

  subgraph Agent["application/ Agent"]
    RA["chat.run_agent"]
    RLA["run_langgraph_agent"]
    SG["langgraph_agent StateGraph"]
    CM[call_model]
    TN[ToolNode]
  end

  subgraph Skills["Skills"]
    SM[skill.py SkillManager]
    SK["skills/*/SKILL.md"]
    GSI[get_skill_instructions]
  end

  subgraph MCP["MCP"]
    CFG[mcp_config.py]
    SRV["drawio / aws-drawio / korea_weather / web_fetch / ..."]
    CLI[MultiServerMCPClient]
  end

  subgraph Storage["Artifacts / Wiki"]
    ART[artifacts/]
    CONT[contents/]
    GOUT[graph/out/]
  end

  SPA --> API
  API --> TS
  API --> RA
  RA --> RLA
  RLA --> SG
  SG --> CM
  SG --> TN
  SG --> GSI
  SM --> SK
  GSI --> SK
  TN --> CLI
  CLI --> CFG
  CFG --> SRV
  TN --> ART
  SK --> CONT
  SK --> GOUT
```

| Screen / feature | Description |
|------------------|-------------|
| Task Chat | Per-task session + SSE streaming (`chat.run_agent`). Pin, rename, delete |
| Skill / MCP | Pick Skills · MCP in the sidebar (defaults e.g. graphify, websearch, web_fetch) |
| File upload | Attach images · documents for the Agent |
| Conversation Map | Brand click → `KnowledgeGraphModal` → `/api/graph` |
| Settings | Conversation Map on/off, `graph_pattern`, and other user settings |

The Agent runs a ReAct loop with MCP tools and Skill instructions. Long chats use [Context Window Management](#context-window-management) so only the last N turns go to the LLM context.

---

## ⚖️ LLM Wiki vs RAG — When to Use Which?

| **LLM Wiki is better when** | **RAG is better when** |
|---|---|
| Complex questions spanning multiple documents | Large-scale data that changes in real time |
| Deep understanding and synthesis are required | Simple fact lookups |
| Expert-curated corpus | Source provenance tracking matters |
| Questions needing structural reasoning | You need rapid deployment |

> 💡 **Key analogy**: RAG is a database query; LLM Wiki is a second brain — complementary, not competing.

In llm-wiki you can run a **chat Agent (optional RAG MCP)** alongside **graph document search**. The graph path needs no embedding index: it walks `graph.json` and pulls raw-text excerpts.

## graphify

[graphify](https://github.com/safishamsi/graphify) turns a folder of code, documents, papers, images, video, and YouTube links into a queryable knowledge graph with a single `/graphify` command. It implements Karpathy’s `/raw` folder idea and shines at **batch folder extraction**.

Example upstream CLI artifacts:

```text
graphify-out/
├── graph.html       # Interactive graph (click nodes, search, filter by community)
├── GRAPH_REPORT.md  # God nodes, surprising connections, suggested questions
├── graph.json       # Persistent queryable graph
└── cache/           # SHA256 cache (only reprocesses changed files)
```

Install (upstream CLI / Skill):

```text
pip install graphifyy && graphify install
/graphify .   # Run on the current folder
```

Upstream graphify CLI pipeline:

```
detect() → extract() → build_graph() → cluster() → analyze() → report() → export()
```

### Role inside llm-wiki

This repo does not depend only on the Cursor `/graphify` skill. The standalone [`graph/`](./graph/) pipeline reads the Agent chat DB and builds **tasks.db → corpus → graph.json → HTML**. The orchestrator is [run_pipeline.py](./graph/run_pipeline.py).

- **`/graphify …` in chat**: The Skill builds or queries a graph from folders such as `contents/` (see Execution Results screenshots).
- **App Conversation Map**: Conversation turns are extracted automatically or manually into HTML you open from the sidebar, plus document search.

```mermaid
flowchart LR
  DB[(tasks.db)] --> EXP[export_corpus]
  EXP --> CORP[corpus/*.md]
  CORP --> EXT[run_extract]
  EXT --> GJ[graph.json]
  GJ --> PUB[publish_out]
  PUB --> HTML[graph.html]
```

### corpus → graph extraction stages

| Stage | Script / module | LLM? | What it does |
|-------|-----------------|------|--------------|
| 1. Turn extraction | [tasks_db.py](./graph/lib/tasks_db.py) `build_turns` | No | Build user↔assistant **turn** pairs from SQLite |
| 2. Corpus export | [export_corpus.py](./graph/export_corpus.py) + [corpus.py](./graph/lib/corpus.py) | No | Write turns as YAML frontmatter + body `.md`. With `--user`, default is **delta** (changed only); SHA256 cache misses go to [extract_queue](./graph/lib/extract_queue.py) |
| 3. Semantic extraction | [run_extract.py](./graph/run_extract.py) → [semantic.py](./graph/lib/semantic.py) | **Yes** | Send corpus chunks (default 8 files) to the LLM for nodes/edges/hyperedges JSON. [llm.py](./graph/lib/llm.py) calls a LiteLLM gateway or Bedrock Converse |
| 4. Graph build | [build_graph.py](./graph/lib/build_graph.py) `build_and_export` | No | graphifyy `build_from_json` → Leiden/Louvain **cluster** → God nodes / surprising links → `graph.json` + `GRAPH_REPORT.md` |
| 5. HTML publish | [publish_out.py](./graph/publish_out.py) → [out_graphs.py](./graph/lib/out_graphs.py) / [patterns.py](./graph/lib/patterns.py) | No | Render `graph.json` as Force Atlas / Neo4j Explore / Holistic View HTML |

**Where relationships come from:** Leiden/Louvain only partition **communities**. Edges and confidence are produced by the stage-3 LLM as JSON.

| relation (examples) | Meaning |
|---------------------|---------|
| `references` / `calls` / `implements` / `cites` | Explicit reference, call, implement, cite |
| `conceptually_related_to` / `shares_data_with` | Conceptual or data relatedness |
| `semantically_similar_to` | Same problem without a structural link (usually INFERRED) |
| `rationale_for` | Design rationale → target concept |

| confidence | Meaning |
|------------|---------|
| EXTRACTED | Explicit in the source (score 1.0) |
| INFERRED | Inferred (typically 0.6–0.9); often dashed in HTML |
| AMBIGUOUS | Uncertain (0.1–0.3) |

### LLM settings (extraction)

1. **Preferred**: `llm_gateway_url` / `llm_gateway_key` in `application/config.json`
2. **Fallback**: env `LLM_GATEWAY_URL` / `LLM_GATEWAY_KEY`
3. **No gateway**: AWS Bedrock Converse (boto3 credentials). Model via `GRAPHIFY_LLM_MODEL`, etc. — details in [graph/README.md](./graph/README.md)

```bash
cd llm-wiki/graph
python -m pip install -r requirements.txt
python run_pipeline.py --user user01          # incremental: delta export + queue extract
python run_pipeline.py --user user01 --full   # rebuild corpus + re-extract uncached
# step by step
python export_corpus.py --user user01
python run_extract.py --from-queue           # or full: run_extract.py
python publish_out.py --user user01
```

From the app, enable Conversation Map in Settings and enqueue extraction with `POST /api/graph/rebuild` (`graph_jobs.py`, with cooldown and fingerprint skip).

For in-app visualization and document search, see [Graph](#graph) below.

### Supported files (upstream `/graphify` Skill)

- Code: .py, .ts, .js, .go, .rs, .java, .cpp, etc.
- Documents: .md, .txt, .docx, etc.
- Papers: .pdf
- Images: .png, .jpg, .webp (vision)
- Video/Audio: .mp4, .mp3, .wav (Whisper transcription)

The default input for the llm-wiki `graph/` pipeline is **conversation-turn markdown**. Folder-scale multimodal extraction uses the Skill/CLI `/graphify` path.

## Graph

`graph/` publishes `graph.json` from Agent chats and corpus as **vis-network** HTML. `patterns.py` renders the same data in three UI patterns; the choice is stored as `graph_pattern` in the user’s `settings.json`. Switching patterns **re-renders HTML only** — no re-extraction.

### Opening from the UI

```text
Sidebar "LLM Wiki (user)" click
  → KnowledgeGraphModal + iframe
  → GET /api/graph  (session cookie user’s graph.html)
```

| API | Role |
|-----|------|
| `GET /api/graph` | Inline user graph HTML |
| `GET /api/graph/status` | Exists · job status · enabled |
| `POST /api/graph/rebuild` | Enqueue background pipeline |
| `POST /api/graph/query` | Document search (BFS/DFS + excerpt) |

If the graph is missing, a guidance page appears; reopen the modal after extraction finishes. If an older HTML lacks the document-search UI, the server may republish from `graph.json`.

| Pattern | Menu name | Implementation | Layout / visuals |
|---------|-----------|----------------|------------------|
| **pattern1** | Force Atlas | [pattern1_html.py](./graph/lib/pattern1_html.py) | `forceAtlas2Based`. Large `dot` nodes sized by degree, community-colored curved edges (`curvedCCW`), relation labels. INFERRED edges dashed. |
| **pattern2** | Neo4j Explore | [pattern2_html.py](./graph/lib/pattern2_html.py) | Neo4j Explore/Bloom style. Dark canvas, small `dot` nodes, thin gray continuous curves, hub-first labels. Physics: `barnesHut`. |
| **pattern3** | Holistic View | [pattern3_html.py](./graph/lib/pattern3_html.py) | Neo4j Browser-style full overview. `fit` on load. `ellipse` labeled nodes + uppercase relation edges. `forceAtlas2Based`. |

Shared UI: community legend filter, entity text search (label filter), node detail (source · relations), pattern switcher, **Document search** panel.

```text
graph.json (+ communities)
        │
        ▼
  patterns.write_pattern_html(pattern1|2|3)
        │
        ▼
  out/graph.html  ← Ask panel (ask_panel.py) injected
        │  POST /api/graph/query
        ▼
  application/graph_query.query_user_graph()
```

### Pattern traits, pros and cons

All three patterns share the **same `graph.json`**. The difference is what they make visible at a glance.

#### Force Atlas (pattern1)

`forceAtlas2Based` spreads communities; high-degree nodes grow larger; edges show community color + relation labels (INFERRED as dashed).

| Pros | Cons |
|------|------|
| Hub and community structure are intuitive | Dense graphs get cluttered with nodes/labels |
| Relation types and confidence visible on canvas | Force Atlas physics is relatively heavy |
| Balanced for exploration and explanation | Favors local structure over global terrain |

**Best for:** Explaining how concepts cluster and how they relate.

Force Atlas graph view:

<img width="900" src="https://github.com/user-attachments/assets/bd5b4de7-4cbb-41ce-9c0a-fd11d192226d" />

#### Neo4j Explore (pattern2)

Explore/Bloom-style **small dots + thin gray curves**. Edge labels and arrows are mostly hidden; physics uses fast `barnesHut`.

| Pros | Cons |
|------|------|
| Terrain and clusters stay readable at large scale | Relation names/direction only via hover/detail |
| Low visual noise — easy to scroll and zoom | Hub size contrast is weak, so importance is harder to see |
| Stabilization and render are relatively light | Weak for explaining “who references whom” |

**Best for:** Scanning overall shape, density, and community layout of large graphs.

Neo4j Explore graph view:

<img width="900" alt="image" src="https://github.com/user-attachments/assets/b0ac83de-fd49-4f8b-9998-5b1ef78d109a" />

#### Holistic View (pattern3)

Fits the full graph on load; `ellipse` labeled nodes plus uppercase relation names and arrows. Still Force Atlas, with strong overlap avoidance.

| Pros | Cons |
|------|------|
| Full overview and relation labels at once | Overlapping edge labels hurt readability fast |
| Close to Neo4j Browser “schema at a glance” | Label saturation when node/edge counts grow |
| Strong for relation-centric demos | Less clean terrain feel than Explore |

**Best for:** Mid-size graphs where you want one-screen summaries including relation kinds.

**One-liner:** structure/hubs → **Force Atlas**; scale/terrain → **Neo4j Explore**; relations at a glance → **Holistic View**.

Holistic View graph:

<img width="900" alt="image" src="https://github.com/user-attachments/assets/6a5ee1d4-dd66-4d8f-bcad-db66d95f429e" />

---

## How to Search

With the graphify **Skill** enabled in chat, you can ask the agent `/graphify …` style requests (same query / path / explain ideas as folder extract · CLI).

This is a different UI from **Document search** in the Conversation Map HTML. For the in-app panel, see [Document search](#document-search).

### 1️⃣ `/graphify query` - Search by Question

The most basic search method. Ask in natural language; the tool traverses the graph to answer.

```bash
# Default BFS traversal (broad search - "What is X connected to?")
/graphify query "How does RAG work?"

# DFS traversal (deep search - "How does X connect to Y?")
/graphify query "How does the auth module connect to the database?" --dfs

# Token budget limit (default 2000)
/graphify query "What is transformer architecture?" --budget 1500
```

| Mode | Characteristics | Best For |
|------|----------------|----------|
| **BFS** (default) | Broad traversal, starting from nearest nodes | "What is X?", "What is connected to X?" |
| **DFS** (`--dfs`) | Deep traversal, traces specific paths | "How does X connect to Y?" |


### 2️⃣ `/graphify path` - Find the Shortest Path Between Two Concepts

Finds the connection path between two nodes.

```bash
/graphify path "AuthModule" "Database"
/graphify path "RAG" "LLM"
```


### 3️⃣ `/graphify explain` - Explain a Specific Concept

Shows a detailed explanation and connections for a specific node (concept).

```bash
/graphify explain "SwinTransformer"
/graphify explain "RAG"
```

### Adding data

```bash
/graphify /Documents/Docs --update
```

### Adding PowerPoint files

Graphify does not support PowerPoint directly — convert to PDF first. LibreOffice example:

```bash
brew install --cask libreoffice
```

You can also ask in chat to convert a folder:

```bash
Convert the AgentAI ppts under /Downloads/Docs/AgenticAI to PDF. Skip if a PDF already exists.
```

---

## Document search

**Document search** in the graph HTML is separate from the top entity-name filter. Flow: question → related-node traversal → **source-file body excerpts** in one panel. Uses `graph.json` + raw files, with an optional **embedding hybrid** for start nodes (no vector DB — sidecar `out/node_embeddings.json`).

1. **UI** — [ask_panel.py](./graph/lib/ask_panel.py) CSS/HTML/JS is injected into all three pattern HTMLs. **Document search** → enter a question → `POST /api/graph/query` (`credentials: same-origin`).
2. **API** — [routes_graph.py](./application/api/routes_graph.py) resolves the session user’s `graph.json`, then calls `query_user_graph()` in [graph_query.py](./application/graph_query.py).
3. **Start-node matching** (lexical ∪ embedding)
   - Tokenize the question (English ≥3 chars, CJK ≥2).
   - Rank candidates by partial **label** match.
   - If labels miss (or to augment), score nodes whose `source_file` **body** contains query terms — e.g. English labels with a Korean query.
   - **Embeddings**: compare the question to node labels via LiteLLM `titan-embed-v2` (Bedrock Titan Text Embeddings V2, cosine ≥ 0.35) so synonyms like `날씨` ↔ `Weather` can seed traversal without a substring hit. Built on publish/`republish` into `out/node_embeddings.json`; lazy rebuild at query if missing/stale. Falls back to lexical-only when the gateway is unavailable.
4. **Graph traversal** — default **BFS** (depth 3), optional **DFS** (depth 6). Collect related nodes/edges, rank by relevance, truncate by token `budget`.
5. **Source excerpts** — read each matched node’s `source_file` only under allowed roots; show paragraphs overlapping query terms, labels, and `source_location`.
6. **Graph highlight** — raise opacity on result nodes; chip click `focus`es that node.

**Embedding config:** Document-search Titan embedding hybrid (vector search) runs only when `application/config.json` has **`hybrid_graph_search`: `"enable"`**. Any other value (or missing) → lexical only. Default in this repo is `"enable"`.

Gateway: with `llm_gateway_url` / `llm_gateway_key`, calls LiteLLM `titan-embed-v2`; otherwise Bedrock `amazon.titan-embed-text-v2:0`. Override with `GRAPHIFY_EMBEDDING_MODEL` / `GRAPHIFY_EMBEDDING_DIM`.

In-app document search reuses the same BFS/DFS/`budget` ideas as CLI `/graphify query` (CLI itself stays lexical). Pipeline and LLM settings: [graph/README.md](./graph/README.md).

Document search finds related nodes from start nodes:

<img width="420" height="415" alt="image" src="https://github.com/user-attachments/assets/6c352951-74cc-4ef7-a621-a2b8a6941645" />

And pulls related passages from the corpus:

<img width="368" height="451" alt="image" src="https://github.com/user-attachments/assets/00f5d8cf-c0ac-427f-b1e5-6ace6ba1daca" />

---

## Context Window Management

긴 대화·거대 도구 결과(문서 fetch 등)를 처리하기 위하여 [runtime_agent/langgraph/langgraph_agent.py](./application/langgraph_agent.py)는 **두 계층**으로 컨텍스트를 관리합니다. 도구 출력 크기를 제한하고, 토큰이 임계치 이상이면 Codex처럼 compaction을 수행합니다. checkpointer·UI의 전체 대화는 유지하고, **모델에 넣는 입력만** 줄입니다.

```text
call_model 파이프라인
  sanitize (Bedrock용)
    → Tool Result Cap          # Codex: ~10k tok, head+tail
    → thinking sanitize
    → Codex Compaction         # 토큰 90% 임계치 + handoff 요약
    → system + messages → LLM
```

| 계층 | 역할 | 기준 |
|------|------|------|
| **Tool Result Cap** | 개별 도구 출력 크기 억제 | **~10k tokens**, head+tail middle truncate, **LLM 요약 없음** |
| **Conversation Compaction** | 대화가 길어질 때 오래된 구간을 handoff 요약으로 접기 | tokens (window의 90%), Codex local 스타일 |

#### Tool Result Cap (Codex local)

Compaction만으로는 **한 턴 안의 거대 `ToolMessage`**(예: `web_fetch`의 `get_raw_text`, MCP 조회 JSON)를 막지 못합니다. OpenAI Codex와 같이 **토큰 예산 + 가운데 truncate(head+tail)** 로 자릅니다. **LLM으로 도구 결과를 요약하지 않습니다.**

참고: [Codex truncate.rs](https://github.com/openai/codex/blob/main/codex-rs/utils/string/src/truncate.rs), 기본 `tool_output_token_limit` ≈ 10,000 tokens.

**기본값**

| 항목 | 상수 | 값 |
|------|------|-----|
| 도구 결과 1개 | `TOOL_RESULT_MAX_TOKENS` | **10,000** tokens |
| 토큰 추정 | `approx_tokens_from_text` | UTF-8 bytes / 4 |
| 자르기 | `truncate_middle_with_token_budget` | head 50% + tail 50%, 가운데 삭제 |
| 턴 합산 budget | (없음) | Codex와 같이 **결과마다 독립** cap |

**초과 시 형태**

```text
Warning: truncated tool output (original token count: N)
<head>…M tokens truncated…<tail>
```

마커/`Warning` 헤더는 retained text 예산 바깥에 붙습니다(Codex와 동일).

**삽입 위치**

1. **`_action_node`** — `ToolNode.ainvoke` 직후, state/checkpointer에 넣기 **전** (`_cap_tool_node_result`)
2. **`call_model`** — Bedrock용 메시지 정규화 후 `cap_tool_messages` 재적용 (옛 체크포인트 방어)

UI/SSE의 `truncate_for_stream`(약 8k)과 **별개**입니다. `tool_call_id`는 유지됩니다.

```python
# runtime_agent/langgraph/langgraph_agent.py
TOOL_RESULT_MAX_TOKENS = 10_000

def truncate_middle_with_token_budget(content, *, max_tokens=10_000) -> str: ...
def cap_tool_messages(messages, *, per_result_max_tokens=10_000) -> list: ...
def _cap_tool_node_result(result) -> dict: ...
```

단위 테스트: [runtime_agent/langgraph/test_tool_result_cap.py](./application/test_tool_result_cap.py)  
(head+tail 보존, 결과별 독립 cap, 요약 헬퍼 부재, 뒤 턴 본문 보존)

#### Conversation Compaction (Codex local)

OpenAI Codex **로컬** compaction을 LangGraph/`call_model`에 맞게 이식했습니다. 대화가 모델 context window의 **약 90%**에 이르면 오래된 구간을 handoff 요약으로 접고, 최근 사용자 발화와 **현재 턴**만 자세히 남깁니다.

참고 모델: [Codex Book — Compaction](https://xjli1972.github.io/the-codex-book-public/ch08-compaction.html), [codex compact.rs](https://github.com/openai/codex/blob/main/codex-rs/core/src/compact.rs)

**기본값**

| 항목 | 상수 | 값 |
|------|------|-----|
| 트리거 | `COMPACTION_TRIGGER_FRACTION` | context window의 **90%** |
| Hard cap | `COMPACTION_HARD_FRACTION` | **95%** (초과 시 retain user 예산 축소) |
| 최근 user 유지 | `COMPACTION_RETAIN_USER_TOKENS` | **20,000** tokens (newest-first) |
| 토큰 추정 | `approx_tokens_from_text` | UTF-8 bytes / 4 (Codex `APPROX_BYTES_PER_TOKEN`) |
| 요약 목표 | `COMPACTION_SUMMARY_TARGET_CHARS` | **8,000** chars |
| 기본 window | `COMPACTION_DEFAULT_CONTEXT_WINDOW` | **200,000** |

`get_model_context_window(model_id, model_type)`가 모델별로 window를 고릅니다. 예: Claude 1M급 ID → 1,000,000, OpenAI/GPT → 272,000, Nova/Ergo → 300,000, 그 외 → 200,000.

**State 필드** (모델 입력용 메타; UI 메시지 삭제 아님)

| 필드 | 의미 |
|------|------|
| `conversation_summary` | 지금까지 접힌 구간의 handoff 요약 텍스트 |
| `conversation_summary_through` | `messages`에서 이미 요약에 포함된 선두 인덱스 (증분 요약용) |

**모델 입력 레이아웃 (compaction 후)**

1. `[conversation summary]` — Codex식 checkpoint (Progress/Decisions, Constraints, Next steps, Critical data)
2. 최근 **HumanMessage**들 — ≤20k tokens, newest-first. 오래된 assistant/tool 본문은 verbatim으로 두지 않고 요약에 흡수
3. **마지막 HumanMessage → 끝까지** (`current_turn_tail`) — 해당 턴의 `AIMessage` / `ToolMessage` 쌍을 **그대로** 유지

3번은 Codex 원본(최근 user만 유지)과 다른 **필수 적응**입니다. Bedrock/LangGraph는 미해결 `tool_calls`↔`ToolMessage` 쌍이 필요하므로, 방금 받은 `use-context` 등 현재 턴 도구 결과를 요약만으로 대체하면 API 오류나 “본문을 못 봤다” 응답이 납니다.

**동작 단계**

1. `estimate_model_input_tokens` — 가능하면 최근 `AIMessage.usage_metadata`를 앵커로 쓰고, 그 이후 메시지만 bytes/4로 가산. 없으면 summary + uncovered tail을 bytes/4로 추정.
2. `tokens <= 90% * window` — 추가 compact 없이, 이미 요약이 있으면 `summary + retained users + tail` 뷰 유지.
3. 초과 시 — `conversation_summary_through`부터 **마지막 Human 직전**까지를 `summarize_conversation_segment`로 증분 요약.
4. `_retain_recent_user_messages` — 마지막 Human 이전의 실제 사용자 발화를 newest-first로 최대 20k tokens 복원.
5. `through`를 마지막 Human 인덱스로 갱신해 다음 호출에서 같은 구간을 재요약하지 않음.
6. 요약 실패 시 — 새 summary 없이 retained users + current-turn tail만 유지 (fallback).
7. 뷰가 95% hard cap을 넘으면 retain user 예산을 줄여 재구성.

```python
# runtime_agent/langgraph/langgraph_agent.py
COMPACTION_TRIGGER_FRACTION = 0.90
COMPACTION_HARD_FRACTION = 0.95
COMPACTION_RETAIN_USER_TOKENS = 20_000

def approx_tokens_from_text(text) -> int: ...
def get_model_context_window(model_id=None, model_type=None) -> int: ...
def estimate_model_input_tokens(messages, *, prior_summary="", prior_through=0) -> int: ...
def compact_messages_for_model(messages, *, prior_summary="", prior_through=0, context_window=...) -> tuple[list, str, int]: ...
def summarize_conversation_segment(messages, *, prior_summary="", target_chars=...) -> str | None: ...
```

단위 테스트: [runtime_agent/langgraph/test_conversation_compaction.py](./application/test_conversation_compaction.py)  
(트리거 미달 no-op, current-turn tool pair 보존, 증분 요약, fallback, retain user 예산, window 분기)

**Session Storage와의 관계**

- checkpointer(SQLite)에는 **전체 대화 이력**이 남습니다. Codex처럼 `replace_compacted_history`로 UI/롤아웃을 물리 교체하지 않습니다.
- compaction·cap은 LLM 컨텍스트 관리용이며, 화면 타임라인의 tool 결과 표시와는 별개입니다(SSE는 별도 truncate).

**CloudWatch 로그 키워드**

| 로그 | 의미 |
|------|------|
| `tool result truncated (codex middle):` | Tool Result Cap (head+tail) 적용 |
| `compacted conversation (codex-local):` | 대화 요약 성공 후 모델 뷰 재구성 |
| `compaction fallback without new summary (codex-local):` | 대화 요약 실패, users+tail만 유지 |

#### 두 계층의 관계 / 업계 대비

| 보호 | 무엇을 줄이는가 | 무엇을 못 막는가 |
|------|-----------------|------------------|
| Tool Result Cap (Codex middle) | **개별** tool 결과 크기 (~10k tok) | 오래된 대화 턴 자체 |
| Conversation Compaction | 오래된 **대화** (요약 + 최근 user) | 한 턴 안의 거대 tool 결과 |

**정상 구성 = Tool Result Cap + Codex Compaction.** 둘 다 `call_model` 경로에서 순서대로 동작합니다. 도구 결과에는 LLM 요약을 쓰지 않고, 대화가 길어질 때만 compaction 요약을 씁니다.

| | Codex (참고) | llm-wiki (current) |
|--|--------------|---------------------|
| 대화 압축 트리거 | window **90%** tokens | 동일 |
| 대화 압축 후 유지 | 최근 user ≤20k tok + summary | 동일 + **current-turn tail** (Bedrock용) |
| Tool 출력 | ~10k tok, **head+tail**, 요약 없음 | **동일** |
| History | compaction 시 세션 history 교체 가능 | checkpointer/UI **유지**, 모델 뷰만 압축 |

## How to Run

### Prerequisites

- Python 3.11+ recommended, Node.js (frontend build)
- (Optional) AWS credentials — Bedrock for chat and graph extraction
- (Optional) LiteLLM gateway URL/Key — `application/config.json`
- `graph/` pipeline: `cd graph && pip install -r requirements.txt` (graphifyy, etc.)

### Install and start

```bash
git clone https://github.com/kyopark2014/llm-wiki
cd llm-wiki && pip install -r requirements.txt

# Build frontend, then FastAPI on port 8501
./run_local.sh

# Or
cd application/web && npm install && npm run build && cd ../..
uvicorn application.server:app --host 0.0.0.0 --port 8501
```

Browser: [http://localhost:8501](http://localhost:8501)

- On first visit, enter a User ID; the session is kept via cookie. The sidebar brand shows **LLM Wiki (user)** (`projectName`: `llm-wiki`).
- The Agent runs as **local LangGraph**, not AgentCore Runtime.
- AgentCore Memory uses the name derived from `projectName` with `-`→`_` (`llm_wiki`). `application/config.json` fields `memory_id` / `agentcore_memory_role` are filled by the installer.
- For Conversation Map: accumulate chats, enable the feature in Settings, and run rebuild/pipeline if the graph is missing.
- AWS infra (S3 · IAM · Memory, etc.): `python installer.py` / tear down: `python uninstaller.py` (`project_name`=`llm-wiki`).

Frontend-only development:

```bash
cd application/web && npm run dev   # Vite :5173, /api → :8501 proxy
# other terminal
uvicorn application.server:app --host 0.0.0.0 --port 8501
```

---

## Execution Results

Running `/graphify contents/` builds a graph from files in the contents folder:

<img width="723" height="510" alt="image" src="https://github.com/user-attachments/assets/366be416-3179-4072-bb2e-981b7b4e50ea" />

Then `/graphify query "How to transition from RAG to LLM Wiki?"` queries the graph:

<img width="728" height="667" alt="image" src="https://github.com/user-attachments/assets/b99ba277-445c-47ee-80a6-6a20d4b1dbd9" />

Final answer example:

<img width="676" height="762" alt="image" src="https://github.com/user-attachments/assets/d0fea24b-e907-4c60-a1f0-4cee72c45a23" />

---

## Reference

[RAG Is Not Enough. Karpathy Just Showed Us What Comes Next.](./contents/rag_vs_llm_wiki_summary.md)

[What Karpathy's Second Brain Looks Like Inside a Real Business](./contents/karpathy_second_brain_in_business_summary.md)

[Andrej Karpathy let an agent run overnight on his own model.](./contents/karpathy_autoresearch_overnight_summary.md)

[Karpathy on AI Coding Agents](./contents/karpathy_ai_coding_agents_summary.md)

[Andrej Karpathy Just Redefined the "Second Brain", and It Has Massive Implications for Enterprise Innovation.](./contents/karpathy_second_brain_enterprise_summary.md)

[Karpathy's viral LLM Knowledge Base blueprint](./contents/karpathy_viral_llm_knowledge_base_blueprint_summary.md)

[safishamsi / graphify](https://github.com/safishamsi/graphify)

[graph/README.md](./graph/README.md) — pipeline, LLM, and session path details

[README.md](./README.md) — Korean
