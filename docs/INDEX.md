# CampusMind 阅读导航

本页是评委、试用方和接手开发者的首选入口。先按角色读少量材料，再沿证据链接复现。批次记录用于追溯，不替代当前版本的实测。

## 评委先看

|顺序|材料|回答的问题|
|---|---|---|
|1|[项目计划书](PROJECT-PROPOSAL.md)|初赛必交方案：背景痛点、多工具事务闭环、Policy Guard、系统架构、可行性与里程碑|
|2|[设计及创新性分析报告](DESIGN-INNOVATION-REPORT.md)|复决赛四大报告之一：从纯问答到一句话/截图受控代办闭环、负向消融诚实保留与人本设计|
|3|[技术研究报告](TECHNICAL-RESEARCH-REPORT.md)|复决赛四大报告之二：A* 求解、分句接地 RAG、V1/V2 非挤出检索消融、Policy Guard 与有界离线 OCR|
|4|[开发文档](DEVELOPMENT-DOCUMENTATION.md)|复决赛四大报告之三：12 包 `jdeps` 零环架构、`/api/agent-workflows/*` 契约、中性源码导出与 Android 评审包|
|5|[测试与数据流量性能分析报告](TESTING-PERFORMANCE-REPORT.md)|复决赛四大报告之四：50 角色 600-HTTP 仿真、`benchmark-v2/v3`、双节点 `577.98 RPS`、故障回执与边界|
|6|[评委一页成绩单](../competition/SCORECARD.md)|核心技术壁垒、可复现验证状态与诚实分级总览|
|7|[全国赛答辩防翻车手册](../competition/DEFENSE_QA.md)|20 个高频质询的结论先行应答、回执定位与严禁夸大的证据红线|
|8|[竞赛要求与证据矩阵](../competition/rules.md)|赛题、评分项、交付关卡与证据缺口|
|9|[商业价值证据包](../competition/BUSINESS_VALUE.md)|哪些价值已经验证，哪些仍待真人、真机和真实机构数据|
|10|[全国赛升级路线](COMPETITION-NEXT-PLAN.md)|作品主线、技术边界和下一阶段验收|
|11|[首选分流与移动核对](ACCEPT282.md)|早期合成评测结果、失败项及后续转派契约升级背景|
|12|[团队交接手册](HANDOVER.md)|已有交付、复现入口与不能外推的范围|

## 部署与运行

|用途|首选材料|继续查阅|
|---|---|---|
|干净 Windows 本机启动|[本地启动手册](LOCAL-WEB-WINDOWS.md)|[环境准备](ENVIRONMENT.md)|
|配置、端口与数据目录|[配置说明](CONFIGURATION.md)|[团队交接手册](HANDOVER.md)|
|故障定位与回退|[团队交接手册](HANDOVER.md)|[纠错索引](FIXES.md)|

## 端云协同、安全与工程

- [Java 12 包架构边界与 jdeps 零环校验](architecture-boundaries-346.md)说明 `campus`、`campus.agent`、`campus.infra`、`campus.web` 等职责包的依赖约束。当前文件数、依赖边和循环分量以本次源码和编译产物的校验输出为准。
- [OpenAPI 3.1 契约](openapi/agent-workflows.yaml)机器可读描述 `/api/agent-workflows/*` 的本人学生鉴权、请求边界、两阶段确认、并发冲突和错误模型；`lab/test_openapi_contract.py` 将路径、约束与控制器源码绑定校验。
- [可控 Agent 闭环](AGENT288.md)与[Agent 工具契约严格复验](fixes/FIX318-agent-contract.md)说明模型建议、业务事实、确认执行以及额外字段/越权动作拒绝规则。
- [AI 服务运行时加固](fixes/FIX323-ai-runtime.md)记录连接复用、建表职责与不泄露内容的失败日志。
- [跨栈架构与安全审计硬化](fixes/FIX344-audit-hardening.md)记录事务外资格校验、单次 Lua 限流、右起可信代理链、默认认证边界、AI 分句接地校验与移动端读写锁修复。
- [便携单机实测基准](BENCH343-portable.md)记录本机回环并发压测、2.29 MB Draco 3D 资产传输与认证态浏览器交互成本实测。
- [3D 场景边界与地图资产](3d-engine.md)说明线上入口、停帧与恢复、拥挤度口径、6 个稳定 `VenuePick_*` 拾取根节点与精模边界。
- [盲审展示资产导出](fixes/FIX321-blind-export.md)、[盲审扫描加固](fixes/FIX324-blind-scan.md)与[无历史中性源码导出器](../competition/export_submission.py)记录匿名构建、源码脱敏快照（含 `833 KB` 中性 GLB）和人工复核边界。

## 评测与证据

- [评委一页成绩单](../competition/SCORECARD.md)、[答辩防翻车手册](../competition/DEFENSE_QA.md)与[客观交互成本脚本](../competition/daily-ai/path_cost_eval.cjs)提供自动化复核与诚实分级入口。
- [50 角色多轮工具闭环回执](../competition/daily-ai/persona_sim/receipt.json)与[12 例自然语言工作流解析回执](../competition/daily-ai/persona_sim/workflow_parse12_receipt.json)记录隔离 Tomcat + H2 下 600 次真实 HTTP 请求（100% TCR、P95 `10 ms`）与 live-LLM 槽位接地回归（`humanParticipants=0`）。
- [benchmark-v2 真实 240 次双臂回执](../competition/daily-ai/benchmark_v2/runs/deepseek-benchmark-v2.json)与[benchmark-v3 真实 180 次三臂消融回执](../competition/daily-ai/benchmark_v3/runs/deepseek-benchmark-v3.json)基于 50 份真实编号规章与官方 DeepSeek 接口实测并完整保留负向统计结果（精确 McNemar `p=0.179565` / `p=1.0`）。
- [120 题求助转派脱敏回执](../competition/daily-ai/routing_development.json)（融合 `79/0/41` 零误派、P95 `958.36 ms`）与[30 题多跳关系链回执](../competition/daily-ai/multihop/run.jsonl)（`30/30` vs `12/30`）提供合成语料下的受控云模型复算基线。
- [双 Tomcat 10 账号均衡混合读回执](../competition/dualnode/balanced.json)（`577.98 RPS`、P95 `53.90 ms`、`1,200/1,200` 响应内容校验有效）、[离线故障注入回执](../competition/resilience/resilience-receipt.json)（OCR 并发 `[200,200,503]`、批次并发确认 `200/409` 零重复写）与[六场景浏览器自动演示回执](../competition/resilience/demo-autoplay-receipt.json)记录本地回环稳定性与降级行为。
- [反问能否减少误分](EVAL201.md)、[预试与正式对照](PILOT204.md)、[真实师生 4 任务 + SUS 匿名评估协议](../competition/human_trial/TRIAL_PROTOCOL.md)（当前回执 [trial-summary-receipt.json](../competition/human_trial/trial-summary-receipt.json) 为 `pending_external`、`humanParticipants=0`）与[学院试用与成本复核](ECONOMICS205.md)给出真人留出、可用性量表、学习效果和商业成本的采集与停止规则，当前均为 `NO_DATA` / `pending_external`。
- [独立合成评测](TRIAL270.md)与[AI 优越性门禁](AI-SUPERIORITY263.md)保留早期规则与模型对照及放行准则说明。

## 竞赛交付

- [商业价值证据包](../competition/BUSINESS_VALUE.md)汇总价值假设、现有证据、阻断项和试点路径。
- [市场化验收](MARKET294.md)列出私有化部署与平台集成方向，当前没有采购承诺或收入证据。
- [竞赛要求与证据矩阵](../competition/rules.md)列出区域赛、复赛和决赛的材料要求。
- [交付关卡](../competition/HANDOFF.md)保留匿名包与人工审阅的交接边界。

## 当前验证入口

从仓库根目录按需运行。完整步骤和环境依赖见 [CI 工作流](../.github/workflows/ci.yml) 与[测试报告](TESTING-PERFORMANCE-REPORT.md)。

|核查内容|命令与前置条件|
|---|---|
|Java 依赖边界|先清理并编译当前版本，再运行 `python -B lab/architecture_check.py --classes target/classes --report`，同时检查源码和字节码|
|跨栈安全与移动端配置|分别运行 `python -B lab/audit344.py` 和 `python -B lab/mobile_gate292.py`|
|证据分级与回执一致性|分别运行 `python -B lab/docs326.py` 和 `python -B competition/test_scorecard390.py`|
|盲审源码复验|运行 `python -B competition/export_submission.py --out outputs/blind-check-final --verify`，再运行 `python -B competition/blind-review/check.py outputs/blind-check-final`|

旧版 JSP 探针与一次性界面诊断移到 [lab 历史归档](../lab/archive/README.md)。持续集成、复现命令和脚本间接调用的入口保留原路径。

## 历史批次

[纠错索引](FIXES.md)按现象、根因、实现和回归入口查找历史改动。[团队交接手册](HANDOVER.md)按批次解释当时能证明什么、不能证明什么。旧批次通过只适用于记录中的版本与范围。
