# 纠错索引

先按现象找到可复现的用例。每次修复在原记录追加日期和新结论，或新增 FIX批次-主题.md 并在下表新增一行。保留旧结论的适用版本。记录触发条件、根因、改动、复测、仍待验证的范围和下次可复用的检查。证据仅使用匿名样本，禁止粘贴令牌、照片、数据库备份或账号信息。

|出现的问题|纠错记录|主要实现|复测入口|
|---|---|---|---|
|旧库缺表、网关退出、键盘焦点丢失与会话复核|[交付](FIX218-release.md)|ui/src/App.vue|lab/run_spring_checks.py|
|找不到刷脸入口，设备解锁和人脸核验混在一起|[登录](FIX183-login.md)|ui/src/components/FaceLogin.vue|lab/entry183.py|
|昵称、头像不能修改，窄屏保存按钮不可见|[个人资料](FIX183-profile.md)|ui/src/components/PersonalCard.vue|lab/profile183.py|
|每次要点朗读，旧回答容易重播|[语音](FIX183-voice.md)|ui/src/services/speech.ts|lab/voice_live183.py|
|地图选中场地后无法带入活动，标记相互遮挡|[场地](FIX183-venues.md)|ui/src/assets/data/venueExtensions.json|lab/venue_map183.mjs|
|可体验的活动太少，部分主题配图不符|[活动](FIX183-samples.md)|lab/Demo183.java|lab/entry183.py|
|换场后要自己算提前量|[出发时间](FIX184-departure.md)|ui/src/services/today.ts|lab/today180.cjs|
|练习后要重新搜索校内活动|[学习](FIX185-learning.md)|ui/src/components/Learning.vue|lab/entry183.py|
|通知不完整仍自动填人数和时段|[通知导入](FIX186-notice.md)|ui/src/components/NoticeDraft.vue|lab/notice_ui186.py|
|工位减少时无法判断应征求哪些组的同意|[工位预演](FIX187-rehearsal.md)|ui/src/components/Rehearsal.vue|lab/rehearsal187.py|
|候补进出后旧征询可能恢复，队伍也可能被再次邀请|[逐人征询](FIX188-consent.md)|src/main/java/campus/service/RoundService.java|lab/rounds188.py|
|确认响应丢失或新增票退出后旧回执可能复活|[确认和回执](FIX189-confirm.md)|src/main/java/campus/service/RoundConfirmation.java|lab/rounds189.py|
|离开页面后可能继续答复或沿用换场前的旧地点|[安卓接续](FIX190-mobile.md)|android/src/RoundApi.java|lab/rounds190.py|
|同一人双选会高估到场意向，第二场冲突易遗留草稿|[共学拼场](FIX191-wishes.md)|src/main/java/campus/service/WishPlanning.java|lab/wishes191.py|
|重复登记与撤回后的延迟请求可能恢复需求|[求助隔离与旧请求](FIX192-help.md)|src/main/java/campus/controller/StudyHelp.java|lab/help192.py|
|多端同时确认、撤权和历史状态可能互相干扰|[跨端预约与到期](FIX193-peer.md)|src/main/java/campus/controller/PeerStudy.java|lab/peer193.py|
|可预测的复测种子或重复提交可能污染首答|[独立测验与预设反馈](FIX194-study.md)|src/main/java/campus/controller/StudyLab.java|lab/study194.py|
|登记等小班不代表允许汇总|[报名意愿与统计授权分开](FIX195-demand.md)|src/main/java/campus/controller/Demand.java|lab/demand195.py|
|拒绝也应废止待提交的旧决定|[撤票后旧页面不能恢复线上意愿](FIX196-mix.md)|src/main/java/campus/service/WishMix.java|lab/mix196.py|
|网页先撤回会误登出，选题与测验会被旧响应重置|[多端回读和延迟响应保护](FIX197-mobile.md)|android/src/HelpPage.java|lab/mobile197.py|
|不限时方案多开短讲容易夸大收益|[分开看资源投入与预计覆盖](FIX198-budget.md)|lab/Replay198.java|lab/replay198.py|
|预览错误地以空白成功页掩盖缺失记录|[不可见资料统一返回未找到](FIX199-preview.md)|ai-service/app.py|lab/demo199.py|
|同主题重开后旧页面可能误占新名额|[绑定求助编号](FIX200-request.md)|src/main/java/campus/controller/PeerStudy.java|lab/mobile200.py|
|单个建议容易掩盖歧义，资料引用可能进入草稿|[反问与资料分离](FIX201-contrast.md)|ui/src/components/HelpReference.vue|lab/demo199.py|
|时间可行掩码不能替代线上授权|[授权与可行时间分别计数](FIX202-budget.md)|src/main/java/campus/service/WishMix.java|lab/mix196.py|
|同秒反复投稿可能使有效授权排到历史记录后面|[保留学生撤回入口](FIX203-hint.md)|src/main/java/campus/service/StudyReview.java|lab/study203.py|
|预试人数不足以说明学习收益|[预试与对照分开](FIX204-pretest.md)|lab/pilot204.py|lab/test_pilot204.py|
|列表非空时新推荐被解释成单场余位查询|[列表追问与新推荐分开](FIX205-voice.md)|ui/src/views/Chat.vue|lab/voice_live183.py|
|测试文件名与流水线入口不一致时纠错索引检查失败|[在暂存版本内预检](FIX206-index.md)|lab/preflight206.py|lab/preflight206.py|
|场馆目录与登录、审批入口更新后旧测试失效|[双节点验收](FIX206-directory.md)|lab/spring_smoke.py|lab/run_spring_checks.py|
|学生手选或拒绝候选后无法开始练习|[按确认的概念取题](FIX253-manual.md)|ui/src/components/HelpDesk.vue|lab/practice253.cjs|
|断网时错误地与旧规则比较，否定检索可能误派|[逐题核对本地回退](FIX283-routing.md)|src/main/java/campus/service/HelpDiagnosis.java|lab/replay246.py|
|性能证据清单接受无效测量值，并可能把合成、模拟或估算混作生产实测|[生产同构证据清单](FIX266-runtime.md)|lab/runtime266.py|lab/test_runtime266.py|
|安卓练习样本与实际分流结果不同步|[逐题核对双端候选](FIX285-parity.md)|android/device/lesson255.json|lab/mobile255.py|

## 合并前

运行 python -B lab/check_fixes.py 核对索引、编号、文件及持续集成入口。执行具体用例，再写实测范围。索引检查不代表业务测试通过。完整构建和临时服务前置条件见 [交接手册](HANDOVER.md)。若新增回归脚本，把它接入 .github/workflows/ci.yml。分析页面时分别复核首页快捷入口、独立页面和小屏，测试选择器应限定在当前操作区域。

后续新增功能先确定谁能使用、默认状态、关闭方式、数据保留和失败后的退路。将内部名词留在文档和日志里。界面给出用户当前状态与下一步。
|第285批移动端样本与分类器漂移|[CI修复与严格AI闸门](FIX286-ci.md)|lab/ai_gate287.py|lab/mobile255.py|
|独立 AI 对照缺少严格留出闸门|[独立 AI 对照协议](FIX287-ai.md)|lab/independent287.py|lab/test_ai_gate287.py|
|Agent 查询与业务执行边界需要固定|[可控 Agent 闭环](FIX288-agent.md)|src/main/java/campus/agent/StudentIntent.java|lab/agent_gate288.py|
|推荐结果缺少可解释原因和隐私暂停入口|[情境推荐可解释性](FIX289-recommend.md)|ui/src/views/Chat.vue|lab/recommend_gate289.py|
|跨设备 Agent 任务需要版本和账号绑定|[跨设备 Agent 任务接续](FIX290-handoff.md)|src/main/java/campus/service/PersonalPlan.java|ui/tests/handoff283.cjs|
|复习记忆需要长期存储、并发和账号隔离验收|[长期学习记忆验收](FIX291-memory.md)|src/main/java/campus/controller/StudyHelp.java|lab/practice253.cjs|
|移动端需要保留任务接续和语音入口|[移动端任务体验](FIX292-mobile.md)|android/src/PlanPage.java|lab/mobile_gate292.py|
|真实场景需要和真实场馆及无障碍约束一致|[真实校园场景](FIX293-scenario.md)|src/main/webapp/assets/campus-config.json|lab/scenario_gate293.py|
|决赛交付需要市场化和合规验收说明|[市场化验收](FIX294-market.md)|docs/MARKET294.md|lab/preflight206.py|
|本地演示依赖需要可迁移配置|[本地环境启动](FIX295-environment.md)|tools/activate-campus.ps1|lab/preflight206.py|
|离线检查仅在手动验收执行，单项移除缺少账号校验头|[常规回归与复习本](FIX296-regression.md)|lab/check_fixes.py|lab/practice253.cjs|
|多端写入失败后状态必须一致|[多端HTTP验收](FIX301-http.md)|lab/help192.py|lab/help192.py|
|私有计划响应不得跨账号缓存|[私有计划响应头](FIX302-303.md)|src/main/java/campus/service/PersonalPlan.java|lab/help192.py|
|Docker构建429与缓存回归范围|[Docker与缓存修复](FIX306-docker.md)|Dockerfile|lab/help192.py|
|未配置本地 AI 服务时刷脸入口探测连接默认地址或返回 500|[本机刷脸能力探测失败关闭](FIX317-face-probe.md)|src/main/java/campus/controller/AiController.java|lab/entry183.py|
|模型输出夹带额外字段或重复任务时可绕过部分契约检查|[Agent 工具契约严格复验](FIX318-agent-contract.md)|src/main/java/campus/agent/StudentChat.java|lab/student_intent308.py|
|模型请求每次新建客户端并重复构造|[模型传输复用](FIX318-model-transport.md)|src/main/java/campus/agent/ModelService.java|lab/model_transport318.py|
|竞赛 README 仍指向旧课程版、过期 WAR 和冲突的刷脸部署说明|[竞赛门面校正](FIX318-readme.md)|README.md|lab/readme318.py|
|无引用的历史脚本散落根目录，主入口与一次性回归难区分|[根目录归档清理](FIX319-root-cleanup.md)|lab/regressions/plan_save310_regression.py|lab/root_cleanup319.py|
|StudentIntent 与 PlanAssistant 仍各自构造模型请求和客户端|[剩余模型调用统一传输](FIX319-model-transport.md)|src/main/java/campus/agent/ModelService.java|lab/model_transport318.py|
|学生聊天、工作台与云端整理仍各自持有 HTTP 客户端|[云端模型传输统一](FIX320-cloud-transport.md)|src/main/java/campus/security/CloudGateway.java|lab/cloud_transport320.py|
|集成测试遇到 Maven Central 429 时直接失败，未复用打包步骤的有界重试|[集成测试 Maven 限流重试](FIX321-ci-maven-retry.md)|lab/run_maven_ci.sh|lab/ci_maven_retry321.py|
|匿名材料扫描漏掉源码后缀、学校简称与常见凭证|[匿名材料扫描覆盖代码与凭证](FIX322-blind-review.md)|competition/blind-review/check.py|lab/p0_hardening322.py|
|AI 服务身份校验每次新建连接且异常 503 缺少请求编号日志|[AI 服务身份连接池与异常记录](FIX322-ai-runtime.md)|ai-service/app.py|lab/p0_hardening322.py|
|Action Card 卡片级确认标记固定为真，前端拒绝合法只读卡片|[Action Card 确认标记与动作一致](FIX322-action-cards.md)|src/main/java/campus/agent/AgentActionCards.java|lab/p0_hardening322.py|
|30 题评测只有严格子串命中，缺少可复核的同义词与失败案例|[同义词评分、交互成本与评分卡](FIX323-eval-scorecard.md)|competition/daily-ai/eval_rag_graphrag.py|lab/p1_evidence323.py|
|评委缺少统一入口，单校部署成本与推广边界散落在历史记录|[评委索引与单校商业价值](FIX323-index-business.md)|docs/INDEX.md|lab/p1_evidence323.py|
|Windows 首次启动缺少完整现场验收，进程归属可能误伤相似路径|[Windows 一键启动现场加固](FIX331-windows-launcher.md)|start-campus.ps1|lab/windows_launcher331.py|
|盲审 profile 缺少默认值与允许清单导出，零散扫描不能证明资产包中性|[盲审展示资产 fail-closed 导出](FIX321-blind-export.md)|competition/blind-review/export.py|competition/test_blind_export.py|
|端云推理徽标造成 320px 顶栏溢出，浅色文字对比度不足|[窄屏推理徽标](FIX322-inference-header.md)|ui/src/components/InferenceBadge.vue|ui/tests/inferenceBadge.mjs|
|AI 服务失败日志可能泄露上下文，流式中断缺少可定位信息|[AI 服务安全失败日志](FIX323-ai-runtime.md)|ai-service/app.py|lab/p0_hardening322.py|
|盲审扫描对不可读文件与未知类型失败关闭，并覆盖端侧新源码|[盲审扫描范围与失败关闭](FIX324-blind-scan.md)|competition/blind-review/check.py|lab/p0_hardening322.py|
|Action Card 确认标记与动作语义需要在前后端一致复算|[Action Card 确认语义](FIX325-action-confirmation.md)|src/main/java/campus/agent/AgentActionCards.java|ui/tests/actionCards325.cjs|
|评委导航缺少 3D、端云边界与证据分级的统一入口|[评委导航与商业价值证据包](FIX326-jury-navigation.md)|lab/docs326.py|lab/test_docs326.py|
|建筑子网格不可点击、换路线重建 WebGL，生成 GLB 后丢失夜景状态|[3D 地图运行时与统计回归](FIX327-map-runtime.md)|ui/src/services/GeoScene.ts|lab/map327.mjs|
|切换账号后离线笔记可能续传到新会话，3D 重建丢失夜景或全校视角|[离线同步绑定与 3D 状态恢复](FIX333-state-restore.md)|ui/src/services/edgeRoute.ts|ui/tests/offlineNoteSync333.cjs|
|GLB 迟到回调访问已销毁场景，离线入队失败或满队列时丢失草稿|[合入复核的异步资产与离线草稿边界](FIX334-merge-boundaries.md)|ui/src/services/assetGate.ts|ui/tests/assetGate334.cjs|
|匿名源码候选漏列新模块，导出包无法执行前端构建|[匿名候选模块完整性与真实构建](FIX335-candidate-build.md)|competition/candidate206.py|lab/candidate_build334.py|
|3D 重写遗漏其余 POI 与球场入口，持续打开时标签和负荷光柱不随统计刷新|[3D 场馆入口与实时统计增量更新](FIX336-3d-entry-stats.md)|ui/src/services/GeoScene.ts|lab/map327.mjs|
|默认放行、事务内 RMI、AI 单点/无鉴权内部接口、流式先输出后核验、安卓全局锁|[源码审计硬伤收口（第一批）](FIX337-audit-hardening.md)|src/main/java/campus/security/CampusSecurity.java|lab/p0_hardening322.py|
