# Benchmark V3: adaptive non-evicting GraphRAG

This directory is a pre-registered, project-authored holdout for the CampusMind
policy corpus. It is an internal benchmark, not an independent human blind
review or a substitute for field validation.

## Frozen experiment

`freeze.py` records SHA-256 digests for the 60 questions, labels, scorer,
runner, verifier, tests, this protocol, the corpus and graph construction, the
two retrieval implementations, and the historical V2 frozen inputs. Run the
freeze once after all code is final. Live collection refuses to overwrite an
existing receipt or partial file. The historical V2 freeze and receipt are
inputs to the V3 freeze and must remain byte-for-byte unchanged.

The 60 questions contain 30 cross-document or version-comparison questions, 15
numeric or exception-boundary questions, and 15 questions that require refusal
without citations. They are disjoint from the V2 question set by normalized
text. Gold labels are never passed to retrieval or prompt construction.

## Three arms

Every question runs through three retrieval arms in a rotating order:

- `bm25`: lexical BM25 only.
- `graph_v1`: the archived V1 graph fusion used as the negative control.
- `adaptive_v2`: BM25 top-six anchors are never evicted. Spare slots may add a
  missing facet, a real cross-document two-hop bridge, or an explicitly named
  corresponding regulation version. A confident single-document request with
  no missing facet returns BM25 unchanged.

The runner and verifier recompute prompt hashes from the actual request bytes.
The V1 and adaptive prompts must differ from BM25 and V1 respectively on every
question. On the primary 30-question cross-document endpoint, adaptive V2 must
differ from BM25. Adaptive V2 and BM25 may have identical prompts on a
non-cross question when the zero-eviction contract intentionally returns the
same BM25 evidence. This equality is expected and is reported explicitly; no
arm name or artificial noise is inserted to create a different prompt.

## Cost and collection

The configured fixed endpoint is DeepSeek with `deepseek-flash`, temperature
zero, disabled thinking, JSON output, and a 380-token output cap. The total
estimated tariff cap is CNY 1.5. Before every call, the runner requires the
already estimated cost plus a CNY 0.07 worst-case reservation to remain within
the cap. The reservation covers 32,000 prompt bytes at the cache-miss rate and
380 output tokens. After every response, actual token accounting must remain
within the cap.

Each receipt row records candidate IDs, graph chains, prompt and response
hashes, monotonic timestamps, token usage, latency, and retrieval time. HTTP
failures stop immediately without retry. The partial JSONL stream is fsynced
after every call.

## Reproduction

```powershell
python -B competition/daily-ai/benchmark_v3/freeze.py
python -B competition/daily-ai/benchmark_v3/freeze.py --verify
python -B competition/daily-ai/benchmark_v3/run_benchmark_v3.py `
  --output competition/daily-ai/benchmark_v3/runs/deepseek-benchmark-v3.json
python -B competition/daily-ai/benchmark_v3/verify_benchmark_v3.py `
  --report competition/daily-ai/benchmark_v3/runs/deepseek-benchmark-v3.report.json
```

The verifier is offline. It recomputes retrieval, prompts, exact answer
judgments, wrong-evidence counts, abstention zero-citation rates, P50/P95
latency, token cost, and exact two-sided McNemar tests for adaptive V2 against
both controls. The primary paired endpoint is the 30 cross-document questions.
Results must be reported regardless of direction or statistical significance.
