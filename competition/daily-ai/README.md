# “AI 融入日常”评测材料

校园制度 40 题请从[统一评测入口](holdout/README.md)复核。下方 30 题用于合成验收，统计口径单列。

- `questions30.json`：冻结的 30 条合成题，含可回答题与必须拒答题，不含真实学生数据。
- `eval_rag_graphrag.py`：对隐私库服务执行 RAG 与 GraphRAG（服务端 `hybrid` 模式）对照；输出准确率、引用溯源率、拒答正确率和延迟。
- `overreach-report.md`：Agent 越权拦截负例与可复现检查。
- `demo-2min.md`：2–3 分钟现场演示口播流程。

## 运行方式

先做评分器自检（不会调用模型，也不会把结果当成模型成绩）：

```powershell
python -B competition/daily-ai/eval_rag_graphrag.py --self-test
```

在隔离演示账号的空白 personal 范围上传 corpus.md，等待索引和图谱就绪。仅使用支持图检索的完整服务，记录实际部署模型后执行真实对照：

```powershell
$env:CAMPUS_AI_TOKEN = '仅从安全输入读取'
python -B competition/daily-ai/eval_rag_graphrag.py `
  --base-url http://127.0.0.1:8090 `
  --model $env:CAMPUS_MODEL --uid demo --scope personal `
  --modes rag,graphrag --output work/daily-result.json
```

不要将令牌写入仓库、日志或截图。真实结果的模型、模式、时间和响应哈希由脚本输出，不能用历史回放冒充新的独立盲测。

两组共享稠密与稀疏检索，hybrid 额外使用局部关系与全局社区，不能解释为纯图检索。准确率为关键词命中代理指标，引用率要求正文编号、文档位置及引文关键词对应。错误计入分母并以非零退出。合成手册不代表真实制度或产品承诺。
