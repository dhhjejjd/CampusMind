# CampusMind 团队交接手册

本页供内部开发与复核使用。命令从项目根执行，除容器段外按 Windows PowerShell 编写。第一天先完成离线复现，再启动独立测试环境。无须获取真实用户数据、云端密钥或生产访问权。

## 1　先确定手中的版本

|批次|可以据此复核什么|不能据此下的结论|
|---|---|---|
|[173](../competition/HANDOFF.md)|Web 173-cloud、Android 0.2、行程组合与失效重排、匿名离线页。最初归档由留存材料重建|不能据归档时间证明早期研发史、成员分工或原创资格|
|[174](../android/Acceptance174.md)|沿用 Web 173-cloud，Android 0.3，versionCode 3。临时 H2 双 Tomcat 验证了部分动态票与候补，资料库只在第一节点联调|没有证明实体摄像头、系统通知、真实投屏或生产 MySQL 双机可用|
|[175](AGENT175.md)|Web 175-cloud、Android 0.3。学生小知接入时空规划，构建时生成版本清单。新同学先看 [增量记录](../CHANGELOG.md)，再复跑对应验收|前批 PASS 不自动转为本批结果。未签发的标签、未跑过的 CI、未交接的硬件均不计通过|
|[176](PLAN176.md)|Web 176-cloud、Android 0.4。已保存计划跨端接续，首页风险提示、小知重排和覆盖确认，平面和 3D 地图同步[校区核查](MAP176.md)|手机 JVM API 与真实浏览器已测，安卓实体设备、场馆入口最后一段和生产主从仍待复核|
|[177](NEXT177.md)|Web 177-cloud 与 Android 0.5 共用行程风险和票夹规则，局部保留原始快照、锁定与避阶设置|旧客户端无完整快照。首次写会升级 payload，禁止新旧节点混跑|
|[178](NEXT178.md)|小知结合出发、到达、校内场馆及本机忙碌时段筛选。本人确认后可在标签页内保留日历。|只核对有地点时段的转场，无法测量现场通行。本机日历不同步到其他设备。|
|[179](NEXT179.md)|兴趣优先、少走路和转场从容三种排序。封路模拟仅供试算，恢复后才可保存。|合成路况和参与者，不代表真实通行或真人收益。|
|[180](NEXT180.md)|首页按服务端时间聚合下一场、候补与改址核对。双实例复核个人计划到签到回执。|两台临时 Tomcat 共用隔离 H2。Android 网络层在 JVM 执行，设备通知与摄像头待测。|
|[181](NEXT181.md)|场馆管理新增原安排、两个备选和延后 20 分钟对照。换场经预览、申请、校方审批后生效。|延时只模拟，不自动调整排期。小样本隐藏，无记录不当作零冲突。|
|[182](NEXT182.md)|182-cloud 和 Android 0.6 在同一台电脑的独立目录构建。离线演示解压重建、逐字节比对与观察回放通过。|真机、异机、实地步行、真人研究及资格审核待核。仅离线演示包可进入匿名人工审读。|
|[183](NEXT183.md)|Web 183-cloud 增加独立刷脸入口、头像与昵称、可选语音回答，地图可用地点增加四处。便携预览新增 24 场体验活动。|真人刷脸、Android 真机、实地入口与正式排期仍待验证。Android 保留 0.6。|
|[184](NEXT184.md)|主攻赛题二。Web 184-cloud 增加换场提前量，新增成对改址试验和十项评分复核。|内部备赛文件含真实工程线索，禁止原样交评。真人研究、真机、原创资格及全包匿名仍待核。|
|[185](NEXT185.md)|Web 185-cloud 接通学生练习、活动详情、小知提问草稿与既有提案。新增离线双时段分组试验，更新赛题二主线。|方案与已上线功能分开。尚未上线纸面规则生成、跨端演练或真实排课。|
|[186](NEXT186.md)|Web 186-cloud 让社团从文字、图片或听写开始，核对原文、比较电脑缺口，预览三种身份的安排。确认保存后同步创建筹备待办。|单场、同一天、北京时间。模型只提供摘录。筹备待办不占库存。未上线真机拍摄框、自动重排和跨端征求同意。|
|[187](NEXT187.md)|Web 187-cloud 在社团活动详情按实际票态和队伍比较两轮可用工位，给出缺口和建议后移的匿名组。|仅预演。工位是假设输入，本批不验证库存、征求同意、变更原票或发送通知。|
|[188](NEXT188.md)|Web 188-cloud 将工位预演接到已登记设备。每位后移成员各自答复，任一人拒绝就停止本案，后续预演保留该组。|只征求意愿。全员同意仍未改变安排。确认与跨端回执留待后续版本。未在真实用户、MySQL 双节点或 Android 实机上做本批写入测试。|
|[189](NEXT189.md)|Web 189-cloud 允许原主办人确认全员同意的工位方案。学生凭本人原票查看分轮时间、工位和原签到时段。|本批在临时 H2、单 Tomcat 和浏览器实测。未覆盖正式库、Android 真机及实际现场。回执不分配新票或更改签到时间。|
|[190](NEXT190.md)|Android 0.7 直接在日程与活动详情接续 Web 189-cloud。两端均按本人身份答复、读回工位，跨节点重复签到只记一次。|Android 网络层运行于桌面 JVM。已构建内部测试 APK，尚未在手机上操作。后端使用双 Tomcat 与共享临时 H2，未测生产 MySQL、真实现场和设备推送。|
|[191](NEXT191.md)|Web 191-cloud 让学生先在本机核对日程，社团按去重意向比较单场和双场，再一次创建两份独立待审的活动草稿。|限同一场地、每场一小时。意向不分配座位，草稿不占场地。使用合成账号在单 Tomcat、H2 和桌面浏览器验证，未测正式 MySQL、双节点拼场、Android 真机或真实到场率。|
|[192](NEXT192.md)|学生从练习和小知进入同一求助界面。先看提示或纠正建议，确认后只登记疑点与求助方式。|本批只登记意向，尚不派单。未测试手机麦克风、真机拍题或真人学习效果。|
|[193](NEXT193.md)|学生可从伙伴页或我的求助找人讲解。校方核准试讲后，帮手可指定时段，Android 0.8 与网页共用同一份预约。|双 Tomcat 共用临时 H2；签名包、浏览器和安卓网络层已检查，未在手机上操作。未实测生产 MySQL。|
|[194](NEXT194.md)|互助双方通过预设追问与反馈交流。学生独立完成排期或文献检索两题，首答提交后 20 至 28 小时开放复测。|仅属练习版。临时 H2 和桌面浏览器验证。复测时钟为受控测试，未等真人跨日学习，未证明题目等难或教学效果。|
|[195](NEXT195.md)|学生在小班求助里单独选择统计授权，社团在校园愿望查看公开场次或补开草稿。|全校单租户试点，仅作标题匹配与人工复核。人数区间不能保证匿名，未检验跨校隔离。|
|[196](NEXT196.md)|社团在已认领的学习提案比较正常双场、缺场地和加入短讲三种安排。|精确数字仅在隔离模拟模式展示。预演不代表预约、签到或学习效果。|
|[197](NEXT197.md)|Android 0.9 接入语音改写、本机照片对照、本人求助与授权、预约回执和学习室。|内部签名与 JVM 联调通过，待真机。照片仅供手动转述，语音依赖系统服务。|
|[198](NEXT198.md)|第 198 批用同一个 WAR 复跑求助至复测，补齐同预算对照、离线验收页和两类试点工具。|无真人结论。手机、正式数据库拓扑、资产授权与参赛匿名检查仍待完成。|
|[199](NEXT199.md)|在临时环境生成七个账号与十四份合成资料，隔离个人与示范资料，过滤公开活动中的测试记录。|便携关系图只表示文档与段落的从属关系。|
|[200](NEXT200.md)|手机可从图片提取文字并校对，选择时段、暂留、拒绝或确认。网页和手机均按当前求助编号占位。|实测覆盖签名、宿主识别样例与 JVM 对接，设备拍摄、锁屏、弱网和语音权限仍待真机。|
|[201](NEXT201.md)|把排期与检索式的混淆点拆为两个候选，学生回答一个区分问题后可练习或自行改选。个人段落只供当前页面对照。|没有获准的真人双评留出集，误分改善与真实云费用均待验证。|
|[202](NEXT202.md)|先锁定已有安排，比较相同授课预算下的覆盖，再按时间成本和等待顺序处理平局。|预演不下发改约，等待到预计首场开始为止，不能当作实际等候时间。|
|[203](NEXT203.md)|互助签到、听过讲解、自评与测验分开记录。新增变式差异、错题申诉、盲审与可撤回的提示投稿。|在临时 H2 中调整时间验证 21 小时可测、29 小时超时，没有真人隔日学习效果数据。|
|[204](NEXT204.md)|预试按排期判断、检索式的顺序进行，正式对照重新取样，冻结计划与分组，拒绝将预试数据混入效果分析。|18 项自动化使用合成数据，没有邀请真人或形成实际结论。|
|[205](NEXT205.md)|两个隔离部署使用同名账号互相拒绝令牌，两份备份三次恢复通过。修复推荐语句误入单场追问，增加公开目录连接故障回读和消息确认回归。|真实主从与消息组件故障待测。机构未提供账目与续用反馈。|
|[206.4](FIX206-directory.md)|构建入口保留 UTF-8 标记，避免传统脚本乱码。|运行 lab/encoding206.cjs 和双节点审批流程。|
|[206.3](FIX206-directory.md)|签到弹窗失败时检查结构摘要。|不记录学生信息，远端仍需单独确认。|
|[206.2](FIX206-directory.md)|管理员签到对话框按前台状态、场次请求和标题逐步核对。|远端状态以对应提交的实际结果为准。|
|[206.1](FIX206-directory.md)|双节点场馆和浏览器验收对齐现行入口，应用版本仍为 206-cloud。|虚拟验证器不能证明物理设备可用。|
|[206](NEXT206.md)|完整版通过带临时 Neo4j 的 94 项 Java 测试，安卓双包签名核对通过，匿名源码候选完成独立重建。|匿名候选仅供复核。真机、真实试点、机构及外部授权和生产故障验收见评分单。|

~~~powershell
git status --short --branch
git log -5 --oneline --decorate
git tag --list 'batch-*'
git diff --stat batch-175..batch-176
java -version
javac -version
mvn -version
node --version
npm --version
python --version
~~~

没有 Git 元数据的增量压缩包无法独立执行版本对比。向维护人索取对应的完整授权副本和版本标识。若有未提交变更，先保全原副本，再用单独目录复核。

推荐与 CI 对齐的环境为 JDK 17、Maven 3.9、Node 22、Python 3.11。浏览器专项需要已安装的 Edge。Java 编译目标 17，Spring Boot 依赖管理 3.3.13，前端 Vue 3.5.13、TypeScript、Vite，具体依赖看 [pom.xml](../pom.xml) 与 [package-lock.json](../package-lock.json)。Android 另需 Windows 工具目录。Linux 集成才需 Docker Engine 和 Compose v2。

## 2　首日上手路线

### 先在独立工作副本跑行程实验室

首次依赖安装需要联网。npm ci 会重建当前目录的依赖树。以下命令不连接校园服务或云模型。任一步退出码非零即停止，保存第一处错误再排查。

~~~powershell
npm ci
npm run typecheck
node lab/journey175.cjs
node competition/planner/verify.cjs
node competition/planner/build.mjs
New-Item -ItemType Directory -Force work/contest173 | Out-Null
node competition/planner/browser.cjs
node competition/planner/study.cjs
python -B competition/audit/test_check.py
python -B competition/audit/check.py outputs/contest173/CampusMind.html --report work/contest173/standalone.json
~~~

打开 outputs/contest173/CampusMind.html，锁定一个活动再延长前一节课。观察可行方案是否变化，无法衔接时检查具体原因。脚本在 work/contest173 留下两种宽度截图和扫描报告。程序样例、试用工具的测试输入均为合成场景。匿名扫描只覆盖指定文件，不能代替完整参赛包的逐帧和人工检查。

### 再构建 Web 和便携服务

~~~powershell
npm run build
mvn -B package
Get-FileHash -Algorithm SHA256 target/ROOT.war
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 18088,12199,12200 }
~~~

先构建 UI 再打包 WAR。175 的构建交接约定为维护 ui/release.properties，由 Vite 构建生成 src/main/webapp/WEB-INF/release.properties，ui 字段须与本次入口脚本一致。在旧批次上不要假定有自动同步，先核对 ui/vite.config.ts。页面入口与 ui-dist 是生成文件，勿直接修改。已有预览时先确认归属，不抢占端口。以下启动命令只用于首次创建独立便携演示库。使用已有目录会复用账号和状态。首次启动下载并校验 Tomcat 10.1.34、H2 2.3.232，默认给本地资料服务安装独立依赖。

~~~powershell
if (Test-Path demo-data) { throw '请换空目录复核，保留原数据' }
./start-demo.ps1 -Java java -Port 18088 -DataDirectory ./demo-data
~~~

保持窗口打开，另开终端执行以下检查。结束时在启动窗口按 Ctrl+C。不要终止其他 Java 进程。

~~~powershell
python lab/regressions/health134.py --wait
npm run dev
~~~

[本机首页](http://127.0.0.1:18088/#/home) 使用部署的 WAR。Vite 地址见终端，代理目标由 CAMPUS_UI_BACKEND 指定，默认回环 18088。lab/regressions/health134.py 固定检查 18088 的入口、版本清单对应的脚本及大屏快照。它不测登录、抢票和权限。更换 Web 端口并不会更改启动脚本里的 RMI 端口。

### 按分工继续

- 移动端按 [Android 手册](../android/README.md) 设置 JAVA_HOME 和仓库外的 CAMPUS_ANDROID_TOOLS。先执行 python android/tools/bootstrap.py，再运行 python android/build.py 和 python android/tools/device_build.py。签名材料只能留在受控工具目录。API 26 起，目标 API 34。手机通过授权的 adb reverse 访问本机服务，其他地址使用可信 HTTPS。
- 资料与模型开发用独立 Python 3.11 虚拟环境。激活后执行 python -m pip install -r ai-service/test-requirements.txt，再执行 python -m unittest discover -s ai-service -v。便携解析依赖另见 ai-service/portable-requirements.txt。单元测试不能证明真实模型命中率。
- 分布式集成只在独立 Linux 实验机进行。下列 up 会构建镜像、初始化主从、迁移、写入样例并执行回归。项目名固定为 zhixing_campus，先确认没有同名共享环境。首次执行前备份现有数据库和配置。默认入口为回环 18880。

~~~sh
sh lab/deploy.sh up
sh lab/deploy.sh status
sh lab/deploy.sh logs
sh lab/deploy.sh stop
~~~

stop 后需重新启动才能继续联调。现有卷与原 .private/compose.env 必须成对保管。Compose 基础配置的数据库为 MySQL 8.4。历史实验机的版本说明不替代当前镜像清单。启用 ai、ops 配置组前，先按 [CI](../.github/workflows/ci.yml) 与 [运维说明](../ops/LLMOps.md) 确认资源和依赖。

## 3　从用户操作定位到代码

|谁负责|优先阅读|联调时核对|
|---|---|---|
|学生体验与 Web|ui/src/services/router.ts、applications.ts、store.ts、http.ts、Home.vue、Events.vue|入口、角色守卫、凭证更新、服务端返回、列表过滤和详情一致|
|时空规划与地图|ui/src/services/journey.ts、geo.ts、RoadPlans.vue、competition/planner/|起止时刻、步行秒数、锁定项、断路与无解原因。学校路网和匿名样例分开|
|对话与可信办理|ui/src/views/Chat.vue、ReviewTask.vue，Java 的 StudentChat、RoleAgent、Identity、Workflow|授权汇总、候选申请、本人确认、版本检查、事务及结果回查。不能让模型直接写库|
|报名、票务与签到|Java 的 BookingController、EventCommands、Attendance，android/src/EntryPass.java、GateProtocol.java、CameraScan.java|同一活动、入口、票据与服务端时间。并发后对账有效记录、回执和大屏|
|资料与隐私|android/src/Library.java、LibraryApi.java，ai-service/portable.py、knowledge.py、graph_rag.py|文档归属、引用、索引延迟和删除后不可检索|
|移动端与系统集成|android/src/Main.java、Api.java、TaskNotice.java，AndroidManifest.xml|会话切换、权限拒绝、回前台、通知去重、系统返回。离线时先回查写入结果|
|发布与质量|lab/、compose.yaml、nginx.conf、ops/、.github/workflows/ci.yml|产物哈希、镜像、迁移顺序、回滚演练及证据脱敏|

Java 目录为 src/main/java/campus/。从请求路径先找 Controller，再跟到事务与授权代码。部分兼容入口仍由 src/main/webapp 下的 JSP 转发。服务端以最新权限和主库状态决定能否执行。浏览器隐藏按钮不能作为权限判据。

## 4　最小配置与数据边界

|配置或数据|使用约定|
|---|---|
|demo-data、local-data、.runtime|只保留在指定开发机。便携库的随机演示凭据由维护人通过受控方式交接，不能贴到问题单|
|CAMPUS_UI_ACCOUNTS、CAMPUS_TEST_CREDENTIALS|分别给浏览器脚本和服务测试指定专用凭据文件，必须对应目标数据库。不要指向生产账号|
|AI_PROVIDER、AI_MODEL、CAMPUS_SECRET_DIR|只由服务端配置。CloudGateway 的默认模型名是选择配置，实际调用需检查响应。测试前确认数据授权和调用费用|
|.private、签名、文档原件、相机输入、二维码、日志和会话|禁止随提交、截图或评审包流出。演示用合成资料。真实人脸样本与云端调用需独立授权|
|work/、outputs/、target/、.flow/|本地证据、交付产物、构建缓存与账本分别保管。干净检出缺少它们属于正常现象。敏感信息不能仅依赖忽略规则保护|

仅在独立环境运行会写入的脚本。使用临时数据集和唯一标识，只清理本次创建的样例。若处理真实资料，先明确授权范围、保留期限和删除责任人。机构版仓库保留真实校园资源，参赛包须另行构建，并人工核对地名、照片、地理信息、成员姓名、路径、元数据及录屏。

## 5　改动与验收对应表

|改动|复核入口|通关证据和边界|
|---|---|---|
|规划与页面|第 2 节离线命令|保存求解器输出、失败样例和截图。穷举只证明被测规模与约束下的结果|
|常规 Web|npm run typecheck、npm run build、mvn -B package、python lab/regressions/health134.py|记录代码版本、WAR SHA-256 与入口。再用受控角色逐一验证导航和拒绝路径|
|个人提醒|node lab/notify172.cjs|模拟通知与待办接口。系统权限、锁屏、后台仍需设备检查|
|审核与任务接续|lab/review167.cjs、lab/sync170.cjs|脚本涉及业务写入或云调用。专用环境核对双会话、取消、过期、重放与清理|
|移动端|python android/tools/check174.py --fresh|面向 0.3 的检查器。准备两个 APK、既有 WAR、18088 预览、psutil、CM_TOMCAT、CM_H2、CM_LIBRARY_PYTHON。临时双节点用 H2 2.2.224。省略 --fresh 依赖已有 rotations.log，不能当作新联调|
|独立业务栈|CI 的 checks、integration 及 mvn -B -Pstack-it verify|需按工作流准备依赖及隔离栈，需同时查看失败请求、事务结果、主从与网关。普通 package 不覆盖此项|
|发布与匿名|competition/audit/test_check.py、competition/audit/check.py|对拟交付的每份文件重新扫描，人工复核扫描器无法判读的媒体、压缩包与外链，保存审阅结论|

优先补齐实机相机、锁屏恢复、通知点击、权限拒绝和日历确认。另需验证真实主从延迟、故障恢复、跨实例文件共享、文档删除后索引失效、真实场景用户试用和无障碍。手机当前学生助手不能代表所有工作人员的原生支持。参赛前以 [竞赛矩阵](../competition/rules.md) 核对真实试用反馈与原创贡献。

### 从 176 交接给下一位开发者

先读 [跨端验收](PLAN176.md)，执行 python -B lab/check176.py。要复现“手机先改，网页再保存”，从 lab/plan_ui176.cjs 中的旧计划冲突用例开始。涉及人工试用前，先确认测试环境内只有获准使用的合成数据。

1. 地图组按 [来源与缺口](MAP176.md) 核对东馆门址，并实地测量总馆和田径场从步道到入口的末段。不要把小黄山公园入口或总馆坐标借给东馆。
2. 移动组按 [真机清单](../android/Acceptance176.md) 验证 Android 0.4 切换账号、网络中断、相机、后台恢复和移除确认。网页草稿与已保存计划有不同的同步规则。
3. 助手组保留 [175 行程解析契约](AGENT175.md)，继续评估长计划和转场提醒。岗位接口目前只有时段约束。接入带地点的岗位前，不能承诺通勤检查。
4. 发布组在独立环境补测真实 MySQL 主从和隔离空 Neo4j，保留现有数据库与备份。正式参赛材料须另行匿名打包和人工审核。

## 6　故障与回退

|现象|先检查|恢复及复核|
|---|---|---|
|本机拒绝连接|确认启动窗口仍在、Web 与 RMI 端口归属、服务所用数据库目录|仅重启本次进程，保留原目录。恢复后跑健康脚本再登录核对|
|页面仍旧或版本检查失败|比对 target/ROOT.war 中 WEB-INF/release.properties 的 ui、index.html 的脚本名与 ui-dist/assets 实际文件|从同一提交重新构建前端和 WAR。若清单与哈希不符，先修复发布步骤，再切换服务，不能只改版本字样|
|模型超时或服务不可用|配置、授权、服务端错误分类及可用容量|保留问题并提供业务查询入口。写入状态未知时先查原记录，避免重复办理|
|数据库卷存在但启动拒绝|项目名、卷标签、部署配置和备份日期|恢复与卷匹配的私有配置。不要重建口令、删卷或重新灌库|
|手机无法连接或覆盖安装|USB 授权、端口转发、模拟器地址、HTTPS、签名证书|换独立测试设备或匹配签名的包，保留原设备数据。模拟器与真机各记录一次|

回退前冻结新写入，记录影响范围、最后确认的提交、包哈希、配置与迁移版本。优先在独立目录还原上一个验证过的制品和配套配置。数据库结构已变化时先在隔离副本验证兼容性，不能仅切换代码或盲目回灌。恢复后按登录、只读查询、个人数据隔离、受控事务、统计对账的顺序验收。保留失败现场，记录需要补偿的变更。

## 7　协作与复核约定

以下为建议流程，实际指派由维护人填写。功能负责人先交代用户目标、角色、接口契约、失败路径和可撤销方案。涉及共享字段时由前后端共同确认类型、单位、时区、空值及版本冲突响应。权限、数据库与发布改动由另一位成员独立复核。每个 PR 聚焦一条可验收业务链，避免混入部署数据和无关格式化。

提交前先看 git status --short、git diff --check、git diff --cached --stat，再逐文件审阅 git diff --cached。确认无密钥及个人路径后再按团队授权提交。批次标识使用 batch-编号，已有标签不移动。以 v 开头的推送标签会涉及镜像发布，未获授权不得触发。远程工作流以实际运行记录为准。

可直接用于 PR 和贡献记录的条目：

~~~text
批次 / 需求 / 变更日期
负责人角色 / 独立复核角色（实名归属仅保存在团队内部）
已有成果 / 本次新增 / 第三方组件及许可证 / AI 辅助与人工修改
修改路径 / 接口及权限变化 / 数据兼容或迁移风险
测试环境与合成数据范围 / 执行命令 / 预期与实测 / 脱敏证据位置
失败样例与修复 / 尚未覆盖 / 回退条件与验证过程
真实提交标识 / 制品哈希 / 审阅结论
~~~

交班时优先写下下一位成员能独立复现的第一条失败用例。没有实测记录的事项标为待验证，不以历史验收代替本次结果。

- [第207批](NEXT207.md) · 同步首次安装与升级迁移

- [第208批](NEXT208.md) · 隔离折叠菜单焦点并扩大触控目标

- [第209批](NEXT209.md) · 分开修改密码、退出设备与账号注销

- [第210批](NEXT210.md) · 统一主题与焦点样式

- [第211批](NEXT211.md) · 降低行程同步提示层级并统一首页提问

- [第212批](NEXT212.md) · 简化票夹与个人计划录入

- [第213批](NEXT213.md) · 地图标签避让与视图控制

- [第214批](NEXT214.md) · 大屏零数据与时钟显示

- [第215批](NEXT215.md) · 冻结学习求助合成对照并保留模型输例

- [第216批](NEXT216.md) · 手动将对话移交私密求助草稿

- [第217批](NEXT217.md) · 按页面加载组件和活动图片

- [第218批](NEXT218.md) · 加入可访问性、性能和跨节点发布检查

- [218.1 地图用例](NEXT213.md) 按地点和可达性验收，不能按绘图元素数计数。

- [218.2 登录页](NEXT218.md) 登录次级操作增加对齐与实际高度检查。

- [218.3 中文目录](NEXT207.md) 检查初始化、导入、Servlet 解析、名单回读四处字符集。


本轮演示路径、回归命令和未放行范围见 [240-cloud](NEXT240.md)。
