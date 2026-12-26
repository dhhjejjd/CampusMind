# CampusMind

> 面向校园日常的端云协同可信 AI 副驾驶：让活动、学习、空间导航与现场协作在少输入、可核对、可撤销的前提下连成一个安全工作流。

**赛题映射**：第二十届全国大学生软件创新大赛「AI 融入日常」。项目以“今日副驾驶”为主线，将活动推荐、冲突检查、复习续读、隐私知识库、3D 空间导览、安全核验和跨端接续组合成可演示的日常场景。

**评委快速入口**：[项目计划书](docs/PROJECT-PROPOSAL.md) · [设计及创新报告](docs/DESIGN-INNOVATION-REPORT.md) · [技术研究报告](docs/TECHNICAL-RESEARCH-REPORT.md) · [开发文档](docs/DEVELOPMENT-DOCUMENTATION.md) · [测试与流量性能报告](docs/TESTING-PERFORMANCE-REPORT.md) · [评委一页成绩单](competition/SCORECARD.md) · [阅读导航](docs/INDEX.md)

## 端云协同架构

```mermaid
flowchart LR
  W[Web 今日副驾驶 & Three.js 3D] --> API[Spring Boot 3.3 统一 API / 分布式限流与锁]
  A[Android 端 / 离线兜底] --> API
  S[现场大屏] --> API
  API --> DB[(MySQL 主从 / H2)]
  API --> MQ[RabbitMQ / WebSocket / Memcached]
  API --> AI[FastAPI AI 服务: RAG / 原子 GraphRAG / 活体人脸]
  API --> SEC[ECDSA 设备绑定 / 6 类动作白名单 / 审计与加密库]
```

## Windows 一键启动

Windows 用户双击 `CampusMind-一键启动.cmd`。停止服务双击 `CampusMind-一键停止.cmd`。启动入口会根据当前环境选择已配置的本地运行方式，可选 AI 准备不阻塞 Web 启动，启动完成后打开终端提示的地址。（`start-campus.ps1`、`start-demo.ps1`、`local_run.py` 作为底层 PowerShell / Python 进阶入口保留。）

匿名评审或竞赛演示可在地址后追加 `?profile=blind-review`，切换为“示范校区”文案。该开关只改变展示层，不修改数据库、账号、权限和 AI 服务。

可复核的中性展示资产包由 `python -B competition/blind-review/export.py` 生成到 `outputs/blind-review/`，用同命令加 `--verify` 逐字节核对，并可通过 `python -B competition/blind-review/check.py` 执行全代码后缀 fail-closed 匿名与凭据扫描。资产包不替代人工视觉、元数据、授权与公开代码关联复核。

源码开发环境可使用：

```powershell
npm ci
npm run typecheck
npm run build
.runtime/apache-maven-3.10.3/bin/mvn.cmd -o test
```

## 核心体验与技术壁垒

- **今日副驾驶与少输入交互**：根据已同步的活动、票夹、通知和复习状态生成时间窗推荐、冲突预警、待确认事项与复习入口，支持隐私优先端云路由与离线兜底。
- **受控 Action Card（严格契约）**：服务端 6 类动作白名单生成结构化卡片并按动作动态推导 `requiresConfirmation`，拒绝采信模型文本中的 URL 或工具名，继续沿用权限、幂等、版本和审计链路。
- **隐私知识库与原子 GraphRAG**：按账号与范围隔离多格式文档；Neo4j 单事务增量更新图谱并基于 `greedy_modularity_communities` 生成社区摘要，支持关键词+IDF 加权排序、原文引用溯源与拒答边界。
- **交互式 3D 校园数字孪生**：基于 Three.js + GSAP 与生成的 `.glb` 场馆模型，支持真 A* 路网步行导航、昼夜光影切换、按实效活动与预留口径统计的场馆状态展示，以及 WebGL 上下文丢失与后台停帧保护。
- **零裸照凭据安全核验**：`FaceDevice` 采用 ECDSA 设备绑定挑战签名（改密自动失效），结合 `anti-spoof-mn3` 活体检测、AES-256-GCM 加密保险库与 `fail-closed` 闭锁机制。
- **高并发分布式底座**：Spring Boot 3.3.13 + Redisson 分布式锁与跨实例共享限流 + MySQL 主从读写分离 + Memcached + RabbitMQ + Prometheus 指标暴露。

## 验证状态

| 项目 | 当前证据 |
| --- | --- |
| 前端类型检查、构建与 `.glb` 几何一致回归 | 已在本地及远端 CI（`campus-delivery`）通过 |
| Action Card 动态确认、契约与 8 类越权负例 | 已有 Java/Python/UI 回归测试（见 `competition/daily-ai/overreach-report.md`） |
| 盲审全后缀 fail-closed 扫描与中性资产导出 | 已有 8 项单测与 CI 回归；不替代人工匿名与许可审查 |
| GraphRAG 实体边与社区 IDF 排序 | 已有纯 Python 单元测试通过（`ai-service/test_graph_rag_ranking.py`） |
| 30 题 RAG/GraphRAG 评分器与交互成本脚本 | 合成数据自检通过，不能替代真实云模型或真实浏览器实测成绩 |
| Android APK 构建与签名 | 已通过本地构建校验，真机仍需单独验证 |
| 真实摄像头人脸登记、双节点压测与真实学生效果 | 当前按待验证/阻断处理，仅以实际运行证据为准（见 `competition/SCORECARD.md` 与 `competition/BUSINESS_VALUE.md`） |

## 目录

- `ui/` Web 前端、今日副驾驶与 Three.js 3D 场景
- `android/` Android 端与可配置展示配置
- `src/main/java/campus/` Spring Boot 3.3 业务服务、分布式安全限流与 Agent 严格契约
- `ai-service/` FastAPI RAG、GraphRAG 与活体加密人脸服务
- `competition/` 评委成绩单（`SCORECARD.md`）、商业价值证据包（`BUSINESS_VALUE.md`）、盲审工具与 `daily-ai/` 评测套件
- `lab/regressions/` 一次性诊断与历史回归脚本
- `docs/` 阅读导航（`docs/INDEX.md`）、架构、交接、排障和验证记录

详细部署、故障排查和未验证范围见 [docs/INDEX.md](docs/INDEX.md)。所有性能、模型效果和用户效果必须引用对应脚本的实际输出，禁止把合成自检写成真实成绩。
