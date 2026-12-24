# Antigravity Handoff — CampusMind 3D Campus & Audit Hardening

## Current Verified State
1. **3D Campus Model (`V3_Interactive_Realism` + Draco Compression)**:
   - Exported to `src/main/webapp/assets/campus-world-v3.glb` with Draco mesh compression (`28,646,004 B -> 2,400,888 B`, **2.29 MB**, 91.6% reduction, zero blind-review leaks in glTF JSON nodes/materials).
   - `ui/src/GeoScene.ts`: `DRACOLoader` (`/assets/twin-codecs/draco/`) + `dracoLoader.dispose()`, dynamic distance-scaled venue sprites & slimmer occupancy beams, `controls.maxDistance = 1450` + `BLENDER_FOG_DENSITY = 0.00034`, compact single-row preset bar, direct 3D building click-to-focus, and `gsap.killTweensOf` tween safety.
2. **Cross-Stack Architectural & Security Audit Hardening (`FIX344`)**:
   - **Java Backend**: Moved RMI eligibility check outside `@Transactional` (`BookingController.java`); added request-scoped identity cache + read-replica `GET` auth (`Identity.java`); 1-roundtrip atomic Lua Redis rate limiter, right-to-left CIDR `X-Forwarded-For` parsing, and default-authenticated `/api/**` + `/compat/**` (`CampusSecurity.java`); structured tool + negation constraints (`AgentActionCards.java`).
   - **Python AI Service**: Shared lifecycle async Redis client + multi-URL identity failover + internal token/subnet guard on `/metrics` & `/internal/face-ready` + full-buffer grounded streaming (`ai-service/app.py`); SQLite WAL + coalescing audit micro-batcher (`store.py`); distributed trash/restore + lexical citation grounding (`knowledge.py`); fault-tolerant JSON triple extraction + entity normalization + Chinese bigram ranking (`graph_rag.py`).
   - **Android & Frontend**: `ReentrantReadWriteLock` concurrent requests + endpoint-tiered timeouts (`android/src/Api.java`); `WeakMap` object-tag `Blob`/`FormData` deduplication (`ui/src/http.ts` + `ui/tests/httpDedup344.cjs`); `TodayCopilot.vue` `loadMemory()` lifecycle + responsive 4-card UI; `CampusMap.vue` glassmorphic 3D `.venue-brief` + blind-review `displayCopy`/`showSourceLinks`; `Chat.vue` smart 3D route origin handoff.
3. **Portable Fast Boot & Live Benchmarks (`BENCH343`)**:
   - `local_run.py`: Tomcat HTTP Gzip compression enabled, auto-syncs `ui-dist`, root `index.html`, `campus-world-v3.glb`, and `twin-codecs`.
   - `portable_accounts.py`: Re-seeds missing H2 demo accounts even when `private-accounts.json` already exists on disk; reads neutral `campus-config.json`.
   - `stop-campus.ps1` / `CampusMind-一键停止.cmd`: String-keyed `OrderedDictionary` PID cleanup across Tomcat, `local_run.py`, H2, RMI, and workspace `uvicorn`.
   - Live portable benchmarks recorded in `docs/BENCH343-portable.md` and `competition/SCORECARD.md`.

## Remaining Non-Code Competition Gates (Before 2027-01-15 / Regional Finals)
1. **Real Cloud-Model 30-Question RAG/GraphRAG Blind Test & Docker Dual-Node Load Test**:
   - Run `competition/daily-ai/eval_rag_graphrag.py` against a live cloud LLM + Qdrant/Neo4j stack, and run `lab/measure.py` against the Docker Compose dual-node MySQL/Redis topology.
2. **Consented Human Paired Study & Android Real-Device Screen Recording**:
   - Collect 12–18 real student paired A/B/C trials (`competition/study.html` + `lab/paired281.py`) and complete USB/HTTPS real-device Android v0.13 walkthrough + camera QR/OCR verification.
3. **Blind-Review Packaging**:
   - Package with `python -B competition/blind-review/export.py --verify` and exclude `blender-project/`, `.agents/`, and legacy internal lab scripts from any blind-review archive.
