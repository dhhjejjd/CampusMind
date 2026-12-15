# 知行校园后端部署与验收

应用以 Spring Boot 3.3.13 WAR 运行在 JDK 17 与外部 Tomcat 10.1 上。构建产物为 target/ROOT.war。现有页面调用的数组、字段、二进制文件与路径保持原有协议。新增业务 JSON 使用 Result<T>。AI 上游响应与文件流保持原有媒体类型和状态码。

## 应用与数据

入口为 CampusApplication。CampusController 接管原 API 分派及 JSP 兼容地址；后者通过服务端转发进入 MVC。CatalogController、BoardMetrics 和 BookingController 分别处理历史列表、看板排行与报名事务。Actuator 由应用私网暴露，Nginx 屏蔽外部 /actuator，Prometheus 分别抓取两节点。Log4j2 JSON 的 campus.http 事件携带 traceId、uid 和 costMs。

MyBatis-Plus 的公开历史和排行查询经 @DS("slave") 读取副本。现场统计快照、当前票态、身份及授权核验、需要审计的导出和写事务走主库。/api/history 和 /board-metrics.jsp 返回 X-Read-Source。原有复杂事务仍包含直接使用 Hikari 连接的 JDBC 实现，PhaseService 使用 Spring 事务与 JdbcTemplate。数据库版本号和已发布状态共同决定详情缓存键；缺失结果单独缓存 2 秒，刷新时删除负缓存。报名命令在事务内写票据、审计和 outbox。Redis 锁用于生产节点的报名、确认、取消及助手报名入口，数据库的场次行锁、唯一键与状态条件更新仍约束所有写入者。

生产登录令牌使用 HS256，并在 Redis 保存会话绑定；每次认证还检查数据库中的有效期、账号状态和临时角色。注销、冻结、撤权、改密按数据库现态生效。升级前已签发的旧会话沿用既有摘要和有效期。本地 H2 演示将签名密钥持久保存在独立演示数据库，无需 Redis。operations、reviewer 分别是 system、auditor 的账号名称，公开大屏是匿名访问场景。部署前应核对目标库历史角色和授权数据。

## 部署

1. 备份数据库、环境文件和运行中的 WAR。新项目使用 lab/create_env.py 生成每个部署专用的随机密钥。两台 Web 必须加载同一 CAMPUS_JWT_KEY（32 个随机字节的十六进制编码）。lab/deploy.sh 为已有的私有配置文件补充缺失的签名密钥。
2. 已有数据库仅需执行幂等增量 lab/spring-phase2.sql，并确认 lab/preparation.sql、lab/minutes.sql、lab/shifts.sql、lab/attendance.sql 已执行。新库通过 init.sql 建表。先在主库实施迁移并确认副本已追平。保留原有活动、票据、会话与授权表。
3. 执行 npm ci、npm run build 和 mvn -B package。通过现有容器部署流程发布，启用 ai、ops profiles 运行 AI 服务与监控。经反向代理提供 TLS。切换期间避免新节点向仍只认旧格式的节点签发新会话；推荐使用独立部署验收，验证后统一切换流量。
4. RabbitMQ 每个节点使用固定 hostname 和独立持久队列，消息 ID 来自已提交 outbox。确认发布后标记已发送；消费记录使用 subscriber、message_id 复合主键。拒收的消息到节点专属延迟队列，5 秒后返回原队列。达到五次死信重试后确认转入专属 dead 队列。WebSocket 广播是刷新提示，客户端重连仍须取最新快照。
5. 检查私网 /actuator/health 与 /actuator/prometheus、两个实例各自的 Hikari 连接指标、RabbitMQ 消费进度与 dead 队列。使用 mvn -Pstack-it verify 在独立 Compose 项目验证 MySQL 主从及真实跨节点写入。

## 新增接口

| 操作 | HTTP 入口与数据 | 许可与效果 |
|---|---|---|
| 组队 | POST /api/v2/events/{event}/teams，提交 name、capacity；POST /teams/{id}/join、leave、finalize（同一场次前缀） | 已确认或签到学生参与，每人在同场只能加入一队。草拟队伍可有一人，队长确认成队时须有 2–6 人 |
| 联合排期 | PUT /api/v2/events/{event}/schedule，提交 venue、starts、ends、revision、resources；每项含 kind 和 key | device 表示设备，duty 表示岗位人员标识。与场地统一按左闭右开时段校验，陈旧版本返回 409；已发布活动换场继续走既有审批 |
| 现场互动 | POST /api/v2/events/{event}/polls，提交 prompt、kind、choices；PUT /polls/{id}/answer 提交 values | multi 多选、rank 完整排序、open 单条回答；主持人可 pin、unpin 或 merge?target={id}。归并保留原答卷，合计按答卷计算 |
| 场次工作视图 | GET /api/v2/events/{event} | 主持人与合格参与者可查看队伍规模、联合排期和互动统计 |
| 导出 | GET /api/v2/events/{event}/exports/plan.docx 或 review.xlsx | 本场社团或获授权校方查看策划与纪要、报名签到明细与公式汇总；记录导出审计 |
| 人脸注册与管理 | POST /api/face/register，原始图片，X-Consent 为 face-enrollment-v1；GET 或 DELETE /api/face/manage | 从当前登录账号确定本人身份 |
| 人脸登录 | POST /api/face/login，原始图片、X-Campus-User、X-Campus-Password | 密码通过后由 Redis 建立 30 秒一次性核验授权；AI 判定匹配后重新检查账号、签发会话。仅通过 TLS 调用，代理与 APM 须排除敏感头及请求体 |
| 私有文档 | PUT /api/knowledge/{scope}/{uuid}?format=pdf，原始文件；GET 查索引状态，GET 加 download=true 下载，DELETE 删除 | owner 来自当前登录主体；同一 owner、scope、文档 ID 管理版本。AI 服务既有持久 outbox 负责异步发布索引变更 |
| 知识问答 | POST /api/ai/chat，提交 scope、question、mode；GET /api/ai/graph?scope=...&q=... | 支持 rag、hybrid 和图检索；graphrag 映射至 local，也可显式选择 global。后端转发当前令牌，AI 服务独立复核身份 |

## 复核

使用 lab/run_spring_checks.py，在隔离目录启动两台真实 Tomcat、一个 H2 TCP 数据库和独立 RMI 进程。脚本需要 requests 与 psutil，参数为 --tomcat、--h2，可用 --java 指定 JDK 17。测试不需要在用户已有数据库导入演示账号。源文件 lab/spring_smoke.py 包含逐项断言；证据在 ops/evidence/spring-backend.json。

本机验证覆盖正常双节点业务链路、角色与真实文件内容。MySQL 8.4 副本延迟、生产 Redis 锁故障恢复、RabbitMQ 确认与死信重投、真人活体登录和模型生成质量需要在带真实依赖的隔离部署上验收。业务增量目前提供 HTTP 接口，现有前端继续使用原入口。