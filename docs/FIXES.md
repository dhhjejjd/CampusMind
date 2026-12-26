# 纠错索引

先按现象找到可复现的用例。每次修复在原记录追加日期和新结论，或新增 fixes/FIX批次-主题.md 并在下表新增一行。保留旧结论的适用版本。记录触发条件、根因、改动、复测、仍待验证的范围和下次可复用的检查。证据仅使用匿名样本，禁止粘贴令牌、照片、数据库备份或账号信息。

|出现的问题|纠错记录|主要实现|复测入口|
|---|---|---|---|
|旧库缺表、网关退出、键盘焦点丢失与会话复核|[交付](fixes/FIX218-release.md)|ui/src/App.vue|lab/run_spring_checks.py|
|找不到刷脸入口，设备解锁和人脸核验混在一起|[登录](fixes/FIX183-login.md)|ui/src/FaceLogin.vue|lab/entry183.py|
|昵称、头像不能修改，窄屏保存按钮不可见|[个人资料](fixes/FIX183-profile.md)|ui/src/PersonalCard.vue|lab/profile183.py|
|每次要点朗读，旧回答容易重播|[语音](fixes/FIX183-voice.md)|ui/src/speech.ts|lab/voice_live183.py|
|地图选中场地后无法带入活动，标记相互遮挡|[场地](fixes/FIX183-venues.md)|ui/src/venueExtensions.json|lab/venue_map183.mjs|
|可体验的活动太少，部分主题配图不符|[活动](fixes/FIX183-samples.md)|lab/Demo183.java|lab/entry183.py|
|换场后要自己算提前量|[出发时间](fixes/FIX184-departure.md)|ui/src/today180.ts|lab/today180.cjs|
|练习后要重新搜索校内活动|[学习](fixes/FIX185-learning.md)|ui/src/Learning185.vue|lab/entry183.py|
|通知不完整仍自动填人数和时段|[通知导入](fixes/FIX186-notice.md)|ui/src/NoticeDraft.vue|lab/notice_ui186.py|
|工位减少时无法判断应征求哪些组的同意|[工位预演](fixes/FIX187-rehearsal.md)|ui/src/Rehearsal.vue|lab/rehearsal187.py|
|候补进出后旧征询可能恢复，队伍也可能被再次邀请|[逐人征询](fixes/FIX188-consent.md)|src/main/java/campus/venue/RoundService.java|lab/rounds188.py|
|确认响应丢失或新增票退出后旧回执可能复活|[确认和回执](fixes/FIX189-confirm.md)|src/main/java/campus/venue/RoundConfirmation.java|lab/rounds189.py|
|离开页面后可能继续答复或沿用换场前的旧地点|[安卓接续](fixes/FIX190-mobile.md)|android/src/RoundApi.java|lab/rounds190.py|
|同一人双选会高估到场意向，第二场冲突易遗留草稿|[共学拼场](fixes/FIX191-wishes.md)|src/main/java/campus/WishPlanning.java|lab/wishes191.py|
|重复登记与撤回后的延迟请求可能恢复需求|[求助隔离与旧请求](fixes/FIX192-help.md)|src/main/java/campus/StudyHelp.java|lab/help192.py|
|多端同时确认、撤权和历史状态可能互相干扰|[跨端预约与到期](fixes/FIX193-peer.md)|src/main/java/campus/study/PeerStudy.java|lab/peer193.py|
|可预测的复测种子或重复提交可能污染首答|[独立测验与预设反馈](fixes/FIX194-study.md)|src/main/java/campus/StudyLab.java|lab/study194.py|
|登记等小班不代表允许汇总|[报名意愿与统计授权分开](fixes/FIX195-demand.md)|src/main/java/campus/community/Demand.java|lab/demand195.py|
|拒绝也应废止待提交的旧决定|[撤票后旧页面不能恢复线上意愿](fixes/FIX196-mix.md)|src/main/java/campus/WishMix.java|lab/mix196.py|
|网页先撤回会误登出，选题与测验会被旧响应重置|[多端回读和延迟响应保护](fixes/FIX197-mobile.md)|android/src/HelpPage.java|lab/mobile197.py|
|不限时方案多开短讲容易夸大收益|[分开看资源投入与预计覆盖](fixes/FIX198-budget.md)|lab/Replay198.java|lab/replay198.py|
|预览错误地以空白成功页掩盖缺失记录|[不可见资料统一返回未找到](fixes/FIX199-preview.md)|ai-service/app.py|lab/demo199.py|
|同主题重开后旧页面可能误占新名额|[绑定求助编号](fixes/FIX200-request.md)|src/main/java/campus/study/PeerStudy.java|lab/mobile200.py|
|单个建议容易掩盖歧义，资料引用可能进入草稿|[反问与资料分离](fixes/FIX201-contrast.md)|ui/src/HelpReference.vue|lab/demo199.py|
|时间可行掩码不能替代线上授权|[授权与可行时间分别计数](fixes/FIX202-budget.md)|src/main/java/campus/WishMix.java|lab/mix196.py|
|同秒反复投稿可能使有效授权排到历史记录后面|[保留学生撤回入口](fixes/FIX203-hint.md)|src/main/java/campus/study/StudyReview.java|lab/study203.py|
|预试人数不足以说明学习收益|[预试与对照分开](fixes/FIX204-pretest.md)|lab/pilot204.py|lab/test_pilot204.py|
|列表非空时新推荐被解释成单场余位查询|[列表追问与新推荐分开](fixes/FIX205-voice.md)|ui/src/Chat.vue|lab/voice_live183.py|
|测试文件名与流水线入口不一致时纠错索引检查失败|[在暂存版本内预检](fixes/FIX206-index.md)|lab/preflight206.py|lab/preflight206.py|
|场馆目录与登录、审批入口更新后旧测试失效|[双节点验收](fixes/FIX206-directory.md)|lab/spring_smoke.py|lab/run_spring_checks.py|
|学生手选或拒绝候选后无法开始练习|[按确认的概念取题](fixes/FIX253-manual.md)|ui/src/HelpDesk.vue|lab/practice253.cjs|
|断网时错误地与旧规则比较，否定检索可能误派|[逐题核对本地回退](fixes/FIX283-routing.md)|src/main/java/campus/HelpDiagnosis.java|lab/replay246.py|
|性能证据清单接受无效测量值，并可能把合成、模拟或估算混作生产实测|[生产同构证据清单](fixes/FIX266-runtime.md)|lab/runtime266.py|lab/test_runtime266.py|
|安卓练习样本与实际分流结果不同步|[逐题核对双端候选](fixes/FIX285-parity.md)|android/device/lesson255.json|lab/mobile255.py|

## 合并前

运行 python -B lab/check_fixes.py 核对索引、编号、文件及持续集成入口。执行具体用例，再写实测范围。索引检查不代表业务测试通过。完整构建和临时服务前置条件见 [交接手册](HANDOVER.md)。若新增回归脚本，把它接入 .github/workflows/ci.yml。分析页面时分别复核首页快捷入口、独立页面和小屏，测试选择器应限定在当前操作区域。

后续新增功能先确定谁能使用、默认状态、关闭方式、数据保留和失败后的退路。将内部名词留在文档和日志里。界面给出用户当前状态与下一步。
|第285批移动端样本与分类器漂移|[CI修复与严格AI闸门](fixes/FIX286-ci.md)|lab/ai_gate287.py|lab/mobile255.py|
|独立 AI 对照缺少严格留出闸门|[独立 AI 对照协议](fixes/FIX287-ai.md)|lab/independent287.py|lab/test_ai_gate287.py|
|Agent 查询与业务执行边界需要固定|[可控 Agent 闭环](fixes/FIX288-agent.md)|src/main/java/campus/StudentIntent.java|lab/agent_gate288.py|
|推荐结果缺少可解释原因和隐私暂停入口|[情境推荐可解释性](fixes/FIX289-recommend.md)|ui/src/Chat.vue|lab/recommend_gate289.py|
|跨设备 Agent 任务需要版本和账号绑定|[跨设备 Agent 任务接续](fixes/FIX290-handoff.md)|src/main/java/campus/community/PersonalPlan.java|ui/tests/handoff283.cjs|
|复习记忆需要长期存储、并发和账号隔离验收|[长期学习记忆验收](fixes/FIX291-memory.md)|src/main/java/campus/StudyHelp.java|lab/practice253.cjs|
|移动端需要保留任务接续和语音入口|[移动端任务体验](fixes/FIX292-mobile.md)|android/src/PlanPage.java|lab/mobile_gate292.py|
|真实场景需要和真实场馆及无障碍约束一致|[真实校园场景](fixes/FIX293-scenario.md)|src/main/webapp/assets/campus-config.json|lab/scenario_gate293.py|
|决赛交付需要市场化和合规验收说明|[市场化验收](fixes/FIX294-market.md)|docs/MARKET294.md|lab/preflight206.py|
|本地演示依赖需要可迁移配置|[本地环境启动](fixes/FIX295-environment.md)|tools/activate-campus.ps1|lab/preflight206.py|
|离线检查仅在手动验收执行，单项移除缺少账号校验头|[常规回归与复习本](fixes/FIX296-regression.md)|lab/check_fixes.py|lab/practice253.cjs|
|多端写入失败后状态必须一致|[多端HTTP验收](fixes/FIX301-http.md)|lab/help192.py|lab/help192.py|
|私有计划响应不得跨账号缓存|[私有计划响应头](fixes/FIX302-303.md)|src/main/java/campus/community/PersonalPlan.java|lab/help192.py|
|Docker构建429与缓存回归范围|[Docker与缓存修复](fixes/FIX306-docker.md)|Dockerfile|lab/help192.py|
|未配置本地 AI 服务时刷脸入口探测连接默认地址或返回 500|[本机刷脸能力探测失败关闭](fixes/FIX317-face-probe.md)|src/main/java/campus/AiController.java|lab/entry183.py|
|模型输出夹带额外字段或重复任务时可绕过部分契约检查|[Agent 工具契约严格复验](fixes/FIX318-agent-contract.md)|src/main/java/campus/StudentChat.java|lab/student_intent308.py|
|盲审 profile 只有展示开关，默认值未生效，零散扫描也不能证明导出仅含中性允许资产|[盲审展示资产 fail-closed 导出](fixes/FIX321-blind-export.md)|competition/blind-review/export.py|competition/test_blind_export.py|
|端云推理徽标进入顶栏后造成 320px 横向溢出，浅色文字对比度也不足|[窄屏推理徽标](fixes/FIX322-inference-header.md)|ui/src/InferenceBadge.vue|ui/tests/inferenceBadge.mjs|
|AI 服务每次鉴权新建连接，503 与流式中断缺少可定位日志，启动期还执行建表|[AI 服务运行时加固](fixes/FIX323-ai-runtime.md)|ai-service/app.py|ai-service/test_core.py|
|评委难以找到首选材料，价值假设也容易与真实成本、合同和教学效果混写|[评委导航与商业价值证据包](fixes/FIX326-jury-navigation.md)|lab/docs326.py|lab/test_docs326.py|
|盲审目录扫描漏掉源码与配置后缀，学校简称和通用凭据规则不足，不可读或未知文件会被静默跳过|[盲审扫描范围与失败关闭](fixes/FIX324-blind-scan.md)|competition/blind-review/check.py|competition/test_blind_check.py|
|Action Card 的卡片级确认提示固定为 true，未来只读卡片会被错误标注，前端也未校验卡片与动作的一致性|[Action Card 确认语义](fixes/FIX325-action-confirmation.md)|src/main/java/campus/AgentActionCards.java|ui/tests/actionCards325.cjs|
|建筑子网格无法点击或点亮夜景，换路线会重建 WebGL，拥挤度也混入非当前场次，生成 GLB 加载后还会覆盖窗灯状态|[3D 地图运行时与统计回归](fixes/FIX327-map-runtime.md)|ui/src/GeoScene.ts|lab/map327.mjs|
|事务内同步 RMI、重复主库鉴权、先输出后校验、Android 全局网络锁与默认放行仍可能拖垮或绕过关键边界|[审计硬化与回归](fixes/FIX344-audit-hardening.md)|src/main/java/campus/CampusSecurity.java|lab/audit344.py|
|盲审导出删除 JSP 转发壳后，Android、Vue 与遗留静态脚本仍请求 JSP，导致跨端 404|[盲审导出跨端路由](fixes/FIX353-export-routes.md)|competition/export_submission.py|competition/test_export_submission.py|
|CI 每个 Compose 项目仍共用固定 Docker 网关地址与网段，并发环境会在启动 gateway 时报 Address already in use|[CI 运行级 Docker 网络隔离](fixes/FIX354-ci-network.md)|compose.yaml|lab/test_gateway207.py|
