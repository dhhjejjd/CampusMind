# BENCH343 — Windows 便携版实测基准报告

> 采样时间：`2026-12-24`（UTC `08:42–09:06`）
> 数据文件：[measure-portable.json](file:///C:/Users/39494/Documents/Codex/2026-11-29/new-chat/work/campus/outputs/measure-portable.json)、[path_cost_live.json](file:///C:/Users/39494/Documents/Codex/2026-11-29/new-chat/work/campus/outputs/path_cost_live.json)、[path_cost_live.csv](file:///C:/Users/39494/Documents/Codex/2026-11-29/new-chat/work/campus/outputs/path_cost_live.csv)（均位于未跟踪目录 `outputs/`，不随源码包提交）。

## 1. 测试环境与版本

| 项 | 实测值 |
|---|---|
| 操作系统 | Microsoft Windows 11 专业版（`10.0.26200`，64-bit） |
| CPU | AMD Ryzen 7 7840HS with Radeon 780M Graphics（8 核 16 逻辑线程） |
| 物理内存 | `29,167,564 KiB`（约 `27.82 GiB`） |
| Python | `3.13.10` |
| Node.js | `v24.18.0` |
| Java | Java HotSpot(TM) 64-Bit Server VM `21.0.12.1+1-LTS-4` |
| 浏览器（自动化） | Chrome headless（`playwright-core` `1.56.1`） |
| 运行栈 | 单节点便携版 Apache Tomcat `10.1.34` + H2 `2.3.232` TCP（回环 `127.0.0.1`） |

> 注：便携版中 `campus-primary` 与 `campus-replica` 两个 Hikari 连接池均指向同一本地 H2 TCP 实例，并非独立 MySQL 主从。

## 2. 启动耗时（`start-campus.ps1 -SkipBuild`）

| 场景 | 脚本就绪耗时 | 外层总墙钟耗时 | 说明 |
|---|---|---|---|
| 既有 `local-data/` 首次同步 Draco GLB | `39s` | `49.11s` | 触发 `campus-world-v3.glb`（2.29 MiB）覆盖旧缓存 |
| 既有 `local-data/` 暖启动（第 2 次） | `33s` | `41.28s` | `.schema.stamp` 与 `.war.stamp` 命中 |
| 既有 `local-data/` 暖启动（第 3 次） | `40s` | `71.46s` | 并发执行其他操作期间受系统调度影响 |
| 全新隔离数据目录（端口 `18089`）冷初始化 | `74s` | `85.66s` | 含新建 H2 库、迁移与 11 个演示账号 PBKDF2 初始化 |
| 全新隔离数据目录（端口 `18089`）暖启动 | `40s` | — | 初始化完成后二次重启 |

## 3. HTTP 接口延迟与限流表现（单机回环）

### 3.1 稳态与 8 并发 5 秒压测

`lab/measure.py` 默认断言服务端返回 `Content-Encoding: gzip`，而 `local_run.py` 未在便携版 Tomcat `Connector` 上开启 `compression="on"`，因此直接运行 `python -B lab/measure.py ...` 在第 27 行 `assert encoding=="gzip"` 处退出（exit `1`）。为如实反映便携版真实状态，使用相同 8 并发 5 秒回环采样循环单独记录状态码分布与延迟（详见 `outputs/measure-portable.json`）：

| 场景 | 并发 | 时长 | 总请求 | 吞吐（RPS） | HTTP 200 | HTTP 429 | HTTP 5xx | 200 min | 200 P50 | 200 P95 | 200 P99 | 200 max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `/api/state` 顺序稳态（限流前） | 1 | — | 20 | — | 20 | 0 | 0 | `8.95 ms` | `11.36 ms` | `15.43 ms` | `21.87 ms` | `21.87 ms` |
| `/api/board` 突发压测 | 8 | `5.008s` | 5,000 | `998.4` | 3,899 | 1,101 | 0 | `2.34 ms` | `5.82 ms` | `25.21 ms` | `46.61 ms` | `159.23 ms` |
| `/api/state` 突发压测 | 8 | `5.008s` | 5,840 | `1,166.1` | 190 | 5,650 | 0 | `3.06 ms` | `5.46 ms` | `13.18 ms` | `26.77 ms` | `28.48 ms` |

解读（对照 `src/main/java/campus/CampusSecurity.java` Bucket4j 规则）：

- `/api/state` 匿名单 IP 限流为 `180 次/分钟`，8 并发突发时放行 `190` 次（初始桶 + 5 秒窗口补充），其余 `5,650` 次返回 `HTTP 429`，`HTTP 5xx = 0`。
- `/api/board` 匿名单 IP 限流为 `3,600 次/分钟`，放行 `3,899` 次（初始桶 + 5 秒窗口补充），其余 `1,101` 次返回 `HTTP 429`，`HTTP 5xx = 0`。
- 这些 `429` 属于单 IP 限流策略主动拦截，不应误报为服务崩溃，也不能将 `998–1,166 RPS` 当作生产业务容量。

### 3.2 传输体积与客户端 gzip 等效体积

以下资源在便携版 Tomcat 实测均返回 `server_content_encoding = null`（未开启服务端 gzip）。表中同时给出真实未压缩传输字节与客户端按 gzip level 6/9 压缩的等效体积（供生产前置反代开启压缩后参考）：

| 路径 | 状态 | 真实传输（未压缩） | gzip-6 等效 | gzip-9 等效 | 缩减比例（gzip-6） | Cache-Control |
|---|---:|---:|---:|---:|---:|---|
| `/` | 200 | `2,436 B` | `1,166 B` | `1,166 B` | `52.1%` | `no-cache, no-store, max-age=0, must-revalidate` |
| `/ui-dist/index.html` | 200 | `2,436 B` | `1,167 B` | `1,167 B` | `52.1%` | `no-cache, no-store, max-age=0, must-revalidate` |
| `/vue.js` | 200 | `157,924 B` | `57,695 B` | `57,612 B` | `63.5%` | `no-cache, no-store, max-age=0, must-revalidate` |
| `/echarts.js` | 200 | `1,030,855 B` | `334,457 B` | `333,532 B` | `67.6%` | `no-cache, no-store, max-age=0, must-revalidate` |
| `/api/state` | 200 | `1,445 B` | `597 B` | `597 B` | `58.7%` | `no-store` |
| `/api/board` | 200 | `1,445 B` | `596 B` | `596 B` | `58.8%` | `no-store` |
| `/ui-dist/assets/index-BNNUqTIA.js` | 200 | `280,381 B` | `96,292 B` | — | `65.7%` | `no-cache, no-store, max-age=0, must-revalidate` |
| `/ui-dist/assets/framework-VmgqNZAM.js` | 200 | `134,491 B` | `52,471 B` | — | `61.0%` | `no-cache, no-store, max-age=0, must-revalidate` |
| `/ui-dist/assets/index-CCcBlSZA.css` | 200 | `99,584 B` | `18,914 B` | — | `81.0%` | `no-cache, no-store, max-age=0, must-revalidate` |

## 4. 3D Draco GLB 与解码器在线校验

重启服务后，`local_run.py` 已将缓存中旧版未压缩模型（`28,646,004 B`，`27.32 MiB`）同步为 Draco 压缩版（`2,400,888 B`，`2.29 MiB`，体积下降 **`91.6%`**）。在线 5 次回环拉取结果：

| 资源 | 状态 | 字节数 | Content-Type | 第 1 轮 5 次样本（ms） | 第 1 轮中位 | 第 2 轮 5 次样本（ms） | 第 2 轮中位 |
|---|---:|---:|---|---|---:|---|---:|
| `/assets/campus-world-v3.glb` | 200 | `2,400,888` | `application/octet-stream` | `[48.99, 28.07, 17.01, 12.39, 15.12]` | `17.01 ms` | `[34.01, 14.16, 34.03, 30.54, 12.52]` | `30.54 ms` |
| `/assets/twin-codecs/draco/draco_decoder.wasm` | 200 | `192,420` | `application/wasm` | `[13.47, 5.67, 5.32, 5.98, 6.33]` | `5.98 ms` | `[13.14, 26.28, 4.33, 4.74, 4.64]` | `4.74 ms` |

## 5. 行程规划求解器微基准（`lab/bench179.cjs`）

命令：`node lab/bench179.cjs`（Node `v24.18.0`，合成数据，排除第 1 次预热，中位数取后 5 次）。

- 正确性断言通过：`PASS 96 indexed top-3 comparisons against reference scan`、`PASS 300 first-choice comparisons, 3 strategies, blocked segment, delay, restoration`。

| 候选规模 `n` | 5 次耗时（ms） | 中位数（ms） | 进程峰值 RSS（KiB） |
|---:|---|---:|---:|
| 100 | `[1.4, 1.4, 1.8, 1.2, 1.2]` | `1.4` | `106,172` |
| 500 | `[9.7, 7.9, 9.9, 13.7, 8]` | `9.7` | `108,864` |
| 1000 | `[24.1, 20.2, 19, 39.8, 67.6]` | `24.1` | `113,396` |

> 注：`peakRssKiB` 仅表示该 Node 进程峰值内存，不代表整机或后端服务内存。

## 6. 实时浏览器路径成本评测（`competition/daily-ai/path_cost_eval.cjs`）

已修复该脚本以支持：

- 自动探测 Windows Chrome/Edge（未设置 `CHROME_PATH` 时）；
- 运行时可选读取隔离数据目录下的学生演示凭据（绝不硬编码或输出任何秘密），若缺失或鉴权被拒则诚实回退为未登录壳层观测；
- 通过拦截 `history.pushState`/`replaceState`/`popstate`/`hashchange` 准确记录 Vue Router 路由跳转次数，且仅对真实文本输入控件统计 `typedChars`（排除复选框 `"on"` 事件噪声）；
- `--self-test` 逻辑与输出保持不变，实测仍通过（exit `0`）。

因现有 `local-data/campus.mv.db` 的 `identities` 表为空且 `local-data/webapp-cache/index.html` 过期（见第 7 节），认证态 4 任务实测在隔离的全新便携版 H2 实例（`http://127.0.0.1:18089`，入口 `/ui-dist/index.html?profile=blind-review`，测完已停服并删除临时目录）完成：

| 任务 | 模式 | 路由跳转 | 点击/按键 | 文本输入字符 | 耗时（ms） | 终点路由 | 状态 |
|---|---|---:|---:|---:|---:|---|---|
| T1 查找空档并定位无冲突活动 | manual | 2 | 5 | 0 | 620 | `#/events?id=1` | `measured-auth-manual` |
| T1 查找空档并定位无冲突活动 | copilot | 1 | 1 | 0 | 483 | `#/events?id=3` | `measured-auth-copilot` |
| T2 核对排期冲突并打开详情 | manual | 2 | 3 | 0 | 455 | `#/events?wallet=1` | `measured-auth-manual` |
| T2 核对排期冲突并打开详情 | copilot | 1 | 1 | 0 | 201 | `#/events?wallet=1&calendar=1` | `measured-auth-copilot` |
| T3 查看活动或复习资料要点 | manual | 1 | 2 | 0 | 301 | `#/knowledge` | `measured-auth-manual` |
| T3 查看活动或复习资料要点 | copilot | 1 | 1 | 0 | 199 | `#/knowledge?section=personal` | `measured-auth-copilot` |
| T4 预览变更影响并进入确认页 | manual | 2 | 2 | 0 | 608 | `#/notices` | `measured-auth-manual` |
| T4 预览变更影响并进入确认页 | copilot | 1 | 1 | 0 | 196 | `#/notices` | `measured-auth-copilot` |

汇总（4 任务合计，排除一次性登录准备耗时）：

| 指标 | manual 合计 | copilot 合计 | 降幅 |
|---|---:|---:|---:|
| 路由跳转（`navigations`） | 7 | 4 | **`42.9%`** |
| 点击/按键（`interactions`） | 12 | 4 | **`66.7%`** |
| 文本输入字符（`typedChars`） | 0 | 0 | `0%` |
| 端到端耗时（`durationMs`） | `1,984 ms` | `1,079 ms` | **`45.6%`** |

## 7. 实测发现的运维缺陷（待主分支修复）

本次基准严格遵守文件边界，未改动下列文件，仅如实登记复现结果：

1. **`stop-campus.ps1:48` 停止脚本崩溃**：`OrderedDictionary` 使用 `[int]` 类型 PID 作为键（`$targets[$pidVal]`）被 PowerShell 当成数组下标，抛出 `ArgumentOutOfRangeException`（exit `1`），导致服务无法由 `stop-campus.ps1` 停止。建议转为字符串键 `[string]$pidVal`。
2. **`local_run.py` 未同步根级 `index.html`**：`prepare_webapp_dir()` 只同步了 `src/main/webapp/ui-dist/`、`campus-world-v3.glb` 与 `twin-codecs/`，未同步 `src/main/webapp/index.html`。导致 `local-data/webapp-cache/index.html` 仍引用旧构建 `index-Cs9DQjQY.js`（HTTP `404`），访问 `/` 提示“页面暂时无法加载”，而 `/ui-dist/index.html` 正常引用 `index-BNNUqTIA.js`。
3. **`portable_accounts.py` 早退跳过空表**：`private-accounts.json` 已存在（2026-12-20）时直接 `return`，即使 `local-data/campus.mv.db` 的 `identities` 表实查为 `0 rows` 也不补种账号，造成 `s001` 等演示账号登录返回 `HTTP 401`。
4. **便携版未启用压缩与静态缓存**：Tomcat `Connector` 未开启 gzip 压缩；`campus-world-v3.glb` 与 `draco_decoder.wasm` 等静态资源响应头为 `Cache-Control: no-cache, no-store, max-age=0, must-revalidate`。

## 8. 竞赛诚信与口径边界

- 本文所有 HTTP 延迟、吞吐与静态资源加载耗时均为**Windows 单机便携版 Tomcat `10.1.34` + H2 回环实测**，**不代表**双节点 MySQL 主从、Redis/Redisson 分布式限流/锁、RabbitMQ、Neo4j、真实公网/校园网弱网或生产容量。
- `lab/measure.py` 未在便携版通过服务端 `gzip` 断言，表中明确区分了真实未压缩字节与客户端 gzip 等效字节。
- `path_cost_eval.cjs` 为自动化 Playwright DOM 路径与交互计数测试，**不是**真人用户实验，不能宣称为统计学显著的人效提升结论。
- 匿名测试场景启用 `profile=blind-review`，不包含任何真实高校、校区、城市名称或凭证信息。
