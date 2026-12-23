# CampusMind Next · 177　计划保留与票务时限

[协作手册](HANDOVER.md) / [移动端 0.5](../android/Acceptance177.md)

## 学生能看到什么

首页的已存计划、个人计划工作台及 Android 读取同一个风险评估。登录本人学生账号后，从首页选择「小知帮我重排」。勾选「避开已标注台阶」可重新计算，缺少路线时不拼接两段连续的行程。自然日不同且相隔至少四小时才会重新计算出发点，临近午夜仍检查转场。固定出行速度为每秒 1.2 米，未验证楼内步行或实际无障碍通行。

小知把三场新增额度与已保存场次分开，最多保存 20 场。超出日期、持票或已变更而不在候选中的条目默认保留原快照，并说明还要核对。锁定可以跨次保存。确认时核对移出、变更、新增和保留数量，另一个设备已经改动时拒绝旧写入。工作台仍有明确的整份替换与清空入口。保存个人计划、撤销报名和确认变更是不同操作。

正式票允许在 live 场次结束前、未签到且无队长约束时取消。有效预留还要满足邀请期限。手机和网页根据当前身份及服务端允许动作显示按钮。新版提交携带版本、票号、状态和过期时间，服务端在场次锁内复核。兼容旧接口时仍会按最新业务状态判断，但缺少旧版本字段的请求无法证明用户看到的是哪一版。

## 接续与上线

- 查看 [计划接口](../src/main/java/campus/service/PersonalPlan.java)、[路线与岗位](../src/main/java/campus/service/PlanReview.java)、[票务策略](../src/main/java/campus/model/TicketActions.java) 与 [局部更新](../ui/src/services/planPatch.ts)。GET personal-plan?review=1 返回 risks、liveVersions 和 reviewedAt。POST 采用 revision，preserve=1 表示仅保留按原顺序选定的旧项，混合写入使用 preserveIds 与有序 versions。
- 表结构不变。个人计划 payload 从数组兼容读取，成功写入时改为含 saved、gap、avoidSteps 和 lockedIds 的对象。正式双节点升级须先留存受控数据备份，同步切换所有读写节点。存在新版记录时不可直接回滚到只读旧数组的程序，应先停写，校验并导出 saved 及独立偏好备份，使用兼容读取器。禁止将备份提交到仓库。
- 在已安装依赖的独立副本执行 npm run build、mvn -B clean package、node lab/next177.cjs、python -B lab/check176.py。最后一项沿用前批入口，依赖 Edge、Tomcat、H2、Android 构建工具目录，使用一次性合成账号。Android APK 的签名和 JVM 专项见移动验收文档。
- [离线回归](../lab/next177.cjs) 核对 4、6、20 场，旧快照、锁定、避阶、跨午夜。JUnit [计划](../src/test/java/campus/PlanReviewTest.java) 与 [票务](../src/test/java/campus/TicketActionsTest.java) 覆盖变更与到期边界。浏览器测试的另一客户端由 HTTP 驱动，不能替代手机实拍。

## 验证范围

独立构建的 177-cloud 入口为 index-DnbGNitB.js，WAR 的 SHA-256 为 e75037abf2a3b669f59c43e9f656ee9cc6648c57d76d978ba1d0aec5d5a65202。JUnit 16 项通过，独立空 Neo4j 未配置而跳过 1 项。未验证生产 MySQL 主从、实体设备、实际步行和真人试点。
合成环境复验通过。浏览器确认前无写入，旧设备版本返回 409。两个 Tomcat 共享临时 H2，在 JVM 运行 Android 客户端类，复核改址、失去资格后的保留、跨节点移除与回读。另一学生计划、原票和人数均未改变。远端托管 CI 本批未触发。
