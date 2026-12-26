# CampusMind 阅读导航

本页是评委、试用方和接手开发者的首选入口。先按角色读少量材料，再沿证据链接复现。批次记录用于追溯，不替代当前版本的实测。

## 评委先看

|顺序|材料|回答的问题|
|---|---|---|
|1|[项目计划书](PROJECT-PROPOSAL.md)|初赛必交方案：背景痛点、核心创新、系统架构、可行性与里程碑排期|
|2|[设计及创新性分析报告](DESIGN-INNOVATION-REPORT.md)|复决赛四大报告之一：题材/方案/体验三维创新、竞品对比与人本可控设计|
|3|[技术研究报告](TECHNICAL-RESEARCH-REPORT.md)|复决赛四大报告之二：A* 时空求解器、分句增量接地流式 RAG、令牌桶限流与 Draco 3D|
|4|[开发文档](DEVELOPMENT-DOCUMENTATION.md)|复决赛四大报告之三：应用结构、构建环境、界面图谱、共享数据契约与数据流转|
|5|[测试与数据流量性能分析报告](TESTING-PERFORMANCE-REPORT.md)|复决赛四大报告之四：跨栈测试矩阵、Gzip 与 2.29 MB Draco 流量优化、时延分位与边界|
|6|[评委一页成绩单](../competition/SCORECARD.md)|核心技术壁垒、可复现验证状态与诚实边界总览|
|7|[竞赛要求与证据矩阵](../competition/rules.md)|赛题、评分项、交付关卡与证据缺口|
|8|[商业价值证据包](../competition/BUSINESS_VALUE.md)|哪些价值已经验证，哪些仍待真人、真机和真实机构数据|
|9|[全国赛升级路线](COMPETITION-NEXT-PLAN.md)|作品主线、技术边界和下一阶段验收|
|10|[首选分流与移动核对](ACCEPT282.md)|合成评测结果、失败项及尚未达到严格放行线的依据|
|11|[团队交接手册](HANDOVER.md)|已有交付、复现入口与不能外推的范围|

## 部署与运行

|用途|首选材料|继续查阅|
|---|---|---|
|干净 Windows 本机启动|[本地启动手册](LOCAL-WEB-WINDOWS.md)|[环境准备](ENVIRONMENT.md)|
|配置、端口与数据目录|[配置说明](CONFIGURATION.md)|[团队交接手册](HANDOVER.md)|
|故障定位与回退|[团队交接手册](HANDOVER.md)|[纠错索引](FIXES.md)|

## 端云协同、安全与工程

- [可控 Agent 闭环](AGENT288.md)说明模型建议、业务事实和确认执行的边界。
- [Agent 工具契约严格复验](fixes/FIX318-agent-contract.md)记录额外字段、重复任务和越权动作的拒绝规则。
- [AI 服务运行时加固](fixes/FIX323-ai-runtime.md)记录连接复用、建表职责与不泄露内容的失败日志。
- [跨栈架构与安全审计硬化](fixes/FIX344-audit-hardening.md)记录事务外资格校验、单次 Lua 限流、右起可信代理链、默认认证边界、AI 缓冲接地校验与移动端读写锁修复。
- [便携单机实测基准](BENCH343-portable.md)记录本机回环并发压测、2.29 MB Draco 3D 资产传输与认证态浏览器交互成本实测。
- [3D 场景边界与地图资产](3d-engine.md)说明线上入口、停帧与恢复、拥挤度口径、内部主键和精模边界。
- [盲审展示资产导出](fixes/FIX321-blind-export.md)与[盲审扫描加固](fixes/FIX324-blind-scan.md)记录匿名构建、源码扫描和人工复核边界。

## 评测与证据

- [评委一页成绩单](../competition/SCORECARD.md)与[客观交互成本脚本](../competition/daily-ai/path_cost_eval.cjs)提供自动化复核与诚实分级入口。
- [反问能否减少误分](EVAL201.md)给出真人留出数据的采集、冻结、盲评和放行规则，当前为 `NO_DATA`。
- [独立合成评测](TRIAL270.md)保留规则与模型对照、输例和费用估算，不能替代真人效果。
- [AI 优越性门禁](AI-SUPERIORITY263.md)说明为什么平均准确率不能单独证明 AI 更好。
- [预试与正式对照](PILOT204.md)说明学习效果实验当前为 `NO_DATA`，并给出样本量与停止规则。
- [学院试用与成本复核](ECONOMICS205.md)说明商业成本当前为 `NO_DATA`，未获许可不得形成真实成本或 ROI 结论。

## 竞赛交付

- [商业价值证据包](../competition/BUSINESS_VALUE.md)汇总价值假设、现有证据、阻断项和试点路径。
- [市场化验收](MARKET294.md)列出私有化部署与平台集成方向，当前没有采购承诺或收入证据。
- [竞赛要求与证据矩阵](../competition/rules.md)列出区域赛、复赛和决赛的材料要求。
- [交付关卡](../competition/HANDOFF.md)保留匿名包与人工审阅的交接边界。

## 历史批次

[纠错索引](FIXES.md)按现象、根因、实现和回归入口查找历史改动。[团队交接手册](HANDOVER.md)按批次解释当时能证明什么、不能证明什么。旧批次通过只适用于记录中的版本与范围。
