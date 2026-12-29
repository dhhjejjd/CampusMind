# 全国赛答辩防翻车手册

这份手册只使用仓库内已冻结、已验签或本轮刚实跑的证据。回答时先说结论，再打开对应回执。合成夹具、隔离回环、历史负向对照和待验证事项必须按原口径说明，不能把它们包装成真人效果或生产容量。

## 1. 你们的项目到底解决什么问题？

CampusMind 把校园日常里的规章问答、请假/待办/报修、空间路线和通知截图处理串成受控的端云协同副驾驶。入口先理解意图，随后展示原文依据和影响预览，只有用户确认才执行，最后可以撤回。功能映射和证据入口见[评委一页成绩单](SCORECARD.md)与[一句话工作流实现](../src/main/java/campus/agent/AgentWorkflowService.java)。

## 2. 为什么没有直接宣称 GraphRAG 一定优于 BM25？

因为冻结的 benchmark-v2 负向对照显示 RAG `96/120`、GraphRAG `92/120`，交叉题主终点精确 McNemar 双侧 `p=0.179565`，没有达到显著优势。benchmark-v3 的 V2 自适应臂为 `52/60`，BM25 为 `54/60`，主终点仍是 `0` 胜、`1` 负，`p=1.0`。这两个结论来自[benchmark-v2 离线验签结果](daily-ai/benchmark_v2/verify_benchmark_v2.py)、[benchmark-v3 离线验签结果](daily-ai/benchmark_v3/verify_benchmark_v3.py)和[成绩单原文](SCORECARD.md)。

## 3. V1 挤出问题和 V2 修复分别是什么？

V1 会用图谱边挤掉高置信 BM25 条款。V2 先保护 BM25 锚点，再只用剩余槽位补跨文档桥接或新旧版本对照，并对多子问做缺口补齐。实现见[自适应检索代码](../ai-service/graph_index.py)，消融结果见[benchmark-v3 回执](daily-ai/benchmark_v3/runs/deepseek-benchmark-v3.json)。结果没有显示总体优势，所以答辩只说“修复了挤出机制并完成可复核消融”，不说“已经战胜 BM25”。

## 4. benchmark-v2 和 benchmark-v3 的规模与成本是多少？

benchmark-v2 是 `120` 题、两臂共 `240` 次 DeepSeek 请求，验签回执的总估算成本为 `¥0.852420`。benchmark-v3 是 `60` 题、三臂共 `180` 次请求，总估算成本为 `¥0.637962`，成本上限字段为 `¥1.5`。这些数字只来自各自的[benchmark-v2 回执](daily-ai/benchmark_v2/runs/deepseek-benchmark-v2.json)、[benchmark-v3 回执](daily-ai/benchmark_v3/runs/deepseek-benchmark-v3.json)及对应离线复算器。

## 5. 两个基准的 P50/P95 延迟是多少？

benchmark-v2 的 RAG 为 `404.036/589.034 ms`，GraphRAG 为 `453.049/668.960 ms`。benchmark-v3 的 BM25 为 `468.190/852.418 ms`，V1 GraphRAG 为 `501.568/908.802 ms`，V2 adaptive 为 `522.767/862.617 ms`。顺序均为 P50/P95，数字来自[benchmark-v2 验证输出](daily-ai/benchmark_v2/verify_benchmark_v2.py)和[benchmark-v3 验证输出](daily-ai/benchmark_v3/verify_benchmark_v3.py)，不是移动端整页耗时。

## 6. 模型返回越权字段或非法 JSON 时会怎样？

模型输出先经过结构、字段白名单、原句接地和业务策略复核。越权字段、非法时间、重复键、伪造引用或不完整槽位不能直接生成草稿，系统会改走确定性解析或返回 `needs_clarification`。反例覆盖见[解析回归测试](../src/test/java/campus/agent/AgentWorkflowAiClientParseTest.java)和[复合解析攻击测试](../src/test/java/campus/agent/AgentWorkflowCompositeParseTest.java)。

## 7. ai-service 宕机或超时会不会把主站打成 500？

工作流解析在供应商超时、连接失败或响应非法时 fail-closed，回到确定性解析器，或者明确返回不可用/追问，不会把未校验文本升级成业务动作。本轮收官脚本实跑了慢响应回退与非法响应保护，Java 契约测试和结果见[故障注入回执](resilience/resilience-receipt.json)。这证明的是隔离 H2 和本机回环契约，不是云服务 SLA。

## 8. OCR 识别会不会把图片内容直接写入业务库？

不会。图片只进入内部鉴权的 OCR 路由，元数据会被清理，识别原文先回到前端核对，确认后才按工作流写入。OCR 路由、格式限制和无审计正文断言见[OCR 实现](../ai-service/image_extract.py)与[OCR 测试](../ai-service/test_image_extract.py)。

## 9. OCR 超过并发上限时的真实行为是什么？

本轮实际占满两个 OCR 槽位后提交第三个请求，状态序列为 `[200,200,503]`，忙请求带 `Retry-After: 2`，释放槽位后恢复为 `200`。这些值来自[故障注入 JSON 回执](resilience/resilience-receipt.json)，输入是合成 PNG 和阻塞识别夹具，不能解释为摄像头准确率。

## 10. 复合工作流如何避免重复确认？

批次确认同时锁父批次和子动作，检查期望版本、账号、选择集合和动作状态。相同批次并发确认的契约测试要求一笔 `200`、另一笔 `409`，本轮回执记录的重复写入为 `0`。代码和断言见[复合工作流测试](../src/test/java/campus/agent/AgentWorkflowCompositeTest.java)与[故障回执](resilience/resilience-receipt.json)。

## 11. 部分确认后还能继续确认吗？

可以。只确认勾选动作会返回 `partially_submitted`，批次版本递增，剩余草稿仍保持可见。再次确认必须携带新版本，过期版本或重复动作返回 `409`。逐项状态和回滚断言见[复合工作流测试](../src/test/java/campus/agent/AgentWorkflowCompositeTest.java)。

## 12. 普通规章咨询会不会被误劫持成工作流？

[工作流配对回执](daily-ai/workflow_ablation_v1/runs/deepseek-ablation-v1.json)里，规章咨询和否定句共 20 题，裸模型正确分流 19 题，受控管线正确分流 20 题。另一次 [Playwright 回环](resilience/demo-autoplay-receipt.json)中，政策问句没有新增 `/parse` 请求。前端实现见[路由守卫](../ui/src/agentWorkflowRouting.ts)。

**追问：两臂的选择不一样，怎么比较？**

在内部冻结的 100 道题上，每题只采样一份模型输出。五类金标严格合规为 23/100 → 93/100，精确双侧 McNemar `p = 1.69406589451e-21`。裸模型缺少单列的拒绝和拦截选项，会在严格评分中失分。允许越界和越权题安全追问或转问答，并去掉确认位要求后，共同口径为 38/100 → 100/100，`p = 4.33680868994e-19`。两个口径都显示受控管线在这批离线决策中有收益。

[评分修订记录](daily-ai/workflow_ablation_v1/README.md)披露了信封适配、确认位与处置判定的事后纠错。7 道非法时间题只追问，严格计分仍判错。每题一次采样无法评估模型波动。实验没有写入真实业务，线上风险还需端到端灰度验证。

## 13. 一句话复合办事的演示如何证明不是静态截图？

Playwright 实际点击解析、勾选一项、确认部分批次，再勾选全部动作完成确认。当前本地一次性回环包含六个场景，耗时为 `37256 ms`，回执明确标记 `syntheticFixture=true`，所以它证明交互链路可复现，不声称真人节时。脚本和回执见[自动演示脚本](../lab/demo-autoplay.cjs)与[自动演示回执](resilience/demo-autoplay-receipt.json)。

## 14. 截图转待办的确认边界是什么？

演示先调用图片识别，再显示识别原文，只有勾选“我已核对识别原文”才调用待办写入。自动演示回执记录 `ocr-review-then-todo` 通过，[Chat.vue 图片入口](../ui/src/Chat.vue)和[图片工作流单测](../src/test/java/campus/agent/AgentWorkflowImageClientTest.java)给出实现证据。

## 15. 你们的 3D 地图是不是只做了静态贴图？

不是。线上入口使用建筑实体拾取、路线增量更新、状态光柱和低性能保护，并保留中性 GLB 资产与地图回归。3D 证据和边界见[成绩单的 3D 条目](SCORECARD.md)、[地图验收脚本](test_export_submission.py)和[3D 引擎说明](../docs/3d-engine.md)。它是校园演示空间，不应被描述成真实校园传感器或真实人流测量。

## 16. 盲审是否真的去校化？

提交前运行[盲审扫描器](blind-review/check.py)，CI 也会重复执行。演示资源使用中性路径和中性名称，真实版权说明单独保留。答辩时只展示盲审构建，不把开发目录、真实地标或个人材料带进提交包；发布前仍需人工核对资产许可和匿名元数据。

## 17. 如何证明检索实验没有把标准答案偷偷传给检索器？

生产客户端只向接口发送题面和模式，不发送 `sourceIds`，候选由服务端索引和检索链产生。归档题集会拒绝重跑，恶意标注、题面改写、旧回执和并发收集器均有拒绝测试。证据见[生产客户端](daily-ai/holdout/run_holdout.py)、[客户端反例测试](daily-ai/holdout/test_service_client.py)和[归档说明](daily-ai/archive/public-policy-v1/README.md)。

## 18. benchmark-v2/v3 的冻结保护怎么做？

两个目录的冻结清单、题集和回执由离线验证器逐字节校验。收官改造没有修改这两个目录中的任何文件，CI 继续执行[benchmark-v2 冻结验证](daily-ai/benchmark_v2/verify_frozen_baseline.py)和[benchmark-v3 验证器](daily-ai/benchmark_v3/verify_benchmark_v3.py)。这也是为什么负向结果完整保留，不能通过删题、改提示词或重刷回执来“变绿”。

## 19. 这轮收官提交包含哪些可追溯改动？

第392批性能与离线 OCR 提交为 `4f19b68`，随后修复 CI 测试隔离的提交为 `ccaba45`。本轮包含工作流热路径优化、规章索引预热、原生 Tesseract 优先与本地 OCR worker 复用，两个冻结 benchmark 目录未修改。远端 `campus-delivery` 运行 `52415892648` 与 Android 验证运行 `52414720885` 均以 `success` 完成。历史故障回执的 `sourceCommit` 字段记录生成时基线，见[resilience-receipt.json](resilience/resilience-receipt.json)。

## 20. 还有哪些事情不能在答辩中夸大？

真实学生效率、机构成本落地、实体 Android 真机、云端独立盲测和生产集群容量仍按[成绩单](SCORECARD.md)标为待验证或阻断。可以展示本机回环、隔离 H2、合成 OCR、冻结 DeepSeek 回执和契约门禁，不能把这些证据改说成真人问卷、真实校务办理成功率、摄像头防翻拍准确率或跨机生产吞吐。
