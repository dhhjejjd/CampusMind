# 审计硬化与回归

## 现象

报名资格 RMI 调用原先位于数据库事务内。鉴权在每个请求中重复查询主库，Redis 限流需要多次往返，客户端还能通过最左端 `X-Forwarded-For` 伪造来源。Spring Security 仅保护少数路径，其余 API 由 `permitAll` 放行。

AI 服务每次写请求新建 Redis 连接，流式回答在校验引用前就把模型增量发给用户，分布式模式下回收站接口直接返回 409。Android 网络方法共用实例级同步锁，慢请求会阻塞其他接口。前端上传去重仅使用字节数，两个同大小文件会被误判为重复提交。

## 修复

- 报名资格检查移到数据库事务外，只有资格通过后才进入短事务。请求内缓存已验证身份，并在认证头或授权头变化时失效；GET 鉴权优先读副本，失败后回主库。分布式限流改为单次毫秒级连续补充令牌桶（`HMGET`/`HMSET` + `PEXPIRE`）Lua 原子操作，既省去多次 Redis 往返，又消除固定时间窗交界处的 2 倍突刺。
- Spring Security 对 `/api/**`、`/compat/**` 与旧 JSP 默认认证，只保留密码/人脸/通行密钥登录引导、公开目录和只读投影的显式匿名入口；通行密钥注册、移除与会话管理仍需登录。可信代理按配置项或 IPv4 CIDR 判断，客户端地址从右向左跳过可信跳点；Compose 默认只信任专用网关网段 `172.30.0.0/24`，CI 可覆盖为运行级独立网段，Nginx 覆盖写入真实来源头。
- AI 身份校验默认首跳对齐容器拓扑 `http://gateway/api/auth/me` 并支持多节点有序故障转移，Redis 客户端在应用生命周期内复用并关闭。SQLite 启用 WAL、忙等待和审计微批处理。内部指标与刷脸探测要求可选内部令牌或私有网络来源，Java 调用端转发同一可选令牌。
- 流式回答采用分句/子句增量门控校验（`verify_streaming_segment`）：每生成完一个完整分句立即核对清单版本、引用编号范围、拒答一致性及非停用词证据接地覆盖率（长句要求至少 2 个独立实词词元且覆盖率 ≥ 20%），校验通过即实时流式推送该分句增量以保留真实首句延迟（TTFT），全文结束时再经 `verify_answer` 终审；一旦发现越界引用或失真幻觉则当场阻断并通知前端撤回，绝不将未校验分句发给用户。
- 分布式回收站与恢复不再固定返回 409。GraphRAG 增加结构化 JSON 容错、实体归一化和中文二元组排序。Action Card 增加否定词与结构化工具约束。
- Android 使用非公平读写锁。普通网络请求共享读锁并并行执行；凭证轮换仅在无在途请求时立即取得写锁并完成替换，有长请求时推迟到下一个请求空档，避免旧令牌被撤销后仍被新请求取走，也不让后续请求排队等待长 AI 响应。不同端点使用独立超时。前端 Blob 与 FormData 去重使用对象身份标签，不再按字节数碰撞。

## 验证

- `mvnw.cmd -B -Dtest=ArchitectureHardening344Test test`：6 项通过，覆盖事务外资格检查、请求内鉴权缓存、单次 Redis 限流脚本、代理 CIDR 与客户端 IP 解析、Action Card 结构化约束和密钥目录迁移。
- `python -B -m unittest test_hardening344 test_ui_stream test_knowledge_citations`：17 项通过，覆盖连接复用、身份故障转移、内部接口守卫、分布式回收站、SQLite 并发设置、引用接地、流式失败零正文泄露、分片重放和 GraphRAG 解析排序。
- `python -B -m unittest test_core`：13 项通过，复核既有加密、清单、文档定位与 AI 运行时行为。
- `node ui/tests/httpDedup344.cjs`：两个字节数相同的不同 Blob/FormData 可并发上传，同一对象和重复 JSON 仍被去重。
- `node lab/passkey-flow.cjs`：在双节点验收中用 Chrome 虚拟认证器完成通行密钥绑定、无密码登录、重放拒绝、解绑与撤销后拒绝；匿名引导仅开放 `start` 与 `assertion`。
- `python -B lab/help192.py`：完整 API 与浏览器验收通过；未登录的旧 servlet 契约仍返回单字段错误正文，个人计划的 `Vary` 按响应头字段集合校验并保留 `Authorization` 隔离。
- `lab/workspace-ui.cjs`：大屏快照接口失败后保持 `实时连接`，移除故障注入后由客户端退避重试自动恢复，不依赖再次发布或 30 秒轮询。
- `python -B lab/audit344.py`：跨 Java、Python、Android、Nginx、Compose 与前端核对事务顺序、默认认证、专用网关网段、内部令牌、校验后输出、读写锁和上传对象标签，并已接入常规 CI。
- `npm run build`：类型检查与前端生产构建通过。`python -B lab/check_fixes.py`：纠错索引、实现和 CI 入口一致。

## 边界

这些结果来自本地单元测试、测试替身和构建检查。未运行本机没有安装的 Docker 引擎，因此 Nginx 与 Compose 的代理头、CIDR 和内部令牌配置只完成静态核对，仍需在真实部署中验收。未接入真实云模型、分布式数据库故障注入或 Android 真机，不能据此宣称生产容量、模型语义忠实度或所有旧接口的权限已经实测。GraphRAG 仍使用轻量检索，Action Card 仍保留规则约束，不能写成完整语义模型。
