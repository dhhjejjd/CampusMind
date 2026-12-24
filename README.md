# 知行校园 · CampusMind

面向第二十届全国大学生软件创新大赛 **“AI融入日常”** 赛题的校园情境 Agent。系统把学生每天会遇到的活动发现、时间冲突、确认报名、学习复习和跨端接续放进同一条证据可追溯的任务链，让 AI 参与理解与解释，让规则和用户确认掌握权限与写入边界。

匿名评审或竞赛演示可使用[匿名评审展示版](README.blind-review.md)，在页面地址追加 `?profile=blind-review`。该模式只替换展示名称，不修改数据库、账号、权限或 AI 服务。

> 想先运行项目：看[30 秒本地启动](#30-秒本地启动windows)。
>
> 想了解实现与验证：看[系统架构](#系统架构)和[验证边界](#验证与边界)。
>
> 想了解历史批次与排障：进入[docs/HANDOVER.md](docs/HANDOVER.md)和[docs/FIXES.md](docs/FIXES.md)。

## 一条日常任务闭环

1. 学生用自然语言描述目标，例如“明天下午找一个不影响课程的讲座”。
2. Agent 选择受控只读工具，查询活动、场馆、个人行程与候补事实。
3. 系统解释时间冲突、已有报名、名额与推荐依据，不把模型生成内容当成校园事实。
4. 涉及报名、取消或候补时，服务端生成绑定本人、场次版本和有效期的预览，用户确认后才执行业务写入。
5. 网页、Android、票夹、提醒与学习复习共享同一条业务状态，过期或换账号后重新读取服务端事实。

这条主线覆盖活动、学习、空间和现场服务。社团筹备、换场治理、大屏与运维模块作为真实业务支撑，不再扩建成互不相关的功能集合。

## 核心体验

- **今日副驾驶**：根据已同步的活动、票夹、通知和复习状态生成时间窗推荐、冲突预警、待确认事项与复习入口。
- **少输入交互**：情境快捷气泡和对话式检索，建议阶段只读，执行前展示依据并要求确认。
- **受控 Action Card**：服务端白名单生成结构化卡片，前端校验字段、来源和目标，继续沿用权限、幂等、版本和审计链路。
- **隐私知识库**：按账号和范围隔离资料，支持引用溯源、知识图谱和拒答边界。
- **端云协同与弱网接续**：网页根据在线状态、设备能力和内容敏感度选择本机助手、在线检索、云端 GraphRAG 或离线只读，待同步笔记保存在本机队列。
- **3D 场馆入口**：六类场馆使用生成式 GLB 建筑与可回退的平面导览，展示日夜窗灯、实时活动负荷、路线比较和点击进入活动，不再只是装饰性体块。
- **现场可信核验**：票据、签到窗口、入口授权和重复提交均由服务端判断。
- **盲审模式**：学校、校区、场馆和来源域名以中性示范名称呈现，真实版权与来源见[版权与素材来源](docs/credits.md)。

## 系统架构

```mermaid
flowchart LR
    U[Web / Android / Desktop] --> G[同源 API 与身份会话]
    G --> R[权限、时间、场次、票据与确认规则]
    G --> A[学生 Agent 与受控工具]
    A --> Q[活动、行程、候补与推荐事实]
    A --> M[本地模型 / AI 服务 / 检索增强]
    R --> D[(主业务数据)]
    Q --> D
    R --> E[审计、接续与学习证据]
    A --> E
```

- **交互端**：Vue 3 / TypeScript 网页与工作台，Android 原生端，JavaFX 桌面端。
- **服务端**：Java 17、Spring Boot、Servlet 与事务规则层；模型输出在服务端重新校验。
- **智能层**：可替换的本地或服务端模型、RAG / GraphRAG、学习求助与学习卡。
- **部署形态**：Windows 便携模式使用内嵌 H2 与本地 Tomcat；完整栈支持 MySQL、缓存、消息队列、图数据库与多实例配置。具体拓扑以[交接手册](docs/HANDOVER.md)和[LLMOps 说明](ops/LLMOps.md)为准。
- **统一网关与身份**：学生、社团、校方、签到与大屏共用一个网关，系统管理员 operations 与审计员 reviewer 从账户工作台进入，教学账号独立于学校统一认证。浏览器摄像头需要 localhost 或受信 HTTPS 与用户许可。

## 本地启动（Windows）

双击根目录的 **`CampusMind-一键启动.cmd`**。脚本会复用健康服务，在 WAR 缺失或源码更新时构建前端与 WAR，校验并准备便携 Tomcat/H2，然后打开 `http://127.0.0.1:18088/#/login`。

也可以在 PowerShell 中运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start-campus.ps1
```

- 基础要求：Python 3、JDK 17 或兼容运行环境。
- 首次从源码构建还需要 Node.js 22、npm 与依赖下载；已有最新 `target/ROOT.war` 时可加 `-SkipBuild`。
- 停止服务：`powershell -ExecutionPolicy Bypass -File .\stop-campus.ps1`。
- 演示账号保存在本机 `local-data/private-accounts.json`，不要提交或打包。
- 详细启动、端口、日志和恢复步骤见[Windows 本地演示](docs/LOCAL-WEB-WINDOWS.md)与[环境配置](docs/ENVIRONMENT.md)。

## 开发与回归

使用 JDK 17、Maven 3.9、Node.js 22 与 npm：

```powershell
npm ci
npm run build
mvnw.cmd -B test
mvnw.cmd -B package
python -B lab/check_fixes.py
python -B lab/preflight206.py
```

输出 WAR 位于 `target/ROOT.war`。GitHub Actions 还会运行隔离浏览器、临时 Tomcat、Android 构建检查、Docker 服务栈、MySQL 集成与网关策略对比。实际运行状态以最新 [GitHub Actions](https://github.com/dhhjejjd/CampusMind/actions) 为准。

## 可信 Agent 边界

- `StudentIntent` 与 `StudentChat` 不信任模型的结构化输出。服务端拒绝额外字段、缺失字段、未知工具、越界序号、重复任务和不在原文中的关键词；失败时降级为快捷查询、澄清或只读查询。
- 报名、撤销和候补确认使用一次性服务端意图，绑定学生、场次版本与短时有效期。模型和自动推荐不能直接写业务表。
- 每轮推荐保留事实、规则判断和模型名称。学习求助继续使用本地规则兜底，云端失败不会把未知内容写成已确认事实。
- 详细契约与负例见[Agent 契约严格复验](docs/FIX318-agent-contract.md)、[可控 Agent 闭环](docs/AGENT288.md)和[独立 AI 对照协议](docs/AI287.md)。

## 验证与边界

| 能力 | 已有可复核证据 | 不应据此声称 |
| --- | --- | --- |
| 日常任务 Agent | 只读工具契约、预览确认、跨端任务与状态回归 | 真实云模型在所有输入上都不会输出异常 |
| 今日副驾驶与 Action Card | Java/Python 契约回归、前端构建与越权负例 | 合成数据自检不能替代真实云模型成绩或现场真人验证 |
| 学习融合 | 108 道独立合成学习问题的冻结配对评测 | 真人学习收益或所有场景均优于规则 |
| 隐私知识库 | 30 道合成题在完整 Qdrant/Neo4j 服务上的 RAG / GraphRAG 真实配对 | 真人效果、独立语义准确率或 GraphRAG 普遍更优 |
| 端云协同 | 端侧路由、离线队列、推理徽标 320–1440px 可访问性及 Android 路由回归 | 所有网络和模型组合均已生产验证 |
| 3D 场馆 | GLB 资产映射、昼夜光照、上下文恢复、路线增量更新与拥挤度统计回归 | 所有显卡和移动设备均保持相同帧率 |
| 本地启动与人脸链路 | 全新 Windows checkout 的构建、启动、复用、停止与重启验收；便携依赖校验、本地人脸加密库与回归脚本 | 真机摄像头、真实用户或生产部署已经完成验收 |
| 分布式服务 | 隔离 Docker/MySQL 集成、双节点业务与恢复测试 | 真实双主机长期稳定性或生产吞吐 |
| 竞赛交付 | 推进路线、匿名导出与人工阻断清单 | 尚未完成的人工合规、授权和真机项已经通过 |

学习评测的准确率、误派、P95 与限制见[TRIAL270](docs/TRIAL270.md)。生产同构指标仍按 `measured / pending / skipped` 标记，拒绝把模拟结果写成实测，见[生产同构证据清单](docs/FIX266-runtime.md)。市场化与私有化部署边界见[市场化验收](docs/MARKET294.md)。完整问题索引与持续集成入口见[FIXES](docs/FIXES.md)。

## 盲审与匿名导出

默认仓库用于公开开发和真实校园演示，仍包含校区名称、地图和来源说明，不能直接作为匿名提交包。现有匿名流程位于 `competition/`：

```powershell
python -B -m unittest competition.test_candidate206
python -B competition/candidate206.py
python -B competition/candidate206.py --verify
```

脚本按逐文件白名单生成中性源码审阅候选，替换校名、校区、来源链接和场地资源，并把报告保留为内部 `BLOCKED` 状态。第三方许可、团队授权、间接身份线索、构建产物、录屏、元数据与官方匿名范围仍须人工核对。详见[匿名源码候选](docs/ANON206.md)和[审计规则](competition/audit/README.md)。该导出候选完成人工放行前不能直接提交或对外发布。

只包含展示配置与合成场馆目录的资产包可用以下命令生成和逐字节复核：

```powershell
python -B competition/blind-review/export.py
python -B competition/blind-review/export.py --verify
```

资产包默认选择盲审 profile，并拒绝学校线索、真实场馆前缀、凭据和隐藏控制符。它不包含完整应用、真实地图、摄影素材、模型、账号或用户记录，也不构成匿名、许可或原创资格的最终放行。

## 文档入口

| 目的 | 入口 |
| --- | --- |
| 评委必读与证据分级导航 | [docs/INDEX.md](docs/INDEX.md) |
| 已运行证据、失败案例与交互成本 | [competition/SCORECARD.md](competition/SCORECARD.md) |
| 单校部署成本估算与推广路径 | [competition/BUSINESS_VALUE.md](competition/BUSINESS_VALUE.md) |
| 团队交接、启动、恢复与新增功能边界 | [docs/HANDOVER.md](docs/HANDOVER.md) |
| 竞赛升级路线与 AI融入日常 主线 | [docs/COMPETITION-NEXT-PLAN.md](docs/COMPETITION-NEXT-PLAN.md) |
| 纠错、复测与仍待验证范围 | [docs/FIXES.md](docs/FIXES.md) |
| 历史阶段与批次记录 | [CHANGELOG.md](CHANGELOG.md) |
| Android 构建、签名与设备边界 | [android/README.md](android/README.md) |
| AI 服务、模型路径和接口 | [ops/LLMOps.md](ops/LLMOps.md) |
| 匿名规则与导出审计 | [competition/audit/README.md](competition/audit/README.md) |
| 竞赛评测题集、评分脚本与 2 分钟演示 | [competition/daily-ai/README.md](competition/daily-ai/README.md) |
| 版权、第三方依赖与素材来源 | [docs/credits.md](docs/credits.md) |

开源许可见 [LICENSE](LICENSE)。所有性能、模型效果和用户效果必须引用对应脚本的实际输出，禁止把合成自检写成真实成绩。
