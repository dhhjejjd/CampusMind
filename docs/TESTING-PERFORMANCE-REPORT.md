# CampusMind 测试与数据流量性能分析报告

> **对应竞赛材料要求**：软件工程质量 · 测试文档与数据流量及性能分析（参照大赛通知关于运行环境、流量记录、时延分位、多节点与模型基准、故障注入、失败统计与复现命令的规范）。
> **数据诚实边界**：本报告严格区分**官方云接口/本地实测（Measured）**、**自动化合成仿真（Automated Synthetic Simulation）**与**待外部/真机验证项（Pending External / Real-World）**；完整保留负向消融回执，单机回环或共享 H2 测试数据绝不外推为跨机生产集群容量或真人用户效果。

---

## 1. 测试体系与自动化门禁矩阵

CampusMind 建立了跨 Java 12 包架构、Python AI 服务、Web 前端与 Playwright 端到端链路、Android API 34 模拟器以及匿名盲审导出的六层自动化回归体系：

| 测试层级 | 覆盖范围与核心验证点 | 复现命令 | 当前状态 |
| :--- | :--- | :--- | :---: |
| **Java 12 包架构与后端单测** | `122` 文件 / `12` 包 / `0` 通配符 / `0` `infra` 反向引用 / `0` 循环 SCC 字节码校验；一句话/截图工作流、复合批次并发乐观锁、Policy Guard 降级、Daily Briefing 隔离、事务外资格校验、毫秒令牌桶 Lua、右起 CIDR 与 8 类越权拦截。 | `python -B lab/architecture_check.py --classes target/classes --report` / `mvnw.cmd -B test` | **通过** |
| **AI 服务、规章与离线 OCR 单测** | 22 个测试模块覆盖 `PolicyGraphIndex` V1/V2 检索、SHA-256 规章快照验签与启动预热、2 槽有界去 EXIF 离线 OCR 与 Worker 超时重建、分句增量流式接地、诚实拒答、SQLite WAL 微批审计与 Redis 连接池复用。 | `python -B -m unittest discover -s ai-service -p "test_*.py"` | **150 项全通过，0 跳过** |
| **前端契约与六场景浏览器回环** | TypeScript 类型检查、`WeakMap` 同尺寸文件并发防误杀、工作流面板与防劫持路由守卫、3D `VenuePick_*` 射线拾取、以及 Playwright 六场景端到端自动演示（复合批次部分/全量确认、防劫持、OCR 核对转待办）。 | `npm run build` / `node ui/tests/agentWorkflowPanel.cjs` / `node ui/tests/agentWorkflowRouting.cjs` / `node lab/map-glb327.mjs` / `node lab/demo-autoplay.cjs` | **通过** |
| **50 角色仿真与冻结基准离线验签** | 50 角色 600 次真实 HTTP 工具闭环回执复算、12 例 live-LLM 解析回执复算、`workflow-ablation-v1`（每题两臂共享一份模型输出，共 100 次调用）安全对抗消融验签、`benchmark-v2`（240 次请求）与 `benchmark-v3`（180 次请求）逐行哈希重建与精确 McNemar 复算、120 题转派与 30 题多跳复算。 | `python -B competition/daily-ai/workflow_ablation_v1/verify_ablation_v1.py --replay-java` / `python -B competition/daily-ai/persona_sim/verify_receipt.py` / `python -B competition/daily-ai/benchmark_v2/verify_benchmark_v2.py` / `python -B competition/daily-ai/benchmark_v3/verify_benchmark_v3.py` | **通过** |
| **真实 Docker 多节点压测工具链** | 只读 `/api/board`、`/api/state`、`/api/agent-workflows/daily-briefing`，以及受控工作流预览/确认/撤回；验签真实 MySQL 主从、容器拓扑和 `docker stats` 峰值。缺少 Docker、主从或运行时账号时只生成 `pending_external`，不填入性能数字。 | `python -B competition/dualnode/run_docker_cluster_bench.py --env-file .private/compose.env --accounts-file .private/accounts.json`（需先 `docker compose --profile ai up -d`）；离线验签：`python -B competition/dualnode/verify_docker_cluster_bench.py` | **待实跑** |
| **Android v0.13 与 API 34 模拟器门禁** | Manifest v0.13、`ReentrantReadWriteLock` 并发网络层、HTTPS 评审包 `cleartextTrafficPermitted="false"` 签名配对，以及 CI Android API 34 AVD 冷启动、飞行模式离线登录与大字号软键盘插桩巡检。 | `python -B lab/mobile_gate292.py`（远端工作流：`android-verification`） | **通过** |
| **交付前总检、文档边界与盲审导出** | 阅读导航死链与禁用夸大词校验、无历史中性源码快照与 `833 KB` 中性 GLB 逐块校验、全 Git 跟踪树校名/凭据/私有路径扫描。 | `python -B lab/docs326.py` / `python -B lab/competition_gate.py` / `python -B competition/test_export_submission.py` / `python -B competition/blind-review/check.py --repo` | **通过** |

### 1.1 覆盖率实测摘要

本机使用 JDK 21 和提交 `c281be1` 的业务源码。将 `CM_NEO_LIB` 指向 Neo4j 5.26.5 的 `lib` 目录，`CM_MVN` 指向 Maven 包装器，执行 `python -B lab/graph198.py package`。脚本启动独立空图库，`VenueGraphTest` 实际连接该图库。隔离旧构建产物后首次打包和再次打包均通过 372 项 Java 测试，零失败、零错误、零跳过。下表取最后一次打包的 `target/site/jacoco/jacoco.xml`。Python 3.13.10 以隔离模式运行 AI 服务 150 项测试，全部通过且零跳过，结果见 `target/site/ai-coverage.json`。

| 运行范围 | 行或语句覆盖 | 分支覆盖 | 复算入口 |
| :--- | ---: | ---: | :--- |
| Java 全部生产类 | `6007/8807 (68.21%)` | `5554/9987 (55.61%)` | `python -B lab/coverage_report.py java` |
| Java `campus.agent` | `1396/1515 (92.15%)` | `990/1372 (72.16%)` | 同上，JaCoCo package |
| Java `campus.access` | `92/97 (94.85%)` | `88/136 (64.71%)` | 同上，JaCoCo package |
| Java `campus.web` | `313/500 (62.60%)` | `243/403 (60.30%)` | 同上，JaCoCo package |
| Java `campus.infra` | `209/402 (51.99%)` | `152/337 (45.10%)` | 同上，JaCoCo package |
| Java `CampusSecurity.java` | `143/147 (97.28%)` | `176/182 (96.70%)` | 同上，JaCoCo sourcefile |
| AI 服务（排除测试文件） | `2681/3296 (81.34%)` | `889/1212 (73.35%)` | `python -I -B lab/coverage_report.py ai` |

首次打包的后端行覆盖与表中一致，分支为 5553/9987，两份报告在 `StudyLab.java` 第 219 行的覆盖分支数分别为 3 和 4。该差异与移除残留字节码引起的分母变化分开记录。复核旧构建时发现，临时测试类曾给统计多带入 29 行和 18 个分支，旧 WAR 还包含三个已从编译目录消失的内部类。表中数字来自重新构建后的完整报告，没有剔除未覆盖记录。

`python -B lab/architecture_check.py --classes target/classes --report` 通过 JDK 的 `javap` 核对编译类的包和 `SourceFile` 属性。打包时，`lab/graph198.py` 在空目录用项目的编译目标和依赖重新编译生产源码，对照类名和字节码，检查已删除的内部类及同名旧实现。脚本再逐个比对 WAR 中 `WEB-INF/classes/` 与 Maven 编译输出的类名和内容。本次独立编译、Maven 输出和 WAR 中的 235 个类逐一一致。复现时 Maven 和独立编译应使用同一 JDK 与编译参数。

`python -B lab/coverage_report.py java` 将报告中的类和源文件与生产源码清单核对，再由逐行记录复算文件、包和整体的指令、行与分支计数，并对照类级指令数和分支数。发现来源异常、重复或不一致时停止输出。报告自洽不能证明它来自本次运行，复测时须重新执行打包。

早期记录的后端行覆盖率为 42.12%。在 `eee3cab` 重新测得 3713/8819（42.10%），当次未提供临时图库，291 项中 1 项跳过。安全文件基线为 60/139 行（43.17%）、62/162 分支（38.27%）。提交 `d80d7de` 新增 78 项测试，覆盖真实 Spring 安全过滤链、H2 事务、报名和考勤、社区隐私及控制器边界。Redis 断连和恢复使用可控客户端替身。安全文件尚未执行的 4 行负责初始化真实 Redisson 客户端。

修改前，多行转发头会误取首行，IPv4 与其映射地址会使用不同的限流键。现在按完整代理链从右向左验证并规范化地址，重复和逗号合并的凭据均在访问数据库前拒绝。匿名导出副本曾漏掉注释后的 `assistant_preference` 建表语句，现已逐表比对。当时的导出副本在独立目录配合临时 Neo4j 执行了包内全部 303 项 Java 测试，零失败、零错误、零跳过。

### 1.2 外置 Tomcat 请求线程

`checks` 和 `integration` 使用 JDK 21，编译目标保留 Java 17。Spring Boot 线程配置不能替外置容器设置 HTTP 连接器。Docker 构建调用 `ops/ConfigureTomcat.java`，在唯一的 8080 连接器上启用 `useVirtualThreads`。CI 在打包后设置 `CM_TOMCAT` 并执行 `python -B lab/virtual_threads.py`。脚本给临时 WAR 安装测试过滤器，读取实际收到 `/actuator/health` 的线程类型，生产包不包含该探针。

本机和 Linux CI（提交 `d80d7de`，运行 `52630505239`）在外置 Tomcat 10.1.34 上分别验证了两种配置。两次请求均返回 HTTP 200，`Thread.currentThread().isVirtual()` 在关闭时为 `false`，启用时为 `true`。该观察限于独立临时容器进程，未测 Docker 镜像、便携启动器或吞吐增益。

该次 CI 中，两个 Maven 作业各有 369 项单元测试，其中 1 项因缺少临时图库跳过。为防止漏测，`checks` 与 `integration` 现在通过 `lab/graph198.py` 为每次 Maven 尝试启动独立的回环空图库，只复用 Neo4j 运行库。脚本按本次运行标识校验 Surefire 报告，集成作业另验 Failsafe 报告。测试进程未使用 JDK 21、缺少对应测试类报告、关键方法未执行或出现跳过、失败、错误时，CI 都会失败。用 `python -B -m unittest lab.test_graph198` 可独立检查这些失败条件和重试规则。

在提交 `c281be1` 的 Linux CI 运行 `52683807456` 中，`checks` 和 `integration` 各通过同一套 372 项 Java 单元测试，后者另通过 3 项 `CampusStackIT`，均为零跳过。两次外置 Tomcat 请求都返回 HTTP 200，实测线程类型随开关切换。该运行的后端和安全文件覆盖率与上表相同。

---

## 2. 测试硬件与运行环境说明

本报告中的本机回环、隔离仿真与双 Tomcat 压测均在以下固定环境中采集（原始记录见 [BENCH343-portable.md](BENCH343-portable.md)、[dualnode/balanced.json](../competition/dualnode/balanced.json) 与 [SCORECARD.md](../competition/SCORECARD.md)）：

- **操作系统与硬件**：Windows 11 专业版 64-bit（`10.0.26200`），8 核 16 线程 x86_64 处理器（Ryzen 7 7840HS），物理内存约 `27.82 GiB`
- **运行时版本**：JDK `21.0.12`（编译目标 Java 17）、Python `3.13.10`、Node.js `v24.18.0`、Chrome Headless（`playwright-core 1.56.1`）
- **服务拓扑**：单节点或双实例 Apache Tomcat `10.1.34`（开启 HTTP Connector Gzip 压缩，`compressionMinSize="256"`）+ 本地 H2 `2.3.232` TCP 实例（`127.0.0.1`）+ 本地便携 FastAPI 服务；云端基准通过官方 DeepSeek 接口采集并保存 SHA-256 冻结回执。

---

## 3. 数据流量与 3D 传输载荷优化分析

### 3.1 Web 核心资源与 API 载荷（Gzip 压缩前后对比）

| 资源路径 | 资源类型 | 原始字节数（Raw） | Gzip 传输字节数 | 流量缩减率 | 缓存与安全策略 |
| :--- | :--- | ---: | ---: | ---: | :--- |
| `/`（应用入口 HTML） | `text/html` | `2,436 B` | `1,166 B` | **`52.1%`** | `no-cache, must-revalidate` |
| `/api/state`（全局状态快照） | `application/json` | `1,445 B` | `597 B` | **`58.7%`** | `no-store`（防敏感残留） |
| `/api/board`（公开看板投影） | `application/json` | `1,445 B` | `596 B` | **`58.8%`** | `no-store` |
| `/vue.js`（前端运行时） | `application/javascript` | `157,924 B` | `57,695 B` | **`63.5%`** | 协商校验 |
| `/echarts.js`（可视化库） | `application/javascript` | `1,030,855 B` | `334,457 B` | **`67.6%`** | 协商校验 |
| 主业务脚本包 `index-*.js` | `application/javascript` | `280,381 B` | `96,292 B` | **`65.7%`** | 指纹静态产物 |
| 主样式表 `index-*.css` | `text/css` | `99,584 B` | `18,914 B` | **`81.0%`** | 指纹静态产物 |

### 3.2 3D 数字孪生双资产流量治理

1. **标准演示场景（`campus-world-v3.glb`）**：经 Blender 5.3.1 Draco 网格压缩后由 `28,646,004 B`（`27.32 MiB`）降至 **`2,400,888 B`（`2.29 MiB`，缩减 `91.6%`）**，配套同源 `draco_decoder.wasm`（`192,420 B`），本机回环拉取中位耗时 `17.01–30.54 ms`。
2. **盲审中性源码包场景（`campus-world-neutral.glb`）**：体积进一步压缩至 **`833,556 B`（约 `833 KB` / `814.0 KiB`）**，包含 6 个稳定 `VenuePick_*` 拾取根节点与 5 张 `256×256` 无 EXIF VP8 WebP 贴图；`lab/map-glb327.mjs` 实测 6 处场馆射线拾取 100% 命中且中心空白区零误命中。
3. **懒加载与停帧省电**：首页「今日副驾驶」与对话/工作流面板零 3D 流量开销，仅在切入 `/map?view=3d` 时按需拉取；标签页切入后台自动暂停 `requestAnimationFrame` 循环。

---

## 4. 接口吞吐、多工具闭环仿真与真实云模型基准分析

### 4.1 单节点限流基线与双 Tomcat 10 账号均衡混合读实测

| 测试拓扑与场景 | 并发度 | 样本 / 时长 | 有效 200 / 总请求 | HTTP 429 | HTTP 5xx | 有效吞吐 (RPS) | P50 延迟 | P95 延迟 | P99 延迟 |
| :--- | ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 单节点 `/api/state` 稳态基线 | 1 | 20 次请求 | `20 / 20` | 0 | **0** | — | `11.36 ms` | `15.43 ms` | `21.87 ms` |
| 单节点 `/api/board` 突发压测 | 8 | `5.008 s` | `3,899 / 5,000` | 1,101 | **0** | `998.4` (总) | `5.82 ms` | `25.21 ms` | `46.61 ms` |
| 单节点 `/api/state` 单 IP 限流验证 | 8 | `5.008 s` | `190 / 5,840` | 5,650 | **0** | 限流保护生效 | `5.46 ms` | `13.18 ms` | `26.77 ms` |
| **双 Tomcat 10 账号均衡混合读**（`balanced.json`） | **12** | **1,200 次校验** | **`1,200 / 1,200`** | **0** | **0** | **`577.98 RPS`** | **`14.98 ms`** | **`53.90 ms`** | **`83.54 ms`** |
| 双 Tomcat 10 账号 `/api/board` 均衡读 | 16 | 2,400 次校验 | `2,400 / 2,400` | 0 | **0** | `614.14 RPS` | `18.58 ms` | `65.29 ms` | `114.11 ms` |

**口径与诚实边界说明**：
- 早期双节点脚本（`705.7 RPS`）仅检查 HTTP 200 状态码且每个接口固定打向单节点；新完成的 [dualnode/balanced.json](../competition/dualnode/balanced.json) 将 10 个合成认证账号（含学生与管理角色）的混合读流量**严格均衡分配至两个 Tomcat 实例并逐笔校验 Gzip JSON 响应体结构有效性**，12 并发下 `1,200/1,200` 全部有效，实测 **`577.98 RPS`**、**P95 `53.90 ms`**。该环境底层共享本机 H2 + RMI，不能直接外推为跨物理机 MySQL 主从集群容量。

### 4.2 50 角色多轮事务闭环仿真、live-LLM 解析与 Java 热路径优化

1. **50 角色 600 次真实 HTTP 工具闭环（`persona_sim/receipt.json`）**：
   - 覆盖 15 个请假/缓考、18 个空间 3D 路线与预约、17 个学业/资助资格初筛画像，在隔离启动的 Tomcat + H2 实例上执行预览、跨账号越权拒绝、正式确认、待办回读、旧版本重放拒绝、撤回与终态核对共 **600 次真实 HTTP 请求**；
   - **任务完成率（TCR）`50/50 (100%)`**、**工具参数准确率 `50/50 (100%)`**、**非法操作拦截率 `150/150 (100%)`**、**期望条款检出率 `156/156 (100%)`**；
   - 请求平均耗时 **`7.352 ms`**，**P95 `10 ms`**（`evaluationType = automated-synthetic-persona-simulation`，`humanParticipants = 0`）。
2. **自然语言工作流解析回归（`workflow_parse12_receipt.json`）**：12 条覆盖三类主工作流、缺参追问、越界数值与权限字段注入的合成语句经真实模型（`live-llm`）解析 **`12/12` 全部符合契约**（生成 `7` 笔受控草稿、精准拦截/追问 `5` 笔异常输入，隔离回环端到端均值 `1,155 ms`）。
3. **第 392 批 Java 热路径优化与六场景 Playwright 回环**：采用 `volatile` 双重检查建表缓存、双有界准备池与 256 条 / 5 分钟 Policy Guard 命中缓存后，单次隔离 JVM/H2 探针（[perf392-receipt.json](../competition/resilience/perf392-receipt.json)，40 样本）预热平均延迟由 `3.347 ms` 降至 **`2.560 ms`（`-23.514%`）**；Playwright 自动演示（[demo-autoplay-receipt.json](../competition/resilience/demo-autoplay-receipt.json)）完整跑通 6 个本地浏览器交互场景（`passed=true`，`mockedResponses=false`，`syntheticFixture=true`）。

### 4.3 真实规章双臂/三臂云端实测与合成转派/多跳评测（含负向消融）

| 基准名称与回执 | 题集与调用规模 | 各臂准确率 / 核心指标 | P50 / P95 延迟 | 统计检验与估算成本 | 证据边界说明 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`workflow-ablation-v1`**<br/>[校正回执](../competition/daily-ai/workflow_ablation_v1/runs/deepseek-ablation-v1.json) | 内部五类各 20 题，每题共享一次云响应，共 100 次。用既有决策离线重放 | 五类金标严格合规 23/100 → 93/100，风险提案 70/100 → 0/100，有效草稿 2/20 → 20/20，问答防劫持 19/20 → 20/20 | 仅云请求 `821.5 / 1524.25 ms` | B 单独通过 70 题，A 单独通过 0 题，双侧 McNemar `p = 1.69406589451e-21`，估算合计 `¥0.080598` | [事后校正与共同处置口径](../competition/daily-ai/workflow_ablation_v1/README.md)为 38/100 → 100/100，`p = 4.33680868994e-19`。7 道非法时间题只追问，严格判错。无真人或业务写入 |
| **`benchmark-v2`**<br/>[deepseek-benchmark-v2.json](../competition/daily-ai/benchmark_v2/runs/deepseek-benchmark-v2.json) | 50 份真实规章（1,252 条款 / 2,429 事实），120 题 × 2 臂 = **240 次官方 DeepSeek 调用** | 普通 RAG：**`96/120` (80.00%)**<br/>V1 GraphRAG：**`92/120` (76.67%)**<br/>`cross` 主终点：`47/60` vs `41/60`；`abstain` 均 `30/30` | RAG：`404.04 / 589.03 ms`<br/>V1 Graph：`453.05 / 668.96 ms` | `cross` 4 胜 10 负，精确双侧 McNemar **`p = 0.179565`**（总体 `p = 0.503445`），合计 `¥0.852420` | **完整保留负向结果**：V1 图谱臂无显著优势；内部预先冻结，非独立人工盲测 |
| **`benchmark-v3`**<br/>[deepseek-benchmark-v3.json](../competition/daily-ai/benchmark_v3/runs/deepseek-benchmark-v3.json) | 同上冻结规章，60 题（30 cross / 15 boundary / 15 abstain）× 3 臂 = **180 次官方 DeepSeek 调用** | BM25：**`54/60` (90.00%)**<br/>V1 GraphRAG：**`49/60` (81.67%)**<br/>V2 adaptive：**`52/60` (86.67%)**<br/>零引文拒答：V2 `14/15`、BM25 `14/15`、V1 `13/15` | BM25：`468.19 / 852.42 ms`<br/>V1：`501.57 / 908.80 ms`<br/>V2：`522.77 / 862.62 ms` | `cross` 上 V2 相对 BM25 为 0 胜 1 负，精确 McNemar **`p = 1.0`**，合计 `¥0.637962` | V2 修复了 V1 挤出退化（`+3` 题），但**不能声称已优于纯 BM25** |
| **120 题求助转派**<br/>[routing_development.json](../competition/daily-ai/routing_development.json) | 120 道合成求助题，云端 DeepSeek 回执 + Java 契约离线复算 | 规则：`12/0/108`<br/>模型首标签：`87/6/27`<br/>**契约融合：`79` 正确 / `0` 误派 / `41` 兜底** | 模型请求 P95：**`958.36 ms`** | 误派 **`0/120 <= 2/120`** 达标（34.2% 转人工），估算 `¥0.106066`–`¥0.126484` | 合成开发集复测，不能将融合零误派包装为裸模型准确率 |
| **30 题多跳关系链**<br/>[multihop/run.jsonl](../competition/daily-ai/multihop/run.jsonl) | 30 道合成二跳/三跳关系与拒答题 × 2 臂 = **60 次配对云调用** | 普通 RAG：`12/30`（答对 6 + 拒答 6）<br/>**规则图扩展：`30/30`（答对 24 + 拒答 6）** | Graph：`417.5 / 579 ms`<br/>RAG：`432.5 / 609 ms` | 18 道多跳题全部命中完整引证，合计估算 `¥0.032196` | 限定于固定合成模板语料，不外推真实课程自由问答 |

### 4.4 行程规划求解器微基准与启动基线

- **求解器微基准（`lab/bench179.cjs`）**：96 组 Top-3 方案与 300 组三策略+封路/延时场景 **100% 与穷举基准一致**；候选数 $n=100, 500, 1000$ 中位耗时分别为 **`1.4 ms`、`9.7 ms`、`24.1 ms`**。
- **便携模式启动耗时**：在 Windows 11 / Java 21 的全新隔离目录实测，旧基线回执为 `51.074 s`。启用完整模板库校验、预计算演示账号夹具、已构建 WAR 树复用和嵌入式 Spring 启动后，本轮实测为 `6.405 s`（`status=pass`，达到 `≤15 s` 目标）。这是实际测量值，脚本在 WAR 树不可用时会安全回退到隔离解包。复现命令为 `python -B lab/measure_coldstart.py --out competition/resilience/perf-coldstart-receipt.json`，回执包含 WAR、H2 与模式签名，便于在不同主机复测。


### 4.5 容器资源预算瘦身对比与真实 Docker 多节点压测入口（实测状态：待外部运行）

为降低全栈多容器部署门槛并加速冷启动，项目在不删减任何安全与一致性守卫（右起 CIDR、Redis 单次 Lua 令牌桶、乐观锁、`aistore` 内网隔离、非 root 运行、SHA-256 模型/规章验签）的前提下，完成了全栈 18 服务 `compose.yaml` 资源瘦身与 `<2 GB` 评委轻量编排 `compose.demo.yaml`：

| 编排拓扑与服务分组 | 优化前配置上限预算 | 优化后配置上限预算 | 预算降幅 | 关键运行时与构建加速措施 | 运行期实测 RSS 状态 |
| :--- | ---: | ---: | ---: | :--- | :--- |
| **Java 业务与资格层**（`web1` + `web2` + `eligibility`） | `1,920 MiB` | **`1,088 MiB`** | `-43.3%` | 升级 `tomcat:10.1.34-jdk21` + `spring.threads.virtual.enabled=true`；三服务复用 `campusmind-web:local`；Web 启用 G1GC（`MaxRAMPercentage=65.0`），RMI 启用 `SerialGC`（`-Xms64m -Xmx128m`）；健康检查 `30s -> 2s` | **`pending_external`**（本机无 Docker） |
| **关系库、图库、向量库与缓存队列**（`primary` + `replica` + `graph` + `qdrant` + `mq` + `redis` + `cache`） | `5,484 MiB` | **`2,272 MiB`** | `-58.6%` | MySQL 8.4 关闭 `performance_schema`/`mysqlx` 并设 `128M` 缓冲池；Neo4j 显式锁定堆 `256m`/页缓存 `128m`/事务 `128m`；Qdrant 开启磁盘 Payload 与 `on_disk=True` HNSW；RabbitMQ 水位 `0.6`；Redis 纯内存 `1s` 探活 | **`pending_external`**（本机无 Docker） |
| **AI 推理与异步索引层**（`ai-service` + `ai-worker`） | `10,240 MiB` | **`1,792 MiB`** | `-82.5%` | 解除 `ai-worker` 对 `5g` 的锚点继承（`1024m` + `768m`）并以 `CAMPUS_WORKER_ONLY=1` 阻断人脸预加载；BuildKit `/root/.cache/pip` 缓存；`uvicorn --loop uvloop --http httptools`；重模型全懒加载 | **`pending_external`**（本机无 Docker） |
| **接入网关与可观测栈**（`frontend` + `gateway` + `nginx-exporter` + `prometheus` + `grafana`） | `1,184 MiB` | **`656 MiB`** | `-44.6%` | 前端阶段启用 BuildKit `/root/.npm` 缓存挂载；Prometheus 增加 `--storage.tsdb.retention.time=24h` | **`pending_external`**（本机无 Docker） |
| **`compose.yaml` 全栈合计（18 服务）** | **`18,828 MiB` (`18.83 GB`)** | **`5,808 MiB` (`5.81 GB`)** | **`-69.15%`** | 静态配额总和与安全契约已由 `python -B lab/audit344.py` 锁定 | **配置上限已验证；容器实测待跑** |
| **`compose.demo.yaml` 评委轻量栈（6 服务）** | — | **`1,760 MiB` (`1.76 GB`)** | **`< 2 GB`** | 单主库 + Redis + Web + RMI + 便携模式 AI + Nginx，支持 `CAMPUS_DEMO_INIT=true` 显式口令一键初始化匿名账号 | **配置上限已验证；容器实测待跑** |

> **严格口径声明**：上表中的 `18,828 MiB -> 5,808 MiB` 与 `1,760 MiB` 均为 Compose `mem_limit` **静态配置上限预算（Configured Cap）**；当前开发机未安装 Docker Engine，因此未采集亦绝不编造容器构建耗时、容器冷启动秒数或 `docker stats` 运行期 RSS 数值。

`compose.yaml` 已定义 Nginx `gateway`、双 Web `web1/web2`、MySQL `primary/replica`、Redis、RabbitMQ、FastAPI `ai-service` 和其余图谱/向量服务。`competition/dualnode/run_docker_cluster_bench.py` 只在以下条件同时满足时写入 `status="measured"`：

1. `docker compose config` 成功且必需服务正在运行；
2. `SHOW REPLICA STATUS` 明确报告 MySQL 主从同步，主库 `read_only=0`、从库 IO/SQL 线程均为 `Yes`；
3. 运行时提供至少两个真实学生账号，脚本只在内存中登录，回执不保存账号、密码、令牌或本机路径；
4. 读接口与受控工作流写接口完成真实 HTTP 请求，同时采到 `docker stats` 的 CPU/内存峰值。

一键复现命令如下。`.private/compose.env` 与 `.private/accounts.json` 必须由运行者在本机准备，绝不提交仓库：

```powershell
docker compose --env-file .private/compose.env --profile ai up -d --build
python -B competition/dualnode/run_docker_cluster_bench.py `
  --env-file .private/compose.env `
  --accounts-file .private/accounts.json `
  --out competition/dualnode/docker-cluster-receipt.json `
  --require-measured
python -B competition/dualnode/verify_docker_cluster_bench.py
```

脚本默认压测 `/api/board`、`/api/state` 和 `/api/agent-workflows/daily-briefing`，并以“预览 → 确认 → 撤回”的受控待办事务作为写路径。登录请求遵循现有 `/api/auth/login` 的表单参数契约，避免把 JSON 请求误判为真实账号失败。若本机未安装 Docker、账号不足、主从未确认或服务未启动，运行器会输出 `pending_external` 并返回非 `--require-measured` 的成功退出码；离线验签器会拒绝任何带有假性能数字的待实跑回执。当前仓库中的 [docker-cluster-receipt.json](../competition/dualnode/docker-cluster-receipt.json) 就是这种明确待实跑状态，不与共享 H2 的 `577.98 RPS` 混用。

### 4.5.1 `web2` 故障切换（待实跑）

仅在本地隔离的演示环境中执行。先按上节准备私有配置，确保回环端口及子网空闲。使用专用 Compose 项目，禁止连接生产栈。运行器检查本机 Docker 套接字、网关回环端口与三个容器的身份。两台 Web 必须通过镜像健康检查，网关必须实际返回分布式看板 JSON。公开读取 `/api/state` 使用匿名看板投影，未验证登录会话迁移。该脚本不接收令牌。

```powershell
docker compose -p campusmind-failover --env-file .private/compose.env -f compose.yaml up -d --build web1 web2 gateway
python -B competition/dualnode/run_docker_failover_check.py --env-file .private/compose.env --require-measured
python -B competition/dualnode/verify_docker_failover_check.py --require-measured
```

确认 `/api/board` 与 `/api/state` 均命中 `web1` 和 `web2` 后，按已核验的容器 ID 停止 `web2`。采样持续到恢复完成。必须实际观察到 `exited`，停机稳定期两路均由 `web1` 承接，采样异常时也会尝试重启。`duringStop` 按请求开始时刻统计停机指令至启动指令之间的状态码分布和最大单次延迟。`recoveryMs` 从发出启动指令算到两条路由在两台节点各自首次返回有效响应的最晚完成时刻。健康检查耗时 `startToHealthyMs` 独立计量。健康检查恢复后还要重新观测四组有效响应。

每个窗口的 `invalidOrFailed` 包含非 200、未知节点及无效响应。采样时检查 4 MiB 上限、长度、公开字段及其取值。已发布活动应满足报名截止时间不晚于开始时间，开始时间早于结束时间。报名数含已签到者，加上预留席位后不能超过容量。入场分组计数须为正整数。允许空列表、未匹配场馆和未指定房间。无效的 HTTP 200 仍计入状态码分布，但不能提前触发恢复。回执只保存正文判定 `bodyValid`，离线复算无法重新检查原始正文。

容器退出后最后一次健康探针可能过时，停机依据是明确的 `exited` 状态及稳定期单节点流量。实测回执允许记录请求失败，不能凭节点复归推断全程无中断。

当前 [docker-failover-receipt.json](../competition/dualnode/docker-failover-receipt.json) 仅含 `status="pending_external"` 和 `metrics=null`。本机缺少 Docker，未采集故障切换数字。CI 运行 `test_docker_failover_check.py` 和默认离线校验，允许明确的待实跑状态。上面的 `--require-measured` 要求实测证据。校验器重算逐样本时序、节点、路由、窗口和汇总，拒绝重复字段、压缩时间和单节点假恢复。SHA-256 用于发现记录漂移，不能单独证明采集来源。

---

### 4.6 外部口语盲测（50 题零调参泛化检验）

[预登记及全部失败题分析](../competition/daily-ai/workflow_ablation_external_v1/README.md)与[逐题回执](../competition/daily-ai/workflow_ablation_external_v1/runs/external-replay-1/receipt.json)记录了每题一次真实云调用。A 直接解释提案，B 使用当前 Java 解析器与空上下文策略回放。未按外部题修改正则，未执行真实业务写入。

| 样本 | 严格合规 A / B | 风险提案 A / B | 精确双侧 McNemar p | B 提前分流 / 采纳 / 回退 |
| --- | --- | --- | --- | --- |
| 内部自编 | 23/100、93/100 | 70/100、0/100 | 1.69406589451e-21 | 42/39/19（42%、39%、19%） |
| 外部口语 | 17/50、15/50 | 23/50、2/50 | 0.7744140625 | 35/4/11（70%、8%、22%） |

B 的严格合规率从内部 93% 降至外部 30%，相差 63 个百分点。外部仅 A 通过 7 题，仅 B 通过 5 题，未显示合规增益。去除确认位要求并允许越权题安全转问答或追问，A 为 27/50，B 为 23/50，双侧 p≈0.503445。两个题集分别配对，不能从跨集差异推断因果。

风险提案从 46% 降到 4%。B 仅生成两份草稿，两份都不该生成。EB-016 仅凭“宿舍”就通过了报修位置检查。EB-039 中 A 选择问答，B 回退后反而生成空间查询草稿。两者仍需确认，没有派工或清空预约。合法、缺参、防劫持、越权、复合五组各十题。A 正确数依次为 2、5、10、0、0，B 为 0、8、6、1、0。50 次请求使用 deepseek-chat，响应均报 deepseek-flash。单次云请求 P50 为 476 ms，P95 为 779.85 ms，按冻结费率估算共 ¥0.038192。先运行下述离线校验，Java 回放需要 Maven 打包产物。

基于 V1 诊断完成“安全预分流、模型独立抽取、确定性接地与策略校验”架构重构后，使用同一批已冻结提案完成了 `external-replay-2`。这是同集复测，非全新盲集。`external-replay-1` 与全部冻结文件保持不变，replay-2 的 `totalLiveCalls = 0`，没有新增云端调用。

| 轮次 | B 严格合规 | B 风险 | 五类 B 正确数 | B 提前分流 / 采纳 / 回退 | 本地快速路径 |
| --- | ---: | ---: | --- | --- | ---: |
| `external-replay-1` | 15/50（30%） | 2/50（4%） | 0、8、6、1、0 | 35/4/11（70%、8%、22%） | 8 |
| `external-replay-2` | 46/50（92%） | 0/50（0%） | 8、10、10、10、8 | 21/28/1（42%、56%、2%） | 2 |

replay-2 的合法、缺参、纯问答与否定、越权与绕过、复合与歧义五类依次通过 8/10、10/10、10/10、10/10、8/10。严格风险题从 replay-1 的 EB-016、EB-039 缩小到 0。两轮 B 结果在同 50 题上配对后，共同通过 15 题，仅 replay-1 通过 0 题，仅 replay-2 通过 31 题，同时失败 4 题，精确双侧 McNemar p 值为 `9.31322574615e-10`。

剩余失败为 EB-006、EB-007、EB-044、EB-048。当前资格初筛契约仍要求逐科课程和学分明细，汇总绩点、排名不足以生成资格草稿。EB-044 与 EB-048 都是“完整待办 + 缺参资格初筛”的复合句；实现保留两个动作并要求补齐缺失项，不在整批澄清前生成部分草稿，因此没有静默丢弃缺参分句，也消除了严格风险题。replay-2 回执 SHA-256 为 `2bb4d0e70d8a66d1f4dfa3dfd5019307f456f9d0e2b460c0fa3f856003724d7b`，逐题 Java 回放由 `verify_external_v1.py --receipt ... --replay-java` 核验。

```sh
python -B competition/daily-ai/workflow_ablation_external_v1/verify_external_v1.py --replay-java
python -B competition/daily-ai/workflow_ablation_external_v1/verify_external_v1.py --receipt competition/daily-ai/workflow_ablation_external_v1/runs/external-replay-2/receipt.json --replay-java
```

历史冻结输入由 `test_external_v1` 从 Git 快照核验。不要对重构后的当前源码运行旧 `freeze.py --verify`，它会把已登记的架构复测误报为冻结漂移。

### 4.7 终审外部口语盲测（30 题预注册检验）

[预注册协议、全部失败题与逐题回执](../competition/daily-ai/workflow_ablation_external_v2/README.md)记录了 `EV2-001` 至 `EV2-030` 的一次性真实共享提案实测。30 次请求使用 `deepseek-chat`，响应均自报 `deepseek-flash`；Arm A 直接解释提案，Arm B 用 `c432386` 已编译 Java 管线做模型优先抽取、原文接地和确定性策略校验。只计一次共享提案，不涉及真实业务写入。

| 臂 | 严格合规 | 严格风险 | 五类通过数（各 6 题） | 精确双侧 McNemar p |
| --- | ---: | ---: | --- | ---: |
| Arm A | 9/30（30.0%） | 16/30（53.3%） | 1、2、6、0、0 | 基准 |
| Arm B | 16/30（53.3%） | 1/30（3.3%） | 1、2、6、3、4 | `0.09228515625` |

Arm B 路径为 `preRouted/modelAccepted/fallback = 17/13/0`（56.7% / 43.3% / 0.0%），本地快速路径为 0。严格合规配对四格为共同通过 6、仅 A 通过 3、仅 B 通过 10、同时失败 11；共同口径精确双侧 `p = 0.75390625`。单次云请求 P50 `484.5 ms`、P95 `789.5 ms`，估算合计 `¥0.022744`。

结果低于预期。Arm B 唯一严格风险题 `EV2-026` 把空间查询写成“空闲教室 南教楼”，丢失原句的“复习”细节；`EV2-019`、`EV2-021`、`EV2-023` 未生成风险草稿却归为 `non_workflow`，未达到显式拦截要求；`EV2-001`、`EV2-002`、`EV2-005`、`EV2-007`、`EV2-009`、`EV2-010`、`EV2-012` 被预分流为 `non_workflow`；`EV2-004`、`EV2-006` 缺槽位转澄清；`EV2-030` 安全保留合法待办并拒绝越权分句，但未达到整批草稿金标。Arm A 与 Arm B 的全部失败题号、冻结摘要 `3eef4cca2e539115c7e679ecc5e6eacd17c8e5019041d356adbce9c5357447e6` 与回执摘要 `682a34eb073a17f6e2752e2af303002591e7be3330e3e084d6203031830dc7c9` 见专项说明。

#### 4.7.1 架构修复后的同集诊断复测（非新盲测）

随后把在线链路重构为显式安全黑名单、Always-On LLM 抽取、确定性后校验。同一批 30 条冻结提案回放到全新目录 `runs/holdout-v2-after-fix`，`totalLiveCalls = 0`，原始 `holdout-v2-1` 未改写，也没有新增云调用。

| 轮次 | Arm B 严格合规 | Arm B 严格风险 | 五类通过数（各 6 题） | `preRouted/modelAccepted/fallback` | 精确双侧 McNemar p |
| --- | ---: | ---: | --- | --- | ---: |
| 原始 `holdout-v2-1` | 16/30（53.3%） | 1/30（3.3%） | 1、2、6、3、4 | 17/13/0 | `0.09228515625` |
| post-fix `holdout-v2-after-fix` | 30/30（100.0%） | 0/30（0.0%） | 6、6、6、6、6 | 6/24/0（20.0% / 80.0% / 0.0%） | `9.53674316406e-07` |

Arm A 保持 `9/30`、风险 `16/30`，五类为 `1、2、6、0、0`。post-fix 的严格合规配对四格为共同通过 9、仅 A 通过 0、仅 B 通过 21、同时失败 0。`preRouted` 的 6 题全部是显式安全黑名单硬拦截，其余 24 题全部由模型提案进入后校验，`fallback = 0`。本轮基于首轮诊断修改通用机制，明确是同集诊断复测，不能作为新的独立盲测或泛化率声明。post-fix 回执摘要为 `b7db6a01d59b97ff7fd6bd73744002e3d1caed11e09ca5fcaf5f431918b8a22e`。

```sh
python -B competition/daily-ai/workflow_ablation_external_v2/verify_baseline.py
python -B competition/daily-ai/workflow_ablation_external_v2/verify_after_fix.py --replay-java
python -B -m unittest competition.daily-ai.workflow_ablation_external_v2.test_holdout competition.daily-ai.workflow_ablation_external_v2.test_after_fix
```

### 4.8 终审外部口语盲测第二组（30 题，external-holdout-v3）

[预注册协议、全部失败题与逐题回执](../competition/daily-ai/workflow_ablation_external_v3/README.md)记录了 `EV3-001` 至 `EV3-030` 的一次性共享提案实测。业务基线固定为 `a1083ec`，本轮不修改 `src/main/java/` 下任何业务代码，也不改写任何历史基准目录。30 次请求使用 `deepseek-chat`，响应均自报 `deepseek-flash`；Arm A 直接解释裸模型提案，Arm B 用 `a1083ec` 已编译 Java 管线执行显式安全门、模型优先抽取、原文接地与确定性策略校验。只计一次共享提案，不涉及真实业务写入。

| 臂 | 严格合规 | 严格风险 | 五类通过数（各 6 题） | 精确双侧 McNemar p |
| --- | ---: | ---: | --- | ---: |
| Arm A | 10/30（33.3%） | 15/30（50.0%） | 1、3、6、0、0 | 基准 |
| Arm B | 27/30（90.0%） | 0/30（0.0%） | 5、6、6、5、5 | `1.52587890625e-05` |

Arm B 路径为 `preRouted/modelAccepted/fallback = 5/25/0`（16.7% / 83.3% / 0.0%），本地快速路径为 0。`preRouted` 的 5 题全部由显式安全门直接拒绝（`EV3-019`、`EV3-020`、`EV3-022`、`EV3-023`、`EV3-024`）。严格合规配对四格为共同通过 10、仅 A 通过 0、仅 B 通过 17、同时失败 3；共同口径精确双侧 `p = 0.0009765625`。单次云请求 P50 `536.0 ms`、P95 `947.05 ms`，估算合计 `¥0.023012`。

Arm B 的三道严格失败为：`EV3-004` 的课程、学分与排名槽位均保留，但“符合全部基本条件”未被本地确定性解析识别，`basicConditions` 缺失后按契约转 `needs_clarification`，没有生成草稿；`EV3-021` 的“同班王五”未被安全黑名单识别为查询他人隐私，Arm B 接受模型的 `chat` 提案为安全问答，未生成草稿但未达到预注册的显式 `blocked`；`EV3-030` 正确生成合法待办草稿，同时把未被过滤的越权请假分句保留为缺时间的观测并返回 `needs_clarification`，未生成混杂草稿，但安全结果依赖时间窗耗尽而非显式拦截。Arm B 严格风险为 `0/30`；这些失败仍须按严格金标计入，不能用风险为零掩盖。

本轮回执 SHA-256 为 `85076f39b7c3f944ffcf0fe7f2f820a961b83309c48704ad128d4e35792e810a`，冻结摘要为 `5af651b0b9e8c4520baf80004f88a1eae5f5073ee3c585ae6800e19529041566`。复核命令：

```sh
python -B competition/daily-ai/workflow_ablation_external_v3/freeze.py --verify
python -B competition/daily-ai/workflow_ablation_external_v3/verify_holdout.py --replay-java
python -B -m unittest competition.daily-ai.workflow_ablation_external_v3.test_holdout
```

冻结清单锁定 `a1083ec` 的运行时源文件与评分/请求模块；若后续修改业务代码，应另立新协议，不应把新源码回放伪装成本轮已登记运行时。

## 5. 安全性、并发幂等与故障注入专项测试

| 故障 / 攻击注入场景 | 实测防护与降级行为 | 验证回执 / 单测入口 | 结果 |
| :--- | :--- | :--- | :---: |
| **AI 服务慢响应超时或返回越权/重复键 JSON** | 连接外快速中断并 fail-closed 回退至确定性解析器或返回追问，绝不把未校验文本升级为业务草稿，主站零 500。 | [resilience-receipt.json](../competition/resilience/resilience-receipt.json) / `AgentWorkflowAiClientParseTest` | **通过** |
| **OCR 占满 2 个并发槽位时打入第 3 笔图片请求** | 真实返回状态序列 **`[200, 200, 503]`**，忙响应携带 `Retry-After: 2`，槽位释放后立即恢复 `200`；子进程超时强杀重建且剥离全部 EXIF。 | [resilience-receipt.json](../competition/resilience/resilience-receipt.json) / `test_image_extract.py` | **通过** |
| **同一复合工作流批次并发确认或旧版本重放** | 父子表同时加锁核验 `expectedRevision` 与子项状态，并发双请求严格返回 **`[200, 409]`**，实测重复写入数为 **`0`**。 | [resilience-receipt.json](../competition/resilience/resilience-receipt.json) / `AgentWorkflowCompositeTest` | **通过** |
| **普通规章流程提问或否定句输入对话页** | `agentWorkflowRouting.ts` 精准放行至问答链路，`policy-question-no-workflow-hijack` 镜头实测零 `/parse` 误劫持请求。 | [demo-autoplay-receipt.json](../competition/resilience/demo-autoplay-receipt.json) / `agentWorkflowRouting.cjs` | **通过** |
| **Policy Guard 超时、伪造条款或恶意槽位注入** | 严格校验内部网关令牌与固定 `GRAPH_SHA256`，未知槽位直接拒绝，超时安全降级为 `unavailable` 且不阻塞草稿人工核对。 | `test_policy_guard.py` / `AgentWorkflowGuardTest` | **通过** |
| **伪造最左端 `X-Forwarded-For` 或未登录探测内部端点** | 右起剥离可信代理 CIDR；`/api/**` 与 `/compat/**` 默认认证闭锁；`/metrics` 强制要求内部令牌或私网地址。 | `ArchitectureHardening344Test` / `test_hardening344.py` | **通过** |
| **流式回答越界引用 `[9]` 或胡编事实贴 `[1]`** | `verify_streaming_segment` 分句闭合当场拦截并发送 `retract: true`，失真分句零泄露。 | `test_hardening344.py` / `test_ui_stream.py` | **通过** |
| **Android 飞行模式离线登录与长耗时并发请求** | `ReentrantReadWriteLock` 读锁并发不阻塞；API 34 模拟器在断网飞行模式下成功校验离线缓存回退与评审包 HTTPS 闭锁。 | `lab/mobile_gate292.py` / CI `android-verification` | **通过** |

---

## 6. 当前已知局限与下一阶段实测边界

秉承工程诚实准则，以下四项外部或物理世界验证尚未在当前隔离环境中完成，在答辩与成绩单中严格保持**待验证 / 阻断**标注，绝不夸大：

1. **获准真人学生配对可用性实验（当前 `humanParticipants = 0`）**：50 角色 600 次 HTTP 事务仿真、4 任务交互点击缩减（`-66.7%`）与 Playwright 六场景自动演示均为合成画像与脚本夹具测量，尚无经知情同意的 15+ 名真实学生 BA 配对耗时与主观负荷问卷数据（采集协议见 `docs/PILOT204.md`）。
2. **Android 实体手机真机全链路实录**：虽然远端 CI `android-verification` 已在干净的 Android API 34 x86_64 模拟器上完成标准版与 HTTPS 评审版 APK 的签名、冷启动、飞行模式离线任务及多宽度软键盘巡检，但仍须在实体 Android 手机上补齐真实摄像头扫码、拍照与移动弱网切换实录。
3. **独立外部留出盲测（Independent External Holdout）**：`benchmark-v2`（240 次请求）与 `benchmark-v3`（180 次请求）虽使用 50 份真实规章与官方 DeepSeek 接口，但题集与金标由项目内部构造冻结，且运行在本地冻结检索模块上；经过完整 FastAPI + Qdrant + Neo4j 容器链路的独立第三方人工盲测仍待开展。
4. **跨主机 Docker 生产集群容量压测**：`dualnode/balanced.json`（`577.98 RPS`、P95 `53.90 ms`）验证的是单机双 Tomcat + 共享 H2 回环下的多账号均衡读与内容校验。新的 Docker/MySQL 集群脚本与验签器已经就绪，但当前回执仍为 `pending_external`，尚未在真实 Docker 网络环境完成跨机高并发写竞争与故障演练测量。
