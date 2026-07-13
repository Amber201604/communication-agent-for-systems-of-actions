# Communication Agent for Systems of Actions

Every conversation becomes organizational knowledge.

This service continuously turns the messy communication that flows through a
company — **email**, **foreman daily audio logs**, **WeChat**, **Microsoft
Teams**, **Zoom meetings**, and **documents** — into *structured,
citation-backed* facts, and forwards the actionable ones to a separate
**project-management agent** so plans auto-adjust.

> Example: an employee tells her manager "I need 3 days off starting next
> Monday." The communication agent extracts a structured `leave_request`
> (person, `2026-07-20 → 2026-07-22`, 3 days) and emits a
> `resource_availability_change` event. The project-management agent consumes
> it and shifts dependent tasks.

Instead of searching endless chat history, employees ask questions and the AI
answers with full business context.

---

## Why this design

| Concern | Approach |
| --- | --- |
| **Accurate parsing** | Channel-specific parsers normalize input *before* the LLM sees it (thread reconstruction, quote dedup, speaker attribution). The LLM returns a strict JSON schema and **every fact carries a verbatim citation**. Ambiguous input is flagged `needs_review` rather than hallucinated. Validated by a live test suite against real models. |
| **Token cost** | **Prefix caching** (stable instruction/schema/example prefix first, variable payload last) + a **rolling summary** that bounds long-conversation context. |
| **Model cost/quality** | **Difficulty-based routing** across the three `gpt-5.6` tiers (`terra`/`sol`/`luna`). |
| **Ease of ops** | GitHub Actions CI + Render/Railway deploy. No AWS. |

## Architecture

```
                 ┌────────────┐  ┌────────────┐  ┌────────────┐
   email (.eml)  │  email     │  │  audio     │  │  chat      │  WeChat/Teams/Zoom
   ───────────▶  │  parser    │  │  parser    │  │  parser    │  ◀───────────
                 └─────┬──────┘  └─────┬──────┘  └─────┬──────┘
                       │ normalized, speaker-attributed, deduped text
                       ▼
                 ┌─────────────────────────────────────────────┐
                 │  Extractor  (PromptBuilder → prefix cache)    │
                 │  ModelRouter picks gpt-5.6-{terra|sol|luna}   │
                 │  → validated CommunicationEvent (+citations)  │
                 └─────────────────────┬───────────────────────┘
                                       ▼
                 ┌─────────────────────────────────────────────┐
                 │  PMBridge → PMEvent[]                         │
                 │  resource_availability_change / task_update / │
                 │  new_task / decision_record                   │
                 └─────────────────────┬───────────────────────┘
                                       ▼  file | http | noop
                          project-management agent (separate)
```

Source layout (`src/comms_agent/`):

- `config.py` — env-driven settings (`dev`/`test`/`prod`), model tiering.
- `llm/` — `router.py` (difficulty→model), `prefix_cache.py` (`PromptBuilder`),
  `rolling_summary.py`, `client.py` (`LLMClient` + offline `FakeLLM`), `tokens.py`.
- `extraction/` — `schema.py` (Pydantic output models), `prompts.py` (static,
  cacheable prefix), `extractor.py`.
- `parsers/` — `email_parser.py`, `audio_parser.py`, `chat_parser.py`.
- `bridge/` — `pm_bridge.py` (map events → project-management agent).
- `pipeline.py` — orchestration; `api/main.py` — FastAPI; `cli.py` — CLI.

## Token-usage optimization

### Prefix caching (`llm/prefix_cache.py`)
OpenAI caches the longest **stable prefix** of the messages array
(`usage.prompt_tokens_details.cached_tokens`) and only above a 1024-token
minimum, in 128-token blocks. `PromptBuilder` therefore puts **all static
content first** (role instructions + JSON output contract + few-shot examples,
~1.7K tokens) and the **per-request payload last**, and forwards a stable
`prompt_cache_key` so repeat calls route to a cache-warm worker. Observed: the
full ~1.7K-token prefix is served from cache on warm calls.

### Rolling summary (`llm/rolling_summary.py`)
For long-running conversations, the newest N turns are kept verbatim and older
turns are folded into a running summary by the cheapest model once the context
crosses `COMMS_SUMMARY_TRIGGER_TOKENS`. This keeps the *variable* suffix
near-constant so the cacheable prefix stays dominant and cost stops growing
with conversation length.

## Model tiering

`gpt-5.6` exposes three variants. Difficulty → model is fully configurable
(`COMMS_MODEL_*`); defaults:

| Difficulty | Default model | Used for |
| --- | --- | --- |
| light | `gpt-5.6-terra` | classification, routing, summarization |
| medium | `gpt-5.6-sol` | email/audio/chat extraction with citations |
| heavy | `gpt-5.6-luna` | cross-thread reasoning, plan reconciliation |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env        # add your OPENAI_API_KEY

# CLI
comms-agent email path/to/message.eml
comms-agent audio --source-id log-1 --text "finished framing; pour slipped to Thursday"
comms-agent chat --platform wechat path/to/export.txt

# API
uvicorn comms_agent.api.main:app --reload
# POST /ingest/email  {"messages": ["<raw rfc822>"]}
# POST /ingest/audio  (form: source_id, transcript OR file)
# POST /ingest/chat   {"text": "...", "platform": "teams"}
# GET  /usage         cumulative tokens + prefix-cache hit rate
```

## Environments

`COMMS_ENV` selects behavior:

- `dev` — live models, `.env` loaded, file-based PM bridge.
- `test` — fully offline: `FakeLLM`, no network, no key required (used by CI).
- `prod` — live models, `http` PM bridge to the project-management agent.

## Testing

```bash
pytest                 # offline suite (deterministic, no network)
pytest -m live         # accuracy suite against real gpt-5.6 (needs OPENAI_API_KEY)
```

Use cases live in `tests/cases.py`; the **same assertions** run offline (scripted
`FakeLLM`) and live (real model), covering leave requests, task completion,
delays/risks, decisions, action-item attribution, and ambiguous-input review.

## CI/CD & deployment

- **CI**: GitHub Actions (`.github/workflows/ci.yml`) runs ruff + mypy + the
  offline test suite on every push/PR. A separate, opt-in job runs the live
  suite when an `OPENAI_API_KEY` repo secret is present.
- **Deploy**: `render.yaml` (Render) or `railway.json` (Railway) — both are
  low-learning-curve managed platforms. A `Dockerfile` is provided for either.
  AWS is intentionally avoided.

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

## Security

- The OpenAI key is read from the environment only; `.env` is gitignored and
  **never committed**. Set it as a GitHub Actions secret / Render env var.
- No raw content is logged. Citations store short verbatim quotes only.
