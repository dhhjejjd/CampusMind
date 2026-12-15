# 知行校园 AI 服务与部署

## 服务边界

校园业务继续使用原 Java Servlet/WAR。两个 Tomcat 在 Compose 网络中具有 spring-app 别名。浏览器从 gateway 进入，HTML、JS、图片和 CSS 由 frontend 提供，原业务请求和 WebSocket 仍进入 Tomcat。新接口统一位于 /ai/users/ 下。Qdrant、Redis、RabbitMQ 和 Neo4j 不向宿主发布端口。监控和网关的宿主端口绑定在回环地址。对外提供服务时，在受控入口终止 HTTPS。

AI 身份依赖使用已有的校园 Bearer 会话，请求中的 uid 必须匹配 /api/auth/me 返回的原始账号。scope 是该账号内的资料分区。登录、报名、领票和签到继续由现有 Java 服务负责。AI 人脸模块采用本人注册后的 1:1 核验，返回 matched；业务方决定是否采纳该结果。

## 启动和权重

在工程根目录执行下列命令。已有部署继续使用原密码及数据卷。新增 ai 和 ops 两个 Compose profile 可以独立启用。RabbitMQ 新配置使用固定 hostname 和命名卷；已有持久化队列的环境需先备份，并核对旧节点名、卷及恢复方案再升级。

```sh
# 新建环境
mkdir -p .private/models
umask 077
python3 lab/create_env.py .private/compose.env
docker compose --env-file .private/compose.env --profile ai --profile ops config --quiet
COMPOSE_PROFILES=ai,ops sh lab/deploy.sh up
```

旧 env 缺少 AI 密钥时，用 `python3 ops/ai-secrets.py .private/ai.env` 生成独立补充文件。直接使用 Compose 时同时指定两个 --env-file；沿用 deploy.sh 时可在子 shell 中用 `set -a; . .private/ai.env; set +a` 提供补充值。AES 密钥需与 facevault 备份独立保管。生成新密钥会改变解密能力。

将下列模型放到 CAMPUS_AI_MODELS 指定的只读宿主目录，默认使用 .private/models。生产验收应登记具体提交、文件哈希、采集设备、阈值与适用人群。

| 路径 | 用途 |
| --- | --- |
| insightface/models/buffalo_l/det_10g.onnx、w600k_r50.onnx | 人脸定位、512 维归一化特征 |
| anti-spoof-mn3.onnx | 原始 RGB ONNX 静默活体模型，128×128，类别 0 表示真人 |
| bge-small-zh-v1.5/ | BAAI 中文稠密编码模型的本地快照 |
| bge-reranker-base/ | BAAI 交叉编码器的本地快照 |

`python3 ops/fetch-pad.py .private/models` 按 Open Model Zoo 发布的 SHA-384 校验 ONNX，并输出部署所需的 PAD_SHA256。识别和活体阈值可通过 FACE_THRESHOLD 和 PAD_THRESHOLD 配置。单张图像的活体信号不能证明现场采集；部署前需以现场相机和独立样本测量真人拒绝率及翻拍接受率，录入必须取得本人同意。[模型输入输出说明](https://docs.openvino.ai/2023.3/omz_models_model_anti_spoof_mn3.html) · [InsightFace 预训练权重许可](https://pypi.org/project/insightface/0.7.3/)

AI_LLM_PROVIDER 默认 ollama，AI_LLM_URL 默认 http://host.docker.internal:11434，AI_LLM_MODEL 默认 qwen2.5:7b。OpenAI 兼容端点使用 openai 和带 /v1 的基础 URL，可配置 AI_LLM_KEY。文档抽取与回答均使用选定端点，配置外部模型意味着相应文档片段会发送给该供应方。DIFY_URL 填部署的 /v1 基础 URL，DIFY_KEY 填该 Workflow 的服务端 API key。Workflow 声明 question、context 两个文本输入，输出 answer 字符串并保留 [1] 等来源编号。[Dify API](https://docs.dify.ai/en/api-reference/guides/get-started)

```sh
docker compose --env-file .private/compose.env --profile ai exec ai-service python preflight.py all
```

## 接口和一致性

| 方法 | 路径（网关前缀 /ai） | 行为 |
| --- | --- | --- |
| PUT | /users/{uid}/scopes/{scope}/documents/{uuid}?format=md | 原始文件作为请求体，提交后返回版本、任务 ID 和 202 |
| GET、DELETE | /users/{uid}/scopes/{scope}/documents/{uuid} | 查询索引状态或异步删除 |
| POST | /users/{uid}/scopes/{scope}/ask | JSON 含 question、mode 和可选 workflow，返回回答和引用文本 |
| GET | /users/{uid}/scopes/{scope}/graph?q=关键词&mode=hybrid | 返回可绘制的 nodes、links，以及关系、社区摘要和来源 |
| GET、DELETE | /users/{uid}/face | 查询本人是否注册、删除本人登记 |
| POST | /users/{uid}/face/enroll、/users/{uid}/face/verify | JPEG/PNG 原始请求体；登记另需 X-Consent: face-enrollment-v1 |

文档格式为 pdf、doc、docx、xls、xlsx、txt、md。纯扫描 PDF 需要先做 OCR。DOCX 和 Markdown 保留标题层级，滑窗跨相邻短段落，落到结果中的页码、段落号、表格或工作表行号来自解析时的位置。Office 版式重排后的页码与段落定位属于不同口径。

文件和 outbox 任务在同一 SQLite 事务提交。RabbitMQ 消息仅携带任务 ID，采用持久化队列、发布确认和手动 ACK。worker 可重投，按生成版本写确定性点 ID，全部索引成功后才发布。提交替换或删除即隐藏旧版本。失败最多尝试四次，退避重试后标记 failed，可重新提交文件。相同内容的普通重复提交复用版本。manifest 与 worker 共用支持 SQLite WAL 的本地卷，此配置面向单机 Compose；跨宿主扩展须改造 manifest 与 outbox 存储。

检索在 Qdrant 强制 owner_uid、scope 和可见版本过滤，同时查询每个 owner/scope 独立的 FTS5 BM25 索引。RRF 合并候选后使用 BGE 精排。local 获取命中实体的关系，global 读取文档内图社区的摘要，hybrid 联合两种图检索与文本召回。生成后再次校验文档版本与引用编号。自动检查覆盖引用编号合法性，语义忠实度仍需评测。Qdrant 使用余弦距离、HNSW，m=16、ef_construct=128。[Qdrant 过滤条件](https://qdrant.tech/documentation/search/filtering/)

原始人脸图通过随机 nonce、AES-256-GCM 和含账号与登记版本的 AAD 写入单独 vault。核验只查询本人的有效登记版本。API 及 worker 审计记录区分操作、处理结果、时间与关联 ID，HTTP 审计使用账号摘要。没有向聊天、Dify 或检索接口开放人脸图和特征。

## 观测、测试与发布

Grafana 默认 http://127.0.0.1:13000，Prometheus 默认 http://127.0.0.1:19090。Grafana 自动加载 campus-prom 数据源与校园面板。观察 AI 请求率、分位延迟、5xx、网关吞吐及采集状态。/health 仅表示 API 进程及 manifest 可读；模型就绪通过 preflight 和端到端测试另行验收。

- 单元与管道测试：Python 3.11，安装 ai-service/test-requirements.txt，执行 `python -m unittest discover -s ai-service -v`。管道测试使用实际 manifest 和 FTS5，数值模型及外部数据库适配器使用确定性替身。
- 真实容器验收：在已初始化的隔离 Compose 项目设置 CAMPUS_TEST_CREDENTIALS、CAMPUS_DB_PASSWORD、CAMPUS_URL 和 CAMPUS_TEST_NETWORK，执行 `mvn -B -Pstack-it verify`。JUnit 通过用户 API 竞争名额，再由独立 Testcontainers MySQL 客户端核对主从实例与数据库行。
- 真实模型验收：设置专用测试账号的 CAMPUS_TEST_PASSWORD，运行 `python lab/ai_acceptance.py --base http://127.0.0.1:18880 --user 测试用户名`。可加 --dify 和 --face-fixtures 指定已获同意的登记、真人复拍和翻拍样本。工具在结束时删除本次创建的文档及人脸登记。
- 策略比较：在独立压测项目设 CAMPUS_ENV、COMPOSE_PROJECT_NAME，运行 `sh ops/bench.sh`。仅重新创建该项目网关，退出时恢复原配置。k6 请求同一 /api/board，分别记录成功 QPS、请求 QPS、P99、失败率与运行参数。单一客户端 IP 的 ip_hash 会集中到一个节点。
- CI 工作流分构建、容器集成和发布三步。版本标签推送且集成任务通过时才向 GHCR 发布按提交 SHA 标识的三个镜像。集成任务只上传摘要与性能数据，私有环境文件及原始样本留在执行环境。当前目录的实际验收记录见 [本机结果](evidence/local-results.json)。

真实模型 CI 使用受保护的 campus-ai-lab 环境。在默认分支手动触发 workflow_dispatch 并勾选 model_acceptance，运行器需要 linux 和 campus-ai 标签、当前版本的隔离服务、已发布的 Dify 工作流与经同意的现场样本。
