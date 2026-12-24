# 评委与开发者文档索引

先读下面六份文档，可以判断项目定位、核心实现、实测证据、部署边界和下一阶段路线。

| 顺序 | 文档 | 解决的问题 |
| ---: | --- | --- |
| 1 | [README.md](../README.md) | 项目定位、Windows 一键启动、架构、功能主线和当前验证边界 |
| 2 | [竞赛证据评分卡](../competition/SCORECARD.md) | 真实服务配对、评分器局限、交互成本和匿名素材复核 |
| 3 | [单校成本与推广](../competition/BUSINESS_VALUE.md) | 试点与校园级成本估算、成本回收公式和推广路径 |
| 4 | [交接手册](HANDOVER.md) | 运行环境、模块边界、恢复方式与人工门禁 |
| 5 | [竞赛升级路线](COMPETITION-NEXT-PLAN.md) | “AI融入日常”赛题主线、评分对应和后续开发顺序 |
| 6 | [纠错与复测索引](FIXES.md) | 每项重要修复的问题、实现、测试和 CI 入口 |

## 技术专题

| 主题 | 入口 |
| --- | --- |
| Java 与 Vue 职责分层、命名和结构门禁 | [STRUCTURE.md](STRUCTURE.md) |
| 严格 Agent 契约与越权负例 | [FIX318-agent-contract.md](FIX318-agent-contract.md)、[AGENT288.md](AGENT288.md) |
| 独立 AI 对照协议 | [AI287.md](AI287.md) |
| RAG / GraphRAG 题集与评分 | [daily-ai/README.md](../competition/daily-ai/README.md)、[SCORECARD.md](../competition/SCORECARD.md) |
| 匿名扫描与全量媒体复核 | [blind-review/README.md](../competition/blind-review/README.md) |
| 匿名源码候选、真实构建与人工阻断 | [ANON206.md](ANON206.md)、[FIX335-candidate-build.md](FIX335-candidate-build.md)、[audit/README.md](../competition/audit/README.md) |
| 盲审展示资产与推理徽标边界 | [FIX321-blind-export.md](FIX321-blind-export.md)、[FIX322-inference-header.md](FIX322-inference-header.md) |
| 3D 场景、GLB 资产、POI 入口、实时统计与停帧恢复 | [3d-engine.md](3d-engine.md)、[FIX327-map-runtime.md](FIX327-map-runtime.md)、[FIX336-3d-entry-stats.md](FIX336-3d-entry-stats.md) |
| 离线笔记账号绑定、草稿保留、夜景重建与迟到 GLB 释放 | [FIX333-state-restore.md](FIX333-state-restore.md)、[FIX334-merge-boundaries.md](FIX334-merge-boundaries.md) |
| 源码审计硬伤收口与验证边界 | [FIX337-audit-hardening.md](FIX337-audit-hardening.md) |
| Windows 本地演示与全新 checkout 验收 | [LOCAL-WEB-WINDOWS.md](LOCAL-WEB-WINDOWS.md) |
| 配置与部署 | [CONFIGURATION.md](CONFIGURATION.md)、[ENVIRONMENT.md](ENVIRONMENT.md) |
| AI 服务与模型路径 | [LLMOps.md](../ops/LLMOps.md) |
| Android 构建与设备边界 | [android/README.md](../android/README.md) |
| 版权与第三方素材 | [credits.md](credits.md) |

## 证据分级

- **已实测**：原始 JSON、测试或浏览器运行能直接复现，例如真实服务配对、Action Card 受控交互和 Maven 回归。
- **合成证据**：输入为合成题、合成活动或受控夹具，例如 30 题评分器自检。它不能写成真实模型或真人成绩。
- **代码门禁**：静态检查证明接口和边界仍在，例如匿名扫描覆盖、动作白名单和配置检查。
- **估算**：单校成本区间与推广收益假设，需学校报价和试点数据替换。
- **待验证**：独立语义裁判与独立题集、真人试点、Android 真机、生产 SLA 和官方匿名放行。

## 历史批次与排障

- 历次修复的问题、实现和测试统一从 [FIXES.md](FIXES.md) 检索。
- 版本级历史从 [CHANGELOG.md](../CHANGELOG.md) 查看。
- `docs/FIX*.md`、`docs/CHANGE*.md` 和 `lab/` 下脚本保留批次证据，不要求评委先读。
- 旧的哈希、临时压测、实验脚本和已撤回比较只作为历史证据；是否仍有效以当前 [README.md](../README.md)、[SCORECARD.md](../competition/SCORECARD.md) 和最新 CI 为准。
