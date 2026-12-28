# 公开规章问答 · 历史回执审计

**对照无效，不能据此判定生产 GraphRAG 的优劣。** 本目录保留 6 份脱敏规章、30 道可答题、10 道拒答题及替换版的 80 行回执。两次采集使用了同一题集。该题集已公开且已用过，新盲测须另行冻结未见材料。

## 为什么撤回

| 版本 | 实际检索路径 | 可核对的范围 |
| --- | --- | --- |
| [首版 ad406fa](https://github.com/dhhjejjd/CampusMind/blob/ad406fa118b850703c45d7033cdbca73e371736d/competition/daily-ai/holdout368/run_deepseek_zero_tuning.py) | 用题单中的 `sourceIds` 限制可答题的候选文档，用相邻行扩展模拟图检索，分词表达式还会丢失数字。 | 结果受答案来源泄漏影响，旧回执仅留在 Git 历史。 |
| [替换版 adb525a](https://github.com/dhhjejjd/CampusMind/blob/adb525a4f5426297331ece700eb543902a8f795d/competition/daily-ai/holdout368/run_deepseek_zero_tuning.py) | 移除了来源过滤，按词面遍历六份文档。交给 `rank_edges` 的关系和目标是行号，未走生产入库、关系抽取和图查询。先跑完普通组再跑图组。 | [现有回执](receipt.json) 的 40 对前六条证据全部相同，图组每题额外两条。差异混有证据预算和请求顺序影响。 |

`sources.json` 记录原文出处及脱敏文件哈希。`freeze.json` 绑定六份文本、出处和题集。归档回执的 LF 规范化 SHA-256 固定在 [verify_holdout.py](verify_holdout.py) 中。哈希可以识别内容变化，无法证明远程模型身份或实际计费。

## 离线复核

在仓库根目录执行以下命令，不访问云模型。

```powershell
python -B competition/daily-ai/holdout368/freeze.py --verify
python -B competition/daily-ai/holdout368/verify_holdout.py
python -B -m unittest discover -s competition/daily-ai/holdout368
```

校验器检查每题每组恰好一行、证据属于冻结语料、行内引用与编号一致且未越界、响应摘要及拒答标记。它重新统计输入 41,056 tokens、输出 3,708 tokens、全部请求 P95 961.81 ms。按旧脚本的单价假设估算 ¥0.111776。

历史词面筛查命中 36/40 与 34/40，均含 10 道零引文拒答。此处只为复核历史记录。报告固定标明 `ARCHIVED_INVALID_CONTROL`，语义准确率与多跳净差均为空。加 `--require-valid` 时必须以非零状态退出，CI 另有负例验证这一点。

## 生产路径复现

[服务客户端](run_holdout.py) 仅向问答端点发送题面与模式。显式选择 `--modes rag,hybrid` 时，每题两次请求相邻，首发模式随题号交替。答案依据仅用于响应返回后的筛查。客户端在上传前独占创建运行记录，保留失败，不覆盖已有结果。归档题不再用于刷新成绩。[另一套自然语言制度实验](../archive/natural-v1/README.md) 的失败原因独立记录。

```powershell
python -B -m unittest discover -s ai-service -p test_pipeline.py
python -B ai-service/test_policy_production.py --neo4j-lib "<Neo4j 安装目录>/lib"
python -B competition/daily-ai/holdout368/probe_service.py --neo4j-lib "<Neo4j 安装目录>/lib"
```

若本机已准备离线 BGE 模型和 Qdrant 可执行文件，可再运行向量链路探针。它只使用临时回环端口、临时存储和合成资料，结束时关闭自己启动的 Qdrant。

```powershell
$env:EMBED_MODEL = "<BGE-small-zh-v1.5 目录>"
$env:RERANK_MODEL = "<BGE-reranker-base 目录>"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:GRAPH_DENSE_ENCODER = "1"
python -B competition/daily-ai/holdout368/probe_vectors.py `
  --neo4j-lib "<Neo4j 安装目录>/lib" `
  --qdrant "<Qdrant 可执行文件>"
```

本机回执记录了 Qdrant 1.21.0、512 维编码、真实重排分数和 8 次请求。探针注入 `backends.put` 与 `graph_rag.index` 各一次异常，确认重试后 Qdrant、Neo4j、SQLite 均为 12 条，并在退出后重新绑定 HTTP 与 gRPC 端口。身份、配额、审计、问答生成和图谱抽取仍是替身，云模型未测，`accuracy` 保持为空，也不作为 holdout 对照。

第一条使用临时 SQLite，在 FastAPI 测试客户端中并发检查两位合成用户的最终模型输入。第二条需要 Neo4j 运行库和兼容 JDK。在临时数据库中先执行 4 项图检索探针，再写入 321 条异常关系和 129 条异常摘要，验证限额截取前的过滤、备用查询与跨文档证据链。两项数据库测试均已在本机 Neo4j 5.26.5 和 2026.08.1 上运行。

第三条还需要 `ai-service/requirements.txt` 中的 Uvicorn。它仅在本机回环地址监听随机端口，两个合成账号用相同编号各上传 6 份文档，直接执行索引作业，验证 `graph_rag.index`、`graph_rag.search` 和 `knowledge.retrieve`。服务模式为 `rag` 和 `hybrid`。归档标签 `graphrag` 或夹带 `sourceIds` 的请求应返回 422，越权访问应返回 403，旧版本写入应返回 409。测试同时检查重复上传、并发问答、跨文档引用和禁止缓存响应头。

身份网关、Redis 配额、审计、生成、向量检索与重排使用测试替身，未测外部队列调度、云模型效果或生产容量。CI 的 `checks` 执行离线审计、模拟传输和 FastAPI 测试。`integration` 从本次部署的图数据库容器复制运行库，分别启动临时库执行后两条命令，不读取业务数据库。
