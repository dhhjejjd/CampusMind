# CampusMind 竞赛证据评分卡

本页只汇总已经运行的本地证据，并明确区分评分器自检、受控浏览器对照、代码门禁与仍需真实服务的结果。原始输出保存在 `competition/daily-ai/results/`，不得把自检分数写成真实模型成绩。

## 已运行证据

| 证据 | 原始输出 | 实际结果 | 能证明 | 不能证明 |
| --- | --- | --- | --- | --- |
| 30 题评分器与同义词策略 | [scorer-self-test.json](daily-ai/results/scorer-self-test.json) | 30 题自检准确率 1.0、严格命中率 1.0、引用溯源率 1.0、拒答正确率 1.0 | 评分器能处理严格命中、拒答、同义词救援、错误答案与无效引用 | 真实 RAG、GraphRAG 或任一模型的回答质量 |
| Action Card 交互成本 | [path-cost.json](daily-ai/results/path-cost.json) | 10 次受控任务；传统流程 5 次交互，实际 `ActionCards.vue` 路径 2 次，交互减少 60% | 同一合成任务下，受控卡片减少 3 次明确点击或输入 | 真人学习曲线、生产任务时长或所有用户都会节省相同时间 |
| 动作契约 | `ui/tests/actionCards.cjs`、`AgentActionCards319Test` | 前后端均复算确认标记，拒绝只读动作被改写为需确认 | 白名单和确认语义一致 | 真实模型永远不会生成异常内容 |
| 匿名材料 | `competition/blind-review/README.md` | 自动扫描扩至源码、配置和构建产物；候选仍为人工 `BLOCKED` | 自动规则可复现且不宣称官方匿名通过 | 间接身份、素材许可、团队授权和官方形式审查已经通过 |

## 评分器输出

`scorer-self-test.json` 的运行类型明确为 `self-test-only`。30 题中有 24 道可回答题和 6 道必须拒答题，输入为内存合成响应，延迟字段固定为 1 ms，不能用于性能结论。

同义词策略在 `semantic_groups.json` 中显式维护。总分同时输出：

- `strict_accuracy`：原冻结关键词的严格规范化子串命中。
- `accuracy`：严格命中或经过审核的同义词命中。
- `synonym_rescued`：同义词单独挽回的题数。
- `citation_traceability`：回答引用编号必须存在，来源必须有文档与位置，且来源文本支持命中概念。
- `strict_citation_traceability` 与 `citation_failures`：把仅由同义词支持的溯源和严格溯源分开，并统计不可溯源题数。
- `failure_cases`：保存缺失关键词、失败原因、引用编号、错误类型和截断回答，不保存凭据。

当前没有启用 LLM-as-Judge。这样做的好处是评分可离线复现，局限是无法认可未收录的合理改写。新增同义词必须经过评审，不能按测试结果临时放宽。

## 失败案例与边界

评分器契约用例实际验证了六类结果：

| 用例 | 预期 | 结果 |
| --- | --- | --- |
| 回答“晚上十点”，来源写“22:00” | 同义词救援成功，严格命中失败，引用仍可溯源 | 通过 |
| 题目期望“22:00”，回答“23:00” | 准确率失败，保留缺失词 `22:00` | 通过 |
| 回答只引用 `[2]`，来源只有 `ref=1` | 答案文字即使命中也不得记为可溯源 | 通过 |
| 同义词命中，但来源只含无关文本 | 答案可以命中，引用不得记为可溯源 | 通过 |
| 拒答题使用拒答措辞却附带引用 | 拒答正确但引用不被接受，记录 `abstention_with_citation` | 通过 |
| 请求返回超时错误 | 不计为正确，记录 `request_error` | 通过 |

仍未完成真实服务的 RAG 与 GraphRAG 配对运行。执行者需要提供已索引同一合成手册的隔离账号、实际模型标识和只从安全环境读取的令牌，然后运行：

```powershell
python -B competition/daily-ai/eval_rag_graphrag.py `
  --base-url http://127.0.0.1:8090 `
  --model $env:CAMPUS_MODEL --uid demo --scope personal `
  --modes rag,graphrag --output competition/daily-ai/results/live-run.json
```

在该命令产出 `kind=live-service-run` 前，本项目不报告模型准确率、模型延迟优势或 GraphRAG 优于 RAG。

## 交互成本输出

`path-cost_eval.cjs` 启动隔离 Vite 服务，在无头 Chrome 中加载 `ui/path-cost-fixture.html`。右侧挂载真实生产组件 `ui/src/components/ActionCards.vue`，左侧是同一合成任务的五步传统列表流程。10 次测量的交互次数是确定性计数，毫秒数包含 Playwright 动作调度开销，只作辅助信息。

本次本地运行的浏览器版本为 Chrome `159.0.8154.110`，视口 `1100×760`：

| 路径 | 明确交互 | 平均自动化墙钟时间 | P95 |
| --- | ---: | ---: | ---: |
| 传统列表流程 | 5 | 109.14 ms | 116.00 ms |
| 受控 Action Card | 2 | 54.81 ms | 59.73 ms |

这项结果证明受控任务减少三次交互。它是合成夹具，不是用户研究；时间和操作数不应外推为生产性能或真实学习效果。

固化 JSON 是 2026-12-23 在本地 Windows Chrome 的一次实际输出。CI 会用 Ubuntu runner 自带浏览器重跑 3 次作为冒烟检查，因此浏览器版本与毫秒数不会被要求逐字复现；交互次数必须保持 5 与 2。

## 竞赛维度对应

| 维度 | 已有证据 | 仍需补齐 |
| --- | --- | --- |
| 技术深度 | 同义词与严格命中分开计分、引用反例、动作契约负例 | 真实模型 RAG/GraphRAG 配对结果 |
| 应用价值 | 受控任务交互从 5 次降至 2 次；单校成本与推广路径见 [BUSINESS_VALUE.md](BUSINESS_VALUE.md) | 真人试点、学校报价与真实节省工时 |
| 软件工程 | 原始 JSON、固定命令、CI 重跑、失败案例保留 | 外部审计与官方赛题附件核对 |
| 可信 AI | 同义词显式白名单、引用不支持时失败、人工确认契约 | 更大规模盲测与模型漂移监测 |

所有结论继续遵守 [HANDOFF.md](HANDOFF.md) 中的匿名、隐私、真机和外部证据边界。
