# “AI 融入日常”评测材料

- `questions30.json`：冻结的 30 条合成题，含可回答题与必须拒答题，不含真实学生数据。
- `semantic_groups.json`：只用于显式同义词救援；严格命中与同义词命中分别计分，不使用不可复现的模型裁判。
- `eval_rag_graphrag.py`：对隐私库服务执行 RAG 与 GraphRAG（服务端 `hybrid` 模式）对照；输出严格准确率、同义词辅助准确率、引用溯源率、拒答正确率、失败案例和延迟。
- `path_cost_eval.cjs`：在受控浏览器夹具中挂载真实 `ActionCards.vue`，与传统多步路径比较明确交互次数。
- `results/`：保存实际运行的自检与浏览器 JSON；`kind` 和免责声明用于阻止把自检写成模型成绩。
- `overreach-report.md`：Agent 越权拦截负例与可复现检查。
- `demo-2min.md`：2–3 分钟现场演示口播流程。

## 运行方式

先做评分器自检（不会调用模型，也不会把结果当成模型成绩）：

```powershell
python -B competition/daily-ai/eval_rag_graphrag.py --self-test
```

重新生成受控交互成本（需要本机 Chromium/Chrome，可用 `CAMPUS_BROWSER` 指定）：

```powershell
node competition/daily-ai/path_cost_eval.cjs `
  --runs 10 --output competition/daily-ai/results/path-cost.json
```

在隔离演示账号的空白 personal 范围上传 corpus.md，等待索引和图谱就绪。仅使用支持图检索的完整服务，记录实际部署模型后执行真实对照：

```powershell
$env:CAMPUS_AI_TOKEN = '仅从安全输入读取'
python -B competition/daily-ai/eval_rag_graphrag.py `
  --base-url http://127.0.0.1:8090 `
  --model $env:CAMPUS_MODEL --uid demo --scope personal `
  --modes rag,graphrag --fail-under-accuracy 0.8 `
  --output work/daily-result.json
```

不要将令牌写入仓库、日志或截图。真实结果的模型、模式、时间和响应哈希由脚本输出，不能用历史回放冒充新的独立盲测。

两组共享稠密与稀疏检索，hybrid 额外使用局部关系与全局社区，不能解释为纯图检索。准确率仍是规范化子串与显式同义词的代理指标，不是人工或模型裁判；引用率要求正文编号、文档位置及来源支持，来源支持同样只接受严格词或该词的显式同义组，并另报 `strict_citation_traceability` 与 `citation_failures`。请求错误计入分母并触发非零退出；答案错误始终计入分母，设置 `--fail-under-accuracy` 后还会触发非零退出。当前仓库只固化带 `synthetic=true` 的 `self-test-only` 与受控浏览器输出，真实服务配对结果必须在获得隔离账号、实际模型和令牌后另行运行，汇总见 [SCORECARD.md](../SCORECARD.md)。合成手册不代表真实制度或产品承诺。
