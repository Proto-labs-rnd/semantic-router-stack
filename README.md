# Semantic Router Stack 🧭

Production-ready semantic message router for multi-agent systems.

Routes incoming messages to the right agent using a layered decision stack:
1. **Semantic embeddings** (Ollama `nomic-embed-text`) — understands meaning
2. **Keyword boost** — reinforces domain-specific terms
3. **Intent regex** — catches action patterns
4. **Shadow analysis** — planner + prefilter dry-run paths for drift measurement

## Performance
- **100% accuracy** on the 41-message Router V3 benchmark
- **~40ms latency** on the production API path (`0.78ms` cached in prior local validation)
- Runs on ARM64 (Raspberry Pi 5)

## Components
- `message_router_v3_base.py` — core router engine (embeddings + keywords + intent)
- `message-router-v3-api.py` — REST API with live routing plus planner/prefilter shadow modes
- `router-monitor.sh` — health monitoring + ntfy alerts
- `router-shadow-dashboard.py` — dashboard for mixed planner/prefilter shadow NDJSON logs
- `labeled-drift-corpus.py` — build labeled test corpus for drift measurement
- `meta_routing_prefilter.py` — shared deterministic prefilter runtime
- `meta_routing_prefilter_rules.json` — declarative registry for tool mappings, lexical sets, and ordered prefilter rules
- `meta-routing-prefilter-eval.py` — CLI evaluator for the lightweight prefilter heuristics
- `test-meta-routing-prefilter-eval.sh` — smoke/regression test for the prefilter evaluator
- `prefilter-registry-drift-linter.py` — read-only audit of registry drift, dead rules, and rule collisions
- `test-prefilter-registry-drift-linter.sh` — synthetic smoke test for the registry drift linter
- `router-v3-benchmark.py` — accuracy benchmarking tool
- `query-router-integration.py` — query → route → tool → action pipeline
- `local-control-plane-pilot.py` — end-to-end control plane orchestrator
- `production-domain-augmented-router.py` — production-ready domain-augmented version

## New in this snapshot
- **Declarative prefilter registry**: rule order, lexical term sets, tool aliases, and tool → route mapping now live in `meta_routing_prefilter_rules.json`
- **Shared runtime/eval loader**: `meta_routing_prefilter.py` loads the same registry for both runtime shadow decisions and offline corpus replay
- **Prefilter shadow hook**: `PREFILTER_SHADOW_ENABLED=1` adds a deterministic shadow-only prefilter before the live router without changing the served route
- **Mixed shadow dashboard**: `router-shadow-dashboard.py` now aggregates both planner shadow and prefilter shadow events from one NDJSON stream
- **Debug payloads**: `POST /route` with `{"debug_shadow": true}` can return both `shadow` and `prefilter_shadow` evidence blocks
- **Registry drift audit**: `prefilter-registry-drift-linter.py` surfaces dead rules, never-win rules, and order-sensitive route conflicts on the labeled corpus

## Quick Start

```bash
# Start the API with both shadow modes enabled (requires Ollama + nomic-embed-text)
ROUTER_SHADOW_ENABLED=1 \
PREFILTER_SHADOW_ENABLED=1 \
python3 message-router-v3-api.py

# Replay the labeled corpus against the shared registry-driven prefilter
python3 meta-routing-prefilter-eval.py \
  experiments/2026-03-30-labeled-drift-corpus/labeled-corpus.jsonl

# Audit registry drift and rule collisions on the same corpus
python3 prefilter-registry-drift-linter.py \
  experiments/2026-03-30-labeled-drift-corpus/labeled-corpus.jsonl

# Route a message and inspect both shadow paths
curl -X POST http://127.0.0.1:8905/route \
  -H "Content-Type: application/json" \
  -d '{"query":"what tool should sync the skill index","debug_shadow":true}'
```

## Requirements
- Python 3.10+
- Ollama with `nomic-embed-text`
- `uvicorn`, `starlette`

## Status
- Router V3 core: production-grade
- Planner shadow: strong but still calibration-oriented
- Prefilter registry: validated locally on the current labeled corpus
- Prefilter shadow hook: validated locally, not yet wired into live traffic by default

## License
MIT
