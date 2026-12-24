# 源码审计硬伤收口（第一批）

## 现象

按国赛代码评测和现场质询标准复查，当前实现仍存在可直接定位的问题：`CampusSecurity` 以 `anyRequest().permitAll()` 兜底，`/compat/*` 与 `/api/agent/chat/stream` 绕过框架鉴权；`BookingService.command()` 在数据库事务内同步调用 Java RMI；AI 服务默认写死 `web1` 且每次写请求新建 Redis 连接；`/internal/face-ready` 与 `/metrics` 缺少鉴权；流式问答先发出未校验 `delta` 再核验引用；引用核验只检查编号范围；安卓网络层所有方法与 65 秒读超时共用一把实例锁；前端防重提交仅按 Blob 大小去重。

## 修复

- `CampusSecurity` 改为默认 `authenticated()`，仅放行登录准备、健康与公开只读接口；过滤器先限流再对受保护路径返回 401，保证匿名探测不能绕过限流，也没有认证的代码路径无法进入业务控制器。
- `BookingService` 在事务外完成身份识别与资格校验，使用从只读数据源查询的 `Eligibility.eligible()`，不再在事务持锁期间访问 RMI。
- `ai-service/app.py` 的统一认证入口改为访问 `IDENTITY_URL` 默认 `http://identity:8080/api/auth/me`，应用标题改为中性名称；`/metrics` 与 `/internal/face-ready` 不再匿名暴露，内部探针与指标由 `CAMPUS_AI_INTERNAL_TOKEN` 通过恒定时间比较鉴权。预算限流回到 AI 服务现有的 Redis 连接池语义，不允许匿名访问 `/api/ai-budget` 污染预算桶。
- 流式问答不再逐块发送 `delta`，而是生成完毕后通过 `knowledge.verify_answer()` 检查引用编号范围、证据上下文词项重合、引用片段语义重合和索引版本，再一次性输出 `done`；失败只输出 `error`。非流式问答共用同一核验函数。
- 安卓 `Api` 请求方法去掉实例级 `synchronized`，仅刷新令牌时短时加锁，读超时上限降为 20 秒；前端防重键对 Blob 加入 MIME、大小与首 64 字节摘要。
- 复核建议一并收口：`CampusMap` 创建场景后立即同步当前路线与焦点；前端 `http.ts` 用刷新后的会话值校验显式认证头；`competition/blind-review/check.py` 默认只扫描中性文本材料，完整源码扫描需显式 `--all-text`。
- 最终复核闭环：保留 `/api/auth/login|register|refresh` 匿名入口，`/api/ai-budget` 需登录并受会话限流；报名身份识别连接改为 `try-with-resources` 归还；光柱标记 `userData.beam` 并保存 `beamHeight`，每帧脉动只作用于光柱且保留纵向高度，GLB 圆柱网格不再被误缩放。

## 验证与边界

- Maven 159 项通过（0 失败、1 条件跳过）；AI 服务 30 项通过，覆盖流式先核验后输出、伪造引用拒答与内部接口鉴权断言。
- `python -B lab/audit_contract338.py` 与 `node lab/map327.mjs` 覆盖匿名认证白名单、预算调用协议、连接归还与光柱脉动高度。
- `npm run typecheck` 与生产构建通过。
- 这是第一批架构收口。SQLite 全局写锁、分布式回收站 409、历史 JSP、96 类单包与 1,954 行 Chat.vue 等结构债务仍需独立批次处理；真实压测、真人试用与真机验收尚未完成。
