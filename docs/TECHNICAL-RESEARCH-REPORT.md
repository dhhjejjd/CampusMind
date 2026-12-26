# CampusMind 技术研究报告

> **参赛赛题**：第二十届全国大学生软件创新大赛 · 赛题 2「AI 融入日常」
> **技术栈基线**：Spring Boot `3.3.13` (Java 17/21) · FastAPI (Python 3.11+) · Vue 3 + TypeScript + Three.js (`Draco`) · Android 原生客户端 (Java)

---

## 1. 核心技术问题定义

将生成式 AI 引入高并发、强一致性、重隐私的校园日常业务时，面临四个典型的工程与算法矛盾：
1. **非确定性大模型与确定性时空约束的矛盾**：大模型擅长非结构化语义槽位提取，但在区间包含、多场馆步行转场折算与保留锁定行程的组合优化上极易产生逻辑违例。
2. **流式首字延迟（TTFT）与引用防幻觉闭锁的矛盾**：逐 token 直推会导致越界引用与编造事实先一步暴露给用户；全文生成后再校验又会使流式接口退化为高延迟整包响应。
3. **高并发事务隔离与跨服务调用的矛盾**：报名抢票期间若在数据库事务内执行外部 RPC/RMI 资格核验，或每次请求执行多轮 Redis 限流与主库鉴权，极易耗尽主库连接池并在时间窗边界产生流量突刺。
4. **精细 3D 数字孪生与轻量化 Web 交付的矛盾**：高精度全校建筑与地形网格原始体积近 `30 MB`，在校园弱网或集显笔记本上易造成首屏卡死与显存泄漏。

本报告详细阐述 CampusMind 针对上述四大矛盾的技术方案、数学/算法模型及消融验证边界。

---

## 2. 确定性时空行程求解与局部重排算法

### 2.1 多约束步行路网 A* 与无障碍折算（`ui/src/geo.ts`、`transfers.ts`）

设校园步行路网为带权无向图 $G = (V, E)$，每条边 $e = (u, v) \in E$ 带有欧氏距离权重 $w(e)$ 与通行类别 $\text{kind}(e) \in \{\text{road}, \text{footway}, \text{steps}\}$。
- 当用户开启无障碍避台阶（`avoidSteps = true`）或模拟施工封路（`blockedRoad`）时，求解器动态剪除满足 $\text{kind}(e) = \text{steps}$ 或 $e = e_{\text{blocked}}$ 的边集，得到子图 $G'$；
- 在 $G'$ 上预计算业务场馆对之间的最短步行距离 $d_{G'}(p_i, p_j)$，若两点不连通则标记 `disconnected = true` 并禁止拼接连续跨馆行程；
- 两场相邻活动 $A_i, A_j$（$t_{\text{end}}(A_i) \le t_{\text{start}}(A_j)$）的可行衔接判据为：

$$
t_{\text{start}}(A_j) - t_{\text{end}}(A_i) \ge \left\lceil \frac{d_{G'}\!\left(\text{place}(A_i), \text{place}(A_j)\right)}{v_{\text{walk}}} \right\rceil + 60 \cdot \Delta_{\text{gap}}
$$

其中默认步行速度 $v_{\text{walk}} = 1.2\text{ m/s}$，$\Delta_{\text{gap}} \in \{0, 10, 15, 20, 30, 60\}$（分钟）为用户可调转场缓冲；跨日且间隔 $\ge 4$ 小时的场次按重新出发处理，不计跨夜步行惩罚。

### 2.2 三策略组合搜索与局部补丁保留（`agentJourney.ts`、`planPatch.ts`）

- **固定锚点保护**：已报名（`booked`）、已签到（`in`）、有效候补预留（`offered` 且未过期）、本人执勤排班（`Duty`）及本机导入日历忙碌块（`CalendarSlot`）统一建模为不可移动的固定区间集合 $\mathcal{F}$，求解器绝不自动退票或覆盖固定锚点。
- **多目标字典序评分**：支持三种显式策略切换：
  1. `interest`（兴趣优先）：最大化保留原计划场次数 $\to$ 偏好主题命中数 $\to$ 新增有效场次数；
  2. `walk`（少走路）：同等场次数下最小化累计跨馆步行耗时 $\sum \tau_{\text{walk}}$；
  3. `margin`（转场从容）：最小化净余量不足 5 分钟的紧迫转场次数。
- **穷举基准核对与微基准实测**：在 `lab/bench179.cjs` 中，索引剪枝求解器与暴力穷举参考扫描在 **96 组 Top-3 方案**与 **300 组三策略+封路/延时重算场景**上结果 **100% 一致**；候选规模 $n=100, 500, 1000$ 时中位求解耗时分别为 **`1.4 ms`、`9.7 ms`、`24.1 ms`**。

---

## 3. 分句增量证据接地流式 RAG 与容错 GraphRAG

### 3.1 分句闭合门控流式校验（`ai-service/app.py`、`knowledge.py`）

为同时保障流式交互首句响应速度与引用真实性，服务端维护全文累加器 `text` 与当前未下发分句缓冲区 `pending_text` / `pending_deltas`：

```mermaid
sequenceDiagram
  participant LLM as 生成模型流 (generate_stream)
  participant Gate as 分句门控器 (verify_streaming_segment)
  participant Store as 知识清单版本 (store.ready)
  participant UI as 前端流式渲染器

  loop 每个增量 token (delta)
    LLM->>Gate: 追加 delta 至 pending_text
    Gate->>Store: 核对 manifest 版本未并发变更
    Gate->>Gate: 检查已闭合 [n] 均属于合法源集合 {1..k}
    alt 检测到分句闭合且无未闭合 '['
      Gate->>Gate: 提取非停用词二元/英文实词词元，计算与所引片段重合率
      alt 实词接地通过 (长句 >=2 实词且覆盖率 >=20%) 或短句诚实拒答
        Gate->>UI: 立即逐帧 flush pending_deltas (低 TTFT)
      else 越界引用或失真幻觉
        Gate->>UI: 终止生成并发送 error(retract=true)
      end
    end
  end
  Gate->>Gate: 全文终审 verify_answer(text, sources)
  Gate->>UI: 发送 done(answer, referenced_sources)
```

- **反绕过词法接地规则**：使用 `_STOP_PHRASE_RE` 剥离礼貌用语及高频泛化领域空词（如`活动|校园|地点|时间|学生|系统|根据|资料`），对每个包含 $\ge 5$ 个实词词元的事实分句，强制要求与该句显式引用的 `[ref]` 原文池至少重合 $\max(2, \lceil 0.20 \times |T_{\text{clause}}| \rceil)$ 个独立实词词元；从而彻底封堵“胡编一段事实后随便贴个 `[1]` 或只碰巧重合 1 个双字词即蒙混过关”的漏洞。
- **反拒答夹带规则**：若回答匹配拒答正则 `ABSTAIN_RE`，但同时夹带未引用的长句事实声明（超过 2 句或 $>90$ 字符），校验器一律判定为非法无引用断言并拒绝放行。

### 3.2 容错实体归一化与 IDF+二元组 GraphRAG（`ai-service/graph_rag.py`）

1. **结构化三元组容错解析（`parse_triples`）**：兼容 Markdown 代码围栏、前后解释噪声与尾随逗号，利用 `JSONDecoder.raw_decode` 扫描平衡列表结构，避免裸 `json.loads` 因模型格式抖动整体崩溃。
2. **实体规范化（`normalize_entity` / `entity_key`）**：基于 NFKC 全角半角折叠、中英文书名号/引号剥离与空白归一建立规范键，并在 Neo4j 单事务内完成节点关系更新与 `greedy_modularity_communities` 社区摘要计算。
3. **中文二元组 + IDF 加权检索排序**：`rank_edges` 与 `rank_communities` 同时融合完整词命中与连续中文字符二元组（Bigram）逆文档频率（$\text{IDF}(t) = \ln\frac{N+1}{\text{df}(t)+1} + 1$），显著改善中文复合词（如“东区教学楼实验室” vs “北楼学堂”）的排序区分度。

---

## 4. 高并发事务解耦、连续令牌桶限流与跨栈安全

### 4.1 事务外资格核验与读写分离鉴权缓存

- **短事务边界（`BookingController.java`）**：将身份解析与外部资格检查完全移出 `TransactionTemplate`（`READ_COMMITTED`）；仅当用户身份与报名资格均通过后才获取主库连接执行短事务席位扣减，外部节点超时或资格不符时实现**零主库事务锁占用**。
- **请求级身份缓存与读副本分流（`Identity.java`、`CampusSecurity.java`）**：`Identity.identify` 在 `HttpServletRequest` 属性中按 `(Authorization, X-Campus-Grant)` 指纹缓存已验证会话，消除同一请求在过滤器与业务层之间的重复查库；`GET/HEAD` 请求优先走只读副本连接池（`Api.replicaDb()`），副本异常时平滑回退主库。

### 4.2 单次 Lua 毫秒级连续补充令牌桶与右起 CIDR 防伪

- **消除 2 倍边界突刺**：`CampusSecurity.RATE_LIMIT_LUA` 在单次 Redis `EVAL` 原子调用中通过 `HMGET`/`HMSET` 维护桶内浮点令牌数 $t$ 与上次更新毫秒戳 $ts$：

$$
t' = \min\!\left(C,\; t + \frac{\max(0, \text{now} - ts)}{W_{\text{ms}}} \cdot C\right)
$$

当 $t' \ge 1$ 时扣减 1 枚令牌并刷新 `PEXPIRE`，既保持 **1 次 Redis RTT**（相比早期 `RRateLimiter` 减少 2 次网络往返），又彻底消除固定分钟计数器在 `59.9s` 与 `60.1s` 交界处的 $2C$ 突发漏洞。
- **右起可信代理链解析（`ApiFilter.clientIp`）**：当直连 `remoteAddr` 不属于配置的可信代理 IPv4 CIDR 时，直接忽略一切 `X-Forwarded-For` 与 `X-Real-IP`；仅在直连跳点可信时，从右向左逐跳剥离可信代理地址，取首个非可信公网地址作为限流键，根除最左端伪造绕过。

### 4.3 零裸照生物特征保护与 Android 读写锁并发

- **ECDSA 设备绑定 + 活体 + AES-256-GCM**：人脸特征向量使用由主密钥及 `(subject, credential_ref)` 派生的上下文关联数据（AAD）经 AES-256-GCM 加密落盘；刷脸票据采用单次有效绑定签名，用户改密或撤销设备后旧向量与签名立即失效。
- **Android 非公平读写锁（`android/src/Api.java`）**：将早期实例级全局 `synchronized` 升级为 `ReentrantReadWriteLock(false)`——常规业务查询与长耗时 AI 对话共享读锁并行发送（按端点分级设置连接/读取超时），令牌续期旋转仅在 `writeLock().tryLock()` 空闲窗口原子替换，彻底消除慢请求阻塞全 App 的问题。

---

## 5. Draco 3D 数字孪生轻量化渲染管线

- **几何压缩**：通过 Blender 5.3 Draco 网格编码将 `campus-world-v3.glb` 从 `28,646,004 B`（`27.32 MiB`）压缩至 **`2,400,888 B`（`2.29 MiB`，缩减 `91.6%`）**，配套同源托管 `draco_decoder.wasm`（`192 KB`），无需访问外部 CDN。
- **合批与视距自适应**：程序化回退层的树木采用 `InstancedMesh` 批量绘制，道路按主干道/步道合并为 2 次 Draw Call；悬浮场馆精灵标签与热度光柱按相机欧氏距离动态夹紧缩放比例与透明度，配合 `IntersectionObserver`、`visibilitychange` 后台停帧与 `dispose()` 全资源释放，保障集显设备流畅运行。

---

## 6. 算法局限与待验证边界

1. **词法接地与向量语义召回的边界**：当前 `knowledge.py` 的分句接地检查基于去停用词实词词元重合率，能有效拦截无依据胡编，但对完全使用同义改写且不含原文词元的抽象概括可能产生保守拒答；`graph_rag.py` 在便携模式下尚未启用稠密语义嵌入消歧。
2. **真实云模型与多机负载待实测**：30 题 RAG/GraphRAG 盲测集与 100 题分流评测集（当前合成规则+模型融合基线为 62% 正确 / 13% 误派，尚未跨过严格放行线）须在挂载目标云端大模型与双节点 Docker 集群后开展正式消融实验。
