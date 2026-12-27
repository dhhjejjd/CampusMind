# 自然语言制度零调参留出集（natural-policy-holdout-v1）

本目录是 CampusMind 的第二套公开留出协议。它与历史的 `holdout368/` 并列保留，不能互换。`holdout368/` 记录较早的公开规章运行，`holdout/` 使用六份中性制度文档，重点检查自然语言长段、表格条款、跨文档多跳和越界拒答。

## 冻结内容

- `corpus/` 有六份不含真实校名的制度文档，覆盖选课退补选、图书馆借阅逾期、体育馆预约安全、社团场地申请、竞赛报销与学分认定、校医院转诊。
- `questions40.json` 有 40 题，其中 15 道单文档事实题、15 道跨段落或跨文档多跳题、10 道语料未覆盖的拒答题。
- `freeze.json` 绑定题集和六份文档的 SHA-256。冻结后不修改题面、事实组、提示词或阈值来美化结果。

## 一次性运行协议

运行器不读取题目 `sourceIds` 来缩小候选文档。两个实验臂都从六份冻结文档构造候选。GraphRAG 臂调用仓库的 `ai-service/graph_rag.py` 关系抽取与 `rank_edges` 排序，回答通过 `ai-service/knowledge.py` 的引用接地校验。每题只请求一次每个实验臂，题目顺序交错，禁止根据首轮结果重刷。

`run_service_holdout.py` 是端到端入口。它把六份文档上传到新的空 scope，等待 `ai-service` 索引完成，再以 `mode=rag` 和 `mode=hybrid` 请求生产 `/ask`。`hybrid` 由服务端进入 `knowledge.retrieve` 和 `graph_rag.search`，而不是在评测脚本里拼接邻行。每题每臂只请求一次，题目顺序交错，禁止根据首轮结果重刷。

```powershell
$env:CAMPUS_HOLDOUT_TOKEN = '<operator-supplied service token>'
python -B competition/daily-ai/archive/natural-v1/run_service_holdout.py `
  --base-url https://<campusmind-ai-service> `
  --uid holdout371 `
  --scope natural-policy-v1-20261227 `
  --model '<operator-declared deployment model>' `
  --output competition/daily-ai/archive/natural-v1/runs/natural-policy-service.json
```

该端到端运行需要一个已配置 Qdrant、Neo4j、嵌入模型、重排模型和上游生成模型的真实 `ai-service`。本机目前只完成了下面的模块级回放，因此 `receipt.json` 明确标记 `httpServiceEndToEnd=false`，不能被写成生产服务实测。服务端运行器的回执应单独保存，拿到真实部署后再做人工裁决。

`run_holdout.py` 是模块级零调参回放，用于在无服务依赖时验证同一套 `content.py`、`graph_rag.py` 和 `knowledge.py` 的候选、图排序和引用校验。它不冒充 HTTP 入库、索引 worker 或生产容量证据。

模型路由和返回模型会写入回执，不能把兼容网关标签冒充供应商签章。

```powershell
$env:CAMPUS_HOLDOUT_TOKEN = '<operator-supplied token>'
python -B competition/daily-ai/archive/natural-v1/run_holdout.py `
  --api-url https://api.deepseek.com/v1 `
  --model deepseek-chat `
  --output competition/daily-ai/archive/natural-v1/runs/natural-policy-holdout-v1.json
```

服务回执文件不可覆盖，且只保存脱敏的服务地址主机名、文档哈希、来源块编号、引用、词面筛查、延迟和 token 计量。不要把令牌、原始响应、私人文档或本机路径提交到仓库。

## 本轮回执与边界

`receipt.json` 是一次固定提示词、零调参、交错 80 次回答请求加 20 次关系抽取请求的脱敏回执。它由本机 WorkBuddy OpenAI-compatible gateway 返回 `workbuddy-ai/deepseek-v4.1-flash`，不是 DeepSeek 官方签章。当前回执的原始词面筛查结果如下，但它不具备组间对照资格。

| 指标 | RAG | GraphRAG |
|---|---:|---:|
| 可答题词面筛查 | 36.67% | 36.67% |
| 多跳词面筛查 | 13.33% | 20.00% |
| 多跳净差 |  | **不计入（对照无效）** |
| 拒答零引文率 | 100% | 100% |
| P95 延迟 | 6710 ms | 7233 ms |

整轮输入 280,987 tokens、输出 38,410 tokens，按回执中的公开单价占位估算 ¥0.869254。该数字是本次兼容网关回执的估算成本，不是采购账单。离线审计发现 40/40 对的 `promptSha` 和候选块完全相同，普通臂也注入了相同图上下文，因此不能把两臂差异解释为 GraphRAG 增益。旧增益结论已撤回，回执保留作为失败审计样本。

“词面筛查”只表示事实组字符串命中并通过引用结构门禁。它没有经过逐题人工语义裁决，不得写成正式准确率、真人效果或生产收益。真机、真实学生和机构账单仍属于待验证范围。

## 离线复算

```powershell
python -B competition/daily-ai/archive/natural-v1/test_holdout.py
python -B competition/daily-ai/archive/natural-v1/verify_holdout.py
```

复算器只读冻结文件和既有回执，不发起网络请求或付费模型调用。它独立检查哈希、候选范围、成对行数、交错顺序、引用接地、拒答零引文、成对输入差异、P95、成本和脱敏规则。发现相同输入时输出 `ARCHIVED_INVALID_CONTROL`，并将多跳净差置空。使用 `--require-valid` 可把无效对照作为门禁失败。
