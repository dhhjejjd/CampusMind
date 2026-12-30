# Traceability matrix

This matrix maps the competition evaluation topics to the implemented capability, source path and repeatable evidence. A result is marked measured only when a repository receipt or test can be rerun. External human, device and cluster work remains explicitly pending.

| Evaluation topic | Capability and implementation | Automated verification or receipt | Evidence status |
|---|---|---|---|
| Innovation and application value | Natural-language slot grounding, composite workflow preview, optimistic confirmation lock and retractable state machine | `src/main/java/campus/agent/`, `AgentWorkflow*Test`, `competition/resilience/resilience-receipt.json` | Measured in synthetic isolated HTTP fixtures |
| Innovation and application value | Sentence-closed RAG grounding and refusal contract | `ai-service/knowledge.py`, `ai-service/test_*.py`, `competition/daily-ai/benchmark_v2/` and `benchmark_v3/` frozen receipts | Measured cloud calls, internally authored frozen sets |
| Innovation and application value | Policy Guard before action and evidence references | `ai-service/policy_guard.py`, `src/main/java/campus/agent/AgentWorkflowService.java`, policy guard tests | Measured with deterministic and unavailable fallbacks |
| Innovation and application value | Offline two-slot OCR with EXIF removal and bounded concurrency | `ai-service/image_extract.py`, `ocr.cjs`, `ai-service/test_image_extract.py`, resilience receipt | Measured local fault injection |
| Software technology | Deterministic itinerary local reordering and 833 KB neutral 3D world | `ui/src/geo.ts`, `ui/twin/`, `src/main/webapp/assets/campus-world-neutral.glb`, `lab/map-glb327.mjs` | Measured local geometry and picking probes |
| Software technology | Layer boundaries and dependency graph | `lab/architecture_check.py`, Java package graph | PASS with zero cycles and zero wildcard imports |
| Software engineering quality | Quantitative backend and AI coverage | `target/site/jacoco/jacoco.xml`, `target/site/ai-coverage.json`, `lab/coverage_report.py` | Java 372 tests / 0 skipped, lines 68.21%, branches 55.61% on the repeat build. See section 1.1 of [the test report](TESTING-PERFORMANCE-REPORT.md) for both runs. CampusSecurity lines 97.28%, branches 96.70%. AI 150 tests / 0 skipped, statements 81.34%, branches 73.35% |
| Software engineering quality | External Tomcat dispatch and failover | `ops/ConfigureTomcat.java`, `lab/virtual_threads.py`, `competition/dualnode/verify_docker_failover_check.py` | Local Tomcat on JDK 21 returned 200 with platform and virtual threads. Docker failover remains pending external verification. |
| Software engineering quality | Compiled classes, packaged bytecode and coverage scope | `lab/architecture_check.py`, `lab/graph198.py`, `lab/coverage_report.py`, `lab.test_architecture_check`, `lab.test_graph198` | Rejected an obsolete source and three stale WAR entries. Verified 235 class files against the rebuilt WAR. |
| Software technology | REST/Android route compatibility after JSP removal | `src/main/java/campus/web/`, `android/src/`, `src/test/java/campus/AndroidRoutesTest.java` | Verified by Java tests and route scan |
| Software engineering quality | Reproducible Python environment and dependency recovery | `ai-service/requirements.txt`, `test-requirements.txt`, `test_dependency_recovery.py` | 150 AI-service tests passed, 0 skipped in current environment |
| Software engineering quality | Clean source export and reverse blind-review scan | `competition/export_submission.py`, `competition/blind-review/check.py` | Must be rerun for each export |
| Software engineering quality | Portable cold-start template integrity | `portable-template/`, `lab/build_portable_template.py`, `lab/measure_coldstart.py`, `competition/resilience/perf-coldstart-receipt.json` | Receipt status records measured or pending honestly |
| Software engineering quality | Front-end type safety and production bundle | `ui/tsconfig.json`, `package.json`, `npm run typecheck`, `npm run build` | Current typecheck passed, build pending final run |
| Software process | Frozen benchmark provenance and anti-tamper checks | `competition/daily-ai/*/freeze.json`, `verify_frozen_baseline.py` | Historical directories are immutable for this change |
| Software process | Report and evidence consistency | `lab/docs326.py`, `competition/test_scorecard390.py`, `competition/SCORECARD.md` | Rerun after receipt updates |
| Software process | Android reproducibility gate | `lab/mobile_gate292.py`, `android/build.py`, `android/tools/bootstrap.py` | Rerun in configured Android toolchain |

## Evidence boundaries

Synthetic personas, local browser automation and isolated H2 tests are labelled as such. They do not stand in for a recruited student study, a physical Android phone, or a real multi-host MySQL cluster. Those experiments have scripts and receipt schemas but remain `pending_external` until actually run. No table row above should be read as a claim of external deployment.
