# 知行校园 · 唐岛湾校区课程提交版

**协作开发请先读 [团队交接手册](docs/HANDOVER.md)** · [批次记录](CHANGELOG.md) · [跨端计划验收](docs/PLAN176.md) · [地图核查](docs/MAP176.md) · [Android 0.4](android/README.md)

匿名评审或竞赛演示时使用 [匿名评审展示版](README.blind-review.md)，并在页面地址追加 `?profile=blind-review`；该模式只替换展示名称，不修改数据库、账号、权限或 AI 服务。

学生、社团、校方、签到、大屏使用同一个网关。系统管理员 operations 和审计员 reviewer 从账户工作台进入。教学账号独立于学校统一认证。HTML、脚本、图表与二维码依赖均随 WAR 部署；浏览器摄像头需要 localhost 或受信 HTTPS 和用户许可。

## 在 Windows 打开便携演示
不需要 Docker。最简单的方式是双击仓库根目录的 `start-campus.cmd`。也可以运行：
```powershell
powershell -ExecutionPolicy Bypass -File .\start-campus.ps1
```

脚本会复用健康服务，必要时自动构建前端和 WAR，准备便携 Tomcat/H2，并打开登录页。基础运行需要 Python 3、JDK 17，首次源码构建还需要 Node.js/npm。已有 WAR 时可使用 `-SkipBuild`。

也可以使用旧的前台便携模式：
```powershell
.\start-demo.ps1 -Java java -Port 18088 -DataDirectory .\demo-data
```
首次下载并校验 Tomcat 10.1.34、H2 2.3.232。可用 -TomcatHome 和 -H2Jar 指向已有安装。访问 http://127.0.0.1:18088 ，账号与该库的独立随机密码在 demo-data/private-accounts.json。停止用 Ctrl+C；复位时换用新的空 DataDirectory，并保留旧目录备查。便携模式启动专属回环 H2 服务，Tomcat 和独立 RMI JVM 连接同一数据库；分布式模式另接队列、缓存、图数据库、读库与第二个 Tomcat。

## 源码构建
使用 JDK 17、Maven 3.9、Node 22 及 npm。运行 npm ci、npm run build、mvn -B package。输出 target/ROOT.war。组件版本在 pom.xml 和 package-lock.json。浏览器使用 Vue 3.5.13、ECharts 5.5.1、jsQR 和 qrcode。

## Linux 容器部署
需要 Docker Engine、Compose v2、Python 3、镜像及包仓库访问。进入项目目录：
```sh
sh lab/deploy.sh up
sh lab/deploy.sh status
```
固定项目名 zhixing_campus，只映射回环 18880；可在启动前设置 CAMPUS_GATEWAY_PORT。脚本生成私有 .private/compose.env，初始化主从复制与演示数据，执行真实 HTTP 回归，输出 acceptance.json。首次构建需要下载镜像。sh lab/deploy.sh stop 只停止本项目；再次 up 复用数据卷和相同的密钥文件。故障查看 sh lab/deploy.sh logs。若遇端口冲突，先换本项目入口端口。正式访问须另配受信 TLS 反向代理。Linux 实验机已用包内编译好的 WAR 构建运行镜像并通过容器业务回归；现场使用同标签镜像代理和专属资源限制。完整源码多阶段 Dockerfile 保留。云端部署未验收。
 
## 数据、恢复和迁移
初装运行 init.sql；已有本项目库先备份，按版本依次执行 lab/change-schema.sql 和 lab/20261129-identity.sql（使用具有 DDL 权限的数据库维护账号）。使用同一原始私有凭证文件。共享环境请使用项目专属库和 Neo4j 实例。活动状态、座位、递补邀请和签到以主库事务为准。目录历史走从库，MySQL 异步复制有延迟。数据集固定种子决定参与关系，票码和口令独立随机。可固定 --anchor（Unix 秒）重演同一日期。初次演示使用 demo，校园规模可用：
```sh
python3 lab/seed_campus.py --mysql "$PWD/lab/compose-mysql.sh" --port 3306 --dataset showcase --profile campus --private .private/accounts.json --report showcase.json
```
用 --profile load 与 --students、--clubs、--events、--entries、--workers、--seed 调整规模及生成并行度；--waitlist-depth、--crowded-every、--checkin-every、--seat-buffer 控制候补深度、拥挤活动比例、历史签到比例和富余席位。负载测试支持 --concurrency 和 --seconds。已有同名数据集返回原始计数。重建专属数据须先确认 dataset 名，使用相同参数添加 --clean，再去掉 --clean 重新生成；公开演示场次与用户录入的活动单独保留。清理后由校方重新同步图谱。数据库恢复须配套保留主库备份与部署凭证，从库可从主库重新初始化。

## 分布式原生实验与验证
本轮实测 Nginx 1.28.0 → 两个 Tomcat 10.1.34，MySQL 8.0.44 主从、RabbitMQ 4.1.1、Memcached、Neo4j Community 2026.08.1、独立 RMI。Windows 实验网关 18080、应用 18081 和 18082。原生启动器 lab/start-service.ps1 包含各依赖的参数；配置 CAMPUS_DB_PASSWORD、CAMPUS_REPL_PASSWORD、CAMPUS_MQ_PASSWORD、CAMPUS_GRAPH_PASSWORD。集成测试账号读取同一库初始化生成的私有 JSON：
```powershell
$env:CAMPUS_TEST_CREDENTIALS=(Resolve-Path .\demo-data\private-accounts.json).Path
python verify.py --base http://127.0.0.1:18088 --report portable.json
```
分布式版换成分布式库对应凭证和网关端口。verify.py 用 QA-UUID 独立场次并定向清理，故障会返回非零。原生拓扑专项：
```powershell
python lab/identity_test.py identity.json
python lab/cache_test.py cache.json
python lab/network.py network.json
node lab/governance_browser.cjs reports
node lab/scene_endurance.cjs reports/endurance.json
python lab/measure.py performance.json
```
浏览器需要已安装 Chrome 和 npm ci 的 playwright-core；CHROME_PATH 可指定可执行文件。先创建 reports 目录。身份日志扫描另设 CAMPUS_TEST_LOGS，用系统路径分隔符列出实际应用日志。desktop/run.ps1 -Jdk <JDK目录> -Base http://127.0.0.1:18080 运行 JavaFX 桌面，首次下载 OpenJFX 17.0.12。

## 账号、隐私与操作规则
s001/s002/s003 学生；s999 资格不符；club、club2 管理各自社团；gate、gate2 操作授权活动；admin 校方业务审批；operations 账号与授权；reviewer 只读审计。注册获得基础学生身份；保存一次性恢复码。密码带盐 PBKDF2，服务端保存会话摘要。冻结、改密、撤权和全设备退出均撤销会话。默认现场名单仅含学生标识和报名状态；导出复盘汇总只含状态和人数，school-review 校方汇总额外校验校方角色并记录用途；大屏只收聚合数据。注销关闭会话、处理有效名额，保留去标识化签到事实。安全审计限制系统管理员与审计员读取，可按动作和游标查询。数据库维护员仍具有管理权限。保留期限由部署方确定，可用 lab/audit_retention.py 预览和执行到期清理。
 
候补按入队次序；取消后重新报名排到队尾。活动可选自动确认或限时预留，预留计入容量；过期释放后再递补。改场后原票保留，实际签到地点单独记录。学生确认通知后才计入确认率。双实例各自订阅队列，客户端重连取完整快照。场馆示意几何、来源与稳定场馆 ID 在 assets/tangdao.json（位于 src/main/webapp），可新增场馆与匹配点位。Agent 通过 lab/campus_mcp.py 的 stdio 提供场馆比较、换场预览、提交及提醒，调用受同一后台权限约束。连接参数 CAMPUS_BASE、CAMPUS_USER、CAMPUS_PASSWORD 由运行环境注入，最终批准由校方执行。

## 复现低内存实验机部署

Linux 源码构建使用 compose.yaml。要复现本次从 WAR 构建镜像的路径，先确认 target/ROOT.war 的 SHA-256 与报告一致，再在项目目录执行：

```sh
export COMPOSE_FILE=compose.yaml:compose.runtime.yaml
# 网络可以直接访问官方镜像时，省略下一行
export CAMPUS_IMAGE_PREFIX=docker.m.daocloud.io/library/
sh lab/deploy.sh up
```

本次 VMware 只发布访客回环 18880。若在 Windows 本机访问访客版本，可用已有合法 SSH 身份转发本机一个空闲端口到访客 127.0.0.1:18880。本机原生版另用 18080。容器网络与卷由 zhixing_campus 独立管理。新卷使用稳定的从库主机名 campus-replica；已有实验卷必须沿用首次生成 relay log 的主机名，必要时设置 CAMPUS_REPLICA_HOSTNAME。先核实两条复制线程与 Last_IO_Errno、Last_SQL_Errno，保留原卷和备份。超长复制口令应仅更新本项目的复制账户及私有文件。源码包和镜像构建上下文均排除运行凭证。
### Linux 首次部署与中断恢复

在解压目录运行 `sh lab/deploy.sh up`。脚本恢复两个辅助脚本的执行权限，检查 Compose 实际采用的复制口令，再启动服务。网关返回包含运行模式和活动列表的 JSON 后才进入演示数据初始化与业务验收。以当次生成的 acceptance.json 判定结果。

若发现已有项目卷但缺少环境文件，先恢复与该卷配套的 .private/compose.env。从库已有 campus 库、复制通道为空时，脚本会在导入前停止。保留原卷，核对主从备份、GTID 和复制源，再选定恢复点。有通道时复用原数据；复制线程异常时检查线程状态和两项 Errno。不要用删除卷或重新导入数据来跳过检查。

### 校园实景与测试场景
首页提供登录、学生注册、恢复密码及访客大屏。校区照片与两座图书馆实景来自中国石油大学新闻网（转载半岛网），原始图注见 https://news.upc.edu.cn/info/1445/119641.htm 。访客总览使用校方发布的 4961 × 3508 校区导览原图，标记六处场馆；点击标记可筛选场次、打开详情。原图来源 https://upce.upc.edu.cn/2018/0404/c8300a143081/pagem.htm 。
在初始化测试账户后，使用 MySQL 客户端选择 campus 库执行 lab/venue-showcase.sql；Linux 部署脚本已包含该步骤。该样本提供 s001 待确认邀请、s002 已报名、s003 候补。邀请有截止时间，重复导入保留用户已经操作的状态。演示库同时包含草稿、待审、驳回、发布、取消和结束场次，以及已入场记录。

Windows 本机可双击 `lab/venue-smoke.cmd` 一键验收换场流程。脚本会检查服务端口和私有账号文件，自动完成社团申请、管理员批准、学生确认新地点，并将截图写入时间戳目录。也可在 PowerShell 中使用 `lab/venue-smoke.ps1 -CampusUrl http://127.0.0.1:18880` 指定 Docker 入口。脚本只创建带 `QA-` 前缀的临时场次，结束后自动清理。

没有 Docker 时，可双击 `lab/face-local-server.cmd` 打开前端验收模式，然后访问 `http://127.0.0.1:18089`。该模式只验证登录页“刷脸登录”入口、未登记提示和账号登录回退，不接受照片、不创建会话，也不代表真实人脸识别成功。真实刷脸仍需 Docker 分布式服务。
本次页面更新后的 WAR SHA-256 为 `1aa43a451c46a615c9e8c9f6f9f5a64cca7887d8a100ab1d8cfcf28e8ad61a33`。以往 VMware 验收记录对应上一版 WAR。

三维校园按校方导览图上的六处标记绘制建筑体块。可切换高清平面图，两种视图共用场馆和场次统计。场馆地址支持直接打开及前进后退。校园助手在浏览器内解析场馆、日期、名额、候补和标题条件，从当前公开场次中检索，不需要外部模型或密钥。

发布者可在自己的活动卡片上传或更换图片，学生与访客看到同一张已发布封面。活动插画为项目按主题绘制的演示海报；摄影展、观测夜、湿地活动的主题照片沿用 assets/credits.html 标注的来源。管理员及活动负责人可在卡片打开在线名单与复盘，按账号查询、分页查看、分析容量及到场。助手只读取本场授权数据，不调用外部模型。


本轮本机模型、办事指南、网关策略、图索引及复制恢复操作见 lab/third-release.md。

## AI 微服务与容器验收

AI 部署、模型路径、接口约定和测试入口见 [LLMOps 运行说明](ops/LLMOps.md)。
