# 第 175 批 · 学生行程助手复核

返回 [团队交接手册](HANDOVER.md) · [版本记录](../CHANGELOG.md)

## 用户路径和数据边界

学生在首页或小知普通对话里说“未来七天帮我排行程，场次之间留15分钟”。没勾选云端授权时，由浏览器识别常见日期、时段、主题和间隔。授权后，行程解析只发送当轮要求。可追问“换成明天”“改为未来七天”“周五下午有课”，也可点选方案、锁定或换掉活动。只有点击保存并核对替换清单后才写入个人计划。“查看个人计划”在对话里回读，“打开个人计划”前往工作台。报名另行预览和确认。

|职责|入口与约束|
|---|---|
|学生鉴权|[StudentChat.java](../src/main/java/campus/agent/StudentChat.java) 的 POST /student-chat.jsp，action=journey。需要学生本人会话、当前模型授权、会话和请求 UUID。按现有频率和并发预算执行。审计写处理结果，不把本次规划写成普通问答历史。|
|意图提取|[JourneyIntent.java](../src/main/java/campus/agent/JourneyIntent.java) 只向现有云网关发送系统约束与当轮偏好。拒绝写操作和部分敏感输入。返回值只允许日期、时段、主题、排除项和额外间隔，服务端附模型标识。keep 或 -1 表示保留上轮条件，all 表示清空该筛选。普通问答有独立的数据与授权范围。|
|可行性|[agentJourney.ts](../ui/src/services/agentJourney.ts) 基于服务端时间、可见活动、已报名和有效预留、手动忙碌时段核算。使用 [journey.ts](../ui/src/services/journey.ts) 和校园路网，步行按 1.2 米/秒加额外缓冲。最多三套候选，每套最多新增三场。到达路径不明时不将两个场馆强行串联。|
|确认与持久化|[Chat.vue](../ui/src/views/Chat.vue) 在确认后重拉活动，校验账号、会话、场次版本、时间地点。向 [PersonalPlan.java](../src/main/java/campus/service/PersonalPlan.java) 提交 revision、ids、versions，再回读。只保留本次选定的新增场次，会替换旧计划。票夹中的已确认或预留项用来约束时间。|

## 复跑顺序

先按交接手册构建 UI、WAR。以下命令从仓库根运行，准备 JDK 17、Node、Python、psutil、解压的 Tomcat 10.1.34 以及 H2 2.2.224。CM_TOMCAT 和 CM_H2 分别指向本机独立的 Tomcat 目录与 H2 JAR。浏览器用 Windows Edge。

~~~powershell
node lab/journey175.cjs
node lab/plan-unit.cjs
node competition/planner/verify.cjs
$cp = "target/ROOT/WEB-INF/classes;target/ROOT/WEB-INF/lib/*;$env:CM_TOMCAT/lib/*"
javac --release 17 -encoding UTF-8 -proc:none -cp $cp -d work/probe175 lab/JourneyIntentProbe.java
java -cp "work/probe175;$cp" campus.JourneyIntentProbe
python -B lab/plan_save175.py --isolated --browser
~~~

[隔离脚本](../lab/plan_save175.py) 启动临时 Tomcat、RMI 与 H2，使用空目录生成教学账号，测试结束回收。省略 --browser 可只跑 HTTP 契约。不要指向共享预览库。自动化使用 s001 与 s002 的既有票验证硬约束，再用未占用的 s003 走[浏览器保存流程](../lab/plan-browser175.cjs)。这组数据中 s001 的必到场次与其他候选缺少转场时间或已核实的路径，不应为了跑通用例放宽约束。

真实模型复核须使用已授权的本地教学预览和测试账号。确认 18088 的 s001 可用，配置已授权的 DeepSeek，在当前进程将 CAMPUS_UI_ACCOUNTS 指向仓库外的教学账号文件。下列命令会产生三次外部模型请求。不要在共享 CI 里自动启用。

~~~powershell
python lab/regressions/health134.py --wait
$env:CAMPUS_ALLOW_CLOUD_TEST = '1'
try { node lab/agent175-live.cjs } finally { Remove-Item Env:CAMPUS_ALLOW_CLOUD_TEST }
~~~

[真实联调脚本](../lab/agent175-live.cjs) 验证规则模式没有向学生对话接口发请求，授权后使用同一个会话切换日期。当前有多个候选时再验证切换方案；有候选时才验证取消保存。活动数据随时间过期，检查输出中的 Plans，不能把零候选算作切换或取消通过。工作截图写入本机 work/agent175，含登录后的页面，禁止提交。

## 实测与限制

2026-12-15，Windows 本地预览，Web 175-cloud。基于上一版运行 WAR 合入重新构建的 UI 与 JDK 17 增量编译的两个 Java 类及内部类，独立服务用同一份 WAR 复核。Linux 全栈和 Android 真机未在本批复测。

本机联调 WAR 的 SHA-256 为 0a122f6a33ebcffe927e6d39e5a08b6665855a2253efa213cd363b732bfb02d0，入口为 index-D20cOCEY.js。该摘要仅定位本次本机测试制品，重新构建时 ZIP 时间等元数据可能变化。

|项目|本批观察|
|---|---|
|字段契约|Java 离线探针 99 项通过。覆盖模型返回结构、非法枚举、字段重复、写操作、敏感输入和明确日期重置。|
|行程|固定日期用例验证忙碌时段、锁定、余位、过期预留、入口缺失与步行边界。原有 8 + 5 项检查和 500 组固定随机种子求解对照通过。|
|真实模型|deepseek-v4-pro 首轮曾把未来七天解释成保留原日期。加入明确日期重置后，三轮结果为 all、tomorrow、all，间隔 15 分钟保持不变。实测有两套单场建议。两场之间缺少可核对的路线，未推测跨馆距离。|
|权限和并发|学生未授权返回 403。社团、校方、门禁、运维、审计在两个入口均不能调用学生行程解析。隔离测试验证两名学生计划互不覆盖、旧版本 409、并发保存一项 200 一项 409、清空与保存前后票据和场次计数不变。|
|网页|Edge 桌面、320 和 390 像素视口复核。首页调用、浮窗切页、日历导出和取消覆盖通过。隔离库用 s003 确认替换后刷新，聊天内再次看到已保存的同名计划。按序号预览第一场并放弃，个人计划、票据与计数均未变。|

规划草稿和手动忙碌时段只在当前页面内保留。没有读取教务课表。刷新后可回读已保存计划，不会恢复未保存的筛选和模型授权。未传 versions 的旧客户端仍有兼容路径，不能将新版网页的版本校验推断为所有客户端都强制执行。登录后的资料、密钥和日志不随仓库交付。
