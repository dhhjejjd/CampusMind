# 校园制度问答评测

| 目的 | 入口 | 证据范围 |
|---|---|---|
| 复核已有结果 | [离线复算](verify_holdout.py) 和 [请求重建](replay.py) | 已公开题目的模块级回放，不会调用模型 |
| 检查生产链路 | [双账号 HTTP 探针](probe_service.py) 和 [向量探针](probe_vectors.py) | 临时库、合成用户、生成替身 |
| 采集新的制度对照 | [服务客户端](run_holdout.py) | 只接收另行冻结的未使用材料，未产生新成绩 |
| 检查失效历史 | [公开规章](../archive/public-policy-v1/README.md) 与 [自然制度](../archive/natural-v1/README.md) | 两组均不可作增益证据 |

## 采集协议

从独立提交中取得 `freeze.json` 的 SHA-256。清单格式见[结构样例](../archive/natural-v1/freeze.json)。新目录应含六份 Markdown 或 TXT 文件组成的 `corpus/` 和 `questions40.json`，题型为 15 道单文档事实、15 道多跳、10 道拒答。运行前检查清单、文档与题集的字节摘要。程序拒绝这两套已公开题及规范化同文题，仍需人工核实未见性和材料授权。用 `python -B competition/daily-ai/holdout/run_holdout.py --help` 查看参数。服务令牌只从指定环境变量读取。

在专用空范围上传全部文档，等六份索引全部就绪。采集前后核对文档集合、版本和非便携模式。对每题交错提交 `rag` 与 `hybrid`，轮换先后顺序。请求体只含题面和模式，服务负责入库、抽取、检索和引用校验。客户端不向检索器传入标注。全部回答收齐后才做词面筛查。未提供供应商签章、语义裁决或成本回执时不填相应指标。

同一输出路径使用独占日志，失败保留记录，禁止用改名重跑来筛选成绩。默认每次写请求后等待 2.1 秒，遇错误不自动重发。运行 `python -B competition/daily-ai/holdout/test_service_client.py` 可离线核查标注替换前后的逐字节请求、索引漂移、并发占用和回执脱敏。

## 已发布题目的纠偏复测

这次运行是对[已公开 40 题](../archive/natural-v1/questions40.json)的回归测试。六份文档、题面、事实组与[原始冻结清单](../archive/natural-v1/freeze.json)共用一份副本。旧实验 40 对输入完全相同，开始和结束时间一致，20 个异常只留下空答案和哈希。无法判断其中多少由格式引起。[原回执](../archive/natural-v1/receipt.json)继续保留，不能追认旧增益。

## 复核

在仓库根目录运行以下命令，无需模型凭证。

```sh
python -B competition/daily-ai/holdout/test_holdout.py
python -B competition/daily-ai/holdout/verify_holdout.py
```

复算器从 20 条抽取原始输出重建 119 条边，按原题顺序重算 80 个检索结果、完整请求字节的 SHA-256、引用和词面命中。交错顺序为奇数题普通臂先，偶数题图谱臂先。计时从第一次关系抽取前到最后一次问答校验后，2026-12-28 01:44:59.641080 至 01:46:02.430533 UTC。

|指标|普通 RAG|GraphRAG|
|---|---:|---:|
|单文档词面命中|12/15|15/15|
|多跳词面命中|5/15|8/15|
|可答题合计|17/30|23/30|
|越界题严格零引文拒答|10/10|10/10|
|引用校验拦截|0/40|1/40|

两臂复用 20 个块的字词重叠与特征哈希相似度，按字符串块 ID 融合。普通臂不运行图排序，图固定为空。图谱臂把关系排名作为第三路，生成时仅使用六个入选块中的边。40/40 对候选顺序和请求哈希均不同。没有把题号、臂名、时间或金标塞进请求制造差异。

使用 DeepSeek 官方接口的 deepseek-flash，关闭思考，温度零，每个请求只执行一次。相对旧实验增加了统一的 JSON 包装与逐字引用要求。解包只接受单一 answer 字段、完整代码围栏或纯文本，兼容末尾多余逗号。重复字段、越界引文、未引用尾句和带引文的拒答均无效。生产函数 knowledge.verify_answer 的阈值未变。nh-029 图谱臂先引文作答再表示依据不足，拒绝整条并计错。每次原始响应与先前存储的摘要均可复核，不能据此声称第三方签章。

80 次回答请求的合并 P95 为 940 ms。含 20 次抽取共输入 242,297 tokens，缓存命中 0，输出 5,385 tokens，按[官方价格表](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)高峰每百万 0.04/2/8 元估算 ¥0.527674。词面命中用于发现回归，不能证明语义质量、因果增益或生产服务表现。未经过 HTTP 入库、Neo4j、向量数据库和重排服务。

## 生产路径复现

```powershell
python -B -m unittest discover -s ai-service -p test_pipeline.py
python -B ai-service/test_policy_production.py --neo4j-lib "<Neo4j 安装目录>/lib"
python -B competition/daily-ai/holdout/probe_service.py --neo4j-lib "<Neo4j 安装目录>/lib"
```

若本机已准备离线 BGE 模型和 Qdrant 可执行文件，可再运行向量链路探针。它只使用临时回环端口、临时存储和合成资料，结束时关闭自己启动的 Qdrant。

```powershell
$env:EMBED_MODEL = "<BGE-small-zh-v1.5 目录>"
$env:RERANK_MODEL = "<BGE-reranker-base 目录>"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:GRAPH_DENSE_ENCODER = "1"
python -B competition/daily-ai/holdout/probe_vectors.py `
  --neo4j-lib "<Neo4j 安装目录>/lib" `
  --qdrant "<Qdrant 可执行文件>"
```

本机回执记录了 Qdrant 1.21.0、512 维编码、真实重排分数和 8 次请求。探针注入 `backends.put` 与 `graph_rag.index` 各一次异常，确认重试后 Qdrant、Neo4j、SQLite 均为 12 条，并在退出后重新绑定 HTTP 与 gRPC 端口。身份、配额、审计、问答生成和图谱抽取仍是替身，云模型未测，`accuracy` 保持为空，也不作为 holdout 对照。

第一条使用临时 SQLite，在 FastAPI 测试客户端中并发检查两位合成用户的最终模型输入。第二条需要 Neo4j 运行库和兼容 JDK。在临时数据库中先执行 4 项图检索探针，再写入 321 条异常关系和 129 条异常摘要，验证限额截取前的过滤、备用查询与跨文档证据链。两项数据库测试均已在本机 Neo4j 5.26.5 和 2026.08.1 上运行。

第三条还需要 `ai-service/requirements.txt` 中的 Uvicorn。它仅在本机回环地址监听随机端口，两个合成账号用相同编号各上传 6 份文档，直接执行索引作业，验证 `graph_rag.index`、`graph_rag.search` 和 `knowledge.retrieve`。服务模式为 `rag` 和 `hybrid`。归档标签 `graphrag` 或夹带 `sourceIds` 的请求应返回 422，越权访问应返回 403，旧版本写入应返回 409。测试同时检查重复上传、并发问答、跨文档引用和禁止缓存响应头。

身份网关、Redis 配额、审计、生成、向量检索与重排使用测试替身，未测外部队列调度、云模型效果或生产容量。CI 的 `checks` 执行离线审计、模拟传输和 FastAPI 测试。`integration` 从本次部署的图数据库容器复制运行库，分别启动临时库执行后两条命令，不读取业务数据库。
