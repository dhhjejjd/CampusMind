# 323 · 同义词评分、交互成本与竞赛评分卡

原 30 题脚本只做严格关键词命中，合理改写会被误判，失败输出也缺少统一原因。现在 `semantic_groups.json` 只维护同义词，不重复严格词；`accuracy`、`strict_accuracy` 与 `synonym_rescued` 分开输出。加载器限制每组数量与长度，拒绝过短词、跨组重复、严格词重复和与其他严格术语冲突的变体；ASCII 词要求词边界，正向“可以”不匹配“不可以”。引用正文仍须有文档、位置和支持命中概念的来源文本，错误答案、无效引用、拒答附引用和请求错误进入 `failure_cases`；`strict_citation_traceability` 与 `citation_failures` 单独统计，请求错误行的 `abstention_correct` 为假。未启用 LLM-as-Judge，避免不可复现或按答案临时放宽。

新增 `path_cost_eval.cjs` 在隔离 Vite 服务和真实生产 `ActionCards.vue` 上执行受控任务。本地 Chrome 159 的 10 次运行中，传统列表路径为 5 次交互，受控卡片路径为 2 次，减少 60%。`results/path-cost.json` 保存浏览器、视口、原始均值和 P95；文档明确这是合成夹具，不是用户研究或生产性能。

`results/scorer-self-test.json` 由实际命令生成，`kind=self-test-only` 且 summary 带 `synthetic=true`，30 题自检为 1.0，但只证明评分器与契约用例。`competition/SCORECARD.md` 将真实服务 RAG/GraphRAG 标为待完成，没有把自检写成模型成绩。CI 会重跑评分器单测和三次交互对照。
