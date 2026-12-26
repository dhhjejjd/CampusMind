# CampusMind 测试与数据流量性能分析报告

> **对应竞赛材料要求**：软件工程质量 · 测试文档与数据流量及性能分析（参照大赛通知关于运行环境、流量记录、时延分位、资源消耗、失败统计与复现命令的规范）。
> **数据诚实边界**：本报告严格区分**本机实测（Measured Loopback）**、**合成基准（Synthetic Benchmark）**与**待多节点/真机验证项（Pending Production / Real-Device）**；单机回环测试结果绝不外推为多机公网生产容量。

---

## 1. 测试体系与自动化门禁矩阵

CampusMind 建立了跨 Java 后端、Python AI 服务、Web 前端、Android 客户端与匿名合规的五层自动化回归体系：

| 测试层级 | 覆盖范围与核心验证点 | 复现命令 | 当前状态 |
| :--- | :--- | :--- | :---: |
| **后端架构与业务单测** | 事务外资格校验、请求内鉴权缓存、GET 读副本路由、右起 CIDR 防伪、毫秒令牌桶 Lua 限流、ECDSA 设备挑战、排练求解器、局部计划补丁、Agent 契约与 8 类越权拦截。 | `.runtime/apache-maven-3.10.3/bin/mvn.cmd -o -B test` | **通过** |
| **AI 服务与 RAG 单测** | 43 项用例覆盖生命周期 Redis 连接池复用、身份网关有序故障转移、内部端点守卫、SQLite WAL 审计微批、分布式回收站/恢复、分句增量接地流式输出、诚实拒答与容错 GraphRAG 排序。 | `.runtime/library-env/Scripts/python.exe -B -m unittest discover -s ai-service -p "test_*.py"` | **43 / 43 通过** |
| **前端与交互契约回归** | TypeScript 全量类型检查、生产打包、`WeakMap` 并发同尺寸文件上传防误杀、Action Card 动态确认徽标、语音朗读生命周期、3D 路网射线去重与无障碍策略门禁。 | `npm run build` / `node ui/tests/httpDedup344.cjs` / `node lab/map327.mjs` / `node lab/voice183.cjs` | **通过** |
| **Android 网络与安全门禁** | Manifest v0.13 校验、网络安全配置（仅回环允许明文）、`ReentrantReadWriteLock` 并发读锁与凭证轮换延迟写锁、分级超时契约。 | `python -B lab/mobile_gate292.py` | **通过** |
| **交付前总检与匿名扫描** | 纠错索引 1:1 校验、阅读导航死链与夸大词拦截、中性展示资产逐字节校验、源码候选白名单构建、全生产目录校名/凭据/私有路径扫描。 | `python -B lab/preflight206.py` / `python -B lab/audit344.py` / `python -B competition/blind-review/check.py --repo` | **通过** |

---

## 2. 测试硬件与运行环境说明

本轮便携版实测在以下固定本机环境中采集（详细原始记录见 [BENCH343-portable.md](BENCH343-portable.md)）：

- **操作系统**：Windows 11 专业版 64-bit（`10.0.26200`）
- **处理器与内存**：8 核 16 线程 x86_64 处理器（Ryzen 7 7840HS），物理内存约 `27.82 GiB`
- **运行时版本**：JDK `21.0.12`（编译目标 Java 17）、Python `3.13.10`、Node.js `v24.18.0`、Chrome Headless（`playwright-core 1.56.1`）
- **服务拓扑**：单机便携版 Apache Tomcat `10.1.34`（已开启 HTTP Connector Gzip 压缩，`compressionMinSize="256"`）+ 本地 H2 `2.3.232` TCP 实例（`127.0.0.1`）

---

## 3. 数据流量与传输载荷优化分析

### 3.1 Web 核心资源与 API 载荷（Gzip 压缩前后对比）

针对校园移动网络与弱网加载场景，系统对 HTML、JS/CSS 产物及 JSON 状态接口全面启用 Gzip 传输压缩（便携版由 `local_run.py` 注入 Tomcat Connector 压缩配置，分布式模式由 `nginx.conf` 统一压缩）：

| 资源路径 | 资源类型 | 原始字节数（Raw） | Gzip 传输字节数 | 流量缩减率 | 缓存与安全策略 |
| :--- | :--- | ---: | ---: | ---: | :--- |
| `/`（应用入口 HTML） | `text/html` | `2,436 B` | `1,166 B` | **`52.1%`** | `no-cache, must-revalidate` |
| `/api/state`（全局状态快照） | `application/json` | `1,445 B` | `597 B` | **`58.7%`** | `no-store`（防敏感残留） |
| `/api/board`（公开看板投影） | `application/json` | `1,445 B` | `596 B` | **`58.8%`** | `no-store` |
| `/vue.js`（前端运行时） | `application/javascript` | `157,924 B` | `57,695 B` | **`63.5%`** | 协商校验 |
| `/echarts.js`（可视化库） | `application/javascript` | `1,030,855 B` | `334,457 B` | **`67.6%`** | 协商校验 |
| 主业务脚本包 `index-*.js` | `application/javascript` | `280,381 B` | `96,292 B` | **`65.7%`** | 指纹静态产物 |
| 主样式表 `index-*.css` | `text/css` | `99,584 B` | `18,914 B` | **`81.0%`** | 指纹静态产物 |

### 3.2 3D 数字孪生资产流量治理

校园全景三维场景 `campus-world-v3.glb` 原体积高达 `28,646,004 B`（`27.32 MiB`），是首屏进场最大的带宽瓶颈。经 Blender 5.3.1 Draco 网格几何压缩与本地 `/assets/twin-codecs/draco/draco_decoder.wasm`（`192,420 B`）按需解码改造后：

- **模型传输体积**：降至 **`2,400,888 B`（`2.29 MiB`）**，单次进场流量立减 **`91.6%`**（节省超过 `24.9 MiB`）；
- **按需懒加载与停帧保护**：3D 模型与 WASM 解码器仅在用户进入地图 3D 视图时拉取，首页「今日副驾驶」与常规对话页面零 3D 流量开销；页面切入后台或隐藏时自动暂停 `requestAnimationFrame` 渲染循环以降低 GPU/电量消耗。
- **本机回环拉取时延**：`campus-world-v3.glb` 5 次采样中位耗时 `17.01 ms`（次轮 `30.54 ms`），WASM 解码器中位耗时 `4.74–5.98 ms`。

---

## 4. 接口时延分位、限流保护与算法性能

### 4.1 HTTP 接口延迟分位与限流行为分析（本机回环）

| 测试场景 | 并发度 | 持续时长 | 总请求数 | HTTP 200 | HTTP 429（主动限流） | HTTP 5xx | 200 P50 | 200 P95 | 200 P99 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `/api/state` 顺序稳态基线 | 1 | 20 次请求 | 20 | 20 | 0 | **0** | `11.36 ms` | `15.43 ms` | `21.87 ms` |
| `/api/board` 8 并发突发压测 | 8 | `5.008 s` | 5,000 | 3,899 | 1,101 | **0** | `5.82 ms` | `25.21 ms` | `46.61 ms` |
| `/api/state` 8 并发单 IP 限流验证 | 8 | `5.008 s` | 5,840 | 190 | 5,650 | **0** | `5.46 ms` | `13.18 ms` | `26.77 ms` |

**技术解读与限流架构演进**：
1. **为何单 IP 压测出现预期内的 `HTTP 429`**：`CampusSecurity.java` 对匿名客户端按单 IP 施加差异化配额保护——`/api/state` 为 `180 次/分钟`，`/api/board` 为 `3,600 次/分钟`。单机回环压测来自同一 IP `127.0.0.1`，在桶配额耗尽后精准触发 `429 Too Many Requests` 且全程 **`0` 次 5xx 错误**，验证了限流保护的有效性；不应将包含 `429` 拦截的回环总吞吐误读为业务数据库写吞吐。
2. **消除固定窗口 2 倍突刺**：分布式 Redis 限流脚本已升级为单次原子 Lua **毫秒级连续补充令牌桶**（`HMGET`/`HMSET` 维护剩余令牌与毫秒时间戳 + `PEXPIRE`），在保持 1 次 Redis RTT 的同时彻底消除了每分钟窗口交界处的双倍突发流量漏洞。

### 4.2 行程规划求解器微基准（`lab/bench179.cjs`）

在合成活动候选集上对比索引求解器与穷举参考扫描（排除首轮 JIT 预热，取后 5 轮中位数）：

- **准确性**：96 组 Top-3 方案比对与 300 组三策略（兴趣优先 / 少走路 / 转场从容 + 封路绕行与恢复）首选方案比对 **100% 与参考扫描一致**。
- **计算耗时与内存**：
  - `n = 100` 候选活动：中位耗时 **`1.4 ms`**（Node 进程峰值 RSS `106,172 KiB`）
  - `n = 500` 候选活动：中位耗时 **`9.7 ms`**（Node 进程峰值 RSS `108,864 KiB`）
  - `n = 1000` 候选活动：中位耗时 **`24.1 ms`**（Node 进程峰值 RSS `113,396 KiB`）

### 4.3 流式 RAG 首句响应（TTFT）与安全接地平衡

在 `ai-service/app.py` 与 `ai-service/knowledge.py` 中，流式问答接口 `/users/{uid}/scopes/{scope}/ask/stream` 采用**分句增量门控输出**：
- 模型每闭合一个带引用分句（如 `...[1]。`），服务端立即在内存中校验索引清单未变、引用编号合法且分句实词与所引资料片段满足接地覆盖率（长句至少 2 个独立实词且覆盖率 ≥ 20%），通过后**立即向客户端 flush 该分句 delta**，无需等待后续段落生成完毕，从而兼顾真实流式首句体验与防幻觉闭锁（已由 `test_hardening344.py` 时序断言覆盖）。

### 4.4 启动耗时基线（便携模式）

- **全新隔离数据目录冷初始化**：约 `74–85.7 s`（含首次创建 H2 数据库、全量建表迁移及 11 个演示角色 PBKDF2 凭据初始化）。
- **既有数据目录暖启动**：命中 `.schema.stamp` 与 `webapp-cache` 时约 `33–41.3 s`。

---

## 5. 安全性与异常恢复专项测试

| 故障 / 攻击场景 | 预期防护行为 | 验证入口 | 结果 |
| :--- | :--- | :--- | :---: |
| 伪造最左端 `X-Forwarded-For` 绕过限流 | 从右向左跳过可信代理 CIDR，直连非可信客户端忽略全部转发头。 | `ArchitectureHardening344Test` | **通过** |
| 未登录访问 `/compat/*` 或内部 `/metrics` | Spring Security 默认认证拦截；AI 服务内部端点要求令牌或私网地址。 | `ArchitectureHardening344Test` / `test_hardening344.py` | **通过** |
| 外部 RMI 资格节点抖动拖垮数据库事务 | `BookingService` 在开启数据库短事务前完成身份复核与资格检查，失败零事务占用。 | `ArchitectureHardening344Test` | **通过** |
| 模型流式输出越界引用 `[9]` 或胡编事实贴 `[1]` | 分句校验当场抛出异常并下发 `retract: true` 错误帧，越界/失真分句零推送。 | `test_hardening344.py` / `test_ui_stream.py` | **通过** |
| 提示注入诱导卡片跳转外部钓鱼 URL 或自动报名 | 服务端仅允许 6 类受控白名单目标；报名动作强制 `requiresConfirmation=true`。 | `AgentContract319Test` / `actionCards325.cjs` | **通过** |
| 同时上传两个字节数完全相同的不同文件 | `http.ts` 基于 `WeakMap` 对象身份标签区分不同 `Blob`/`FormData`，并发放行不误杀。 | `ui/tests/httpDedup344.cjs` | **通过** |
| Android 端长耗时 AI 对话期间发起常规查询 | `ReentrantReadWriteLock` 读锁共享并发 + 端点分级超时，常规请求不被慢对话阻塞。 | `lab/mobile_gate292.py` | **通过** |

---

## 6. 当前已知局限与复赛前必补实测清单

为确保竞赛技术答辩严谨透明，以下四项尚未在本机便携环境中覆盖，已列入下一阶段 P0 实测门禁：

1. **Docker 多节点真实业务压测**：需在安装 Docker 引擎的测试机启动 `compose.yaml`（Nginx + 双 Web 实例 + MySQL 主从 + Redis + RabbitMQ + FastAPI），使用多认证账号并发压测选座、候补递补与读写分离吞吐，替代单 IP 回环采样。
2. **真实云模型 30 题 RAG/GraphRAG 盲测**：需挂载真实云端大模型 API 与 Qdrant/Neo4j 实例运行 `competition/daily-ai/eval_rag_graphrag.py`，输出真实准确率、引用精确率与拒答率报告。
3. **Android 实体真机全链路测试**：需在实体 Android 手机上完成 APK 安装、冷启动耗时、飞行模式断网回退、摄像头扫码与权限变更实测录屏。
4. **真人用户配对可用性实验**：需招募 15 名以上在籍学生按 `docs/PILOT204.md` 方案开展脱敏 BA 对照实验，采集真实任务完成时间、主观负荷与失败案例。
