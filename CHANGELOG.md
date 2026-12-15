# CampusMind 版本记录

本仓库用于团队私有开发，含校区资料。正式比赛材料应单独匿名构建和复核。仅存源码、项目静态资源、必要配置、说明和测试。应用签名、测试账户密码、数据库、模型、构建产物、原始测试日志和研究账本留在开发机。

## batch-178 · 2026-12-15

[精确时段和私人日历](docs/NEXT178.md)　小知结合出发、到达、校内场馆及本机忙碌时段筛选。本人确认后可在标签页内保留日历。

## batch-177 · 2026-12-15

[验收记录与迁移提示](docs/NEXT177.md) · Web 177-cloud / Android 0.5。新增计划风险核对与保留原快照的局部写入。锁定和避阶策略随计划同步。取消、候补确认统一按最新身份与票据状态复核，旧端继续兼容。新增 4/6/20 场、跨午夜、迟到和旧确认回归。仅限内部使用。

## batch-176 · 2026-12-15

Web 176-cloud 与 Android 0.4（versionCode 4）。沿用个人计划表，无需数据库迁移。

- 学生首页检查已保存计划。小知优先保留原有活动，列出变化及原因，确认前再次核对版本。手机支持同步读取与确认移除，旧页面不能覆盖新版。
- 修复个人计划、愿望墙和找搭子首次进入未读数据的问题。修正地图页标题、三维标签及总馆附近参考点，按 OSM 数据绘制跑道轮廓。东馆无可靠定位，不开放路线。
- [接口与验收](docs/PLAN176.md) · [地图依据](docs/MAP176.md) · [移动端边界](android/Acceptance176.md)

## batch-175 · 2026-12-15

Web 175-cloud，Android 仍为 0.3。没有新建业务表或替换现有账号。

- 学生小知把本轮行程条件交给已授权的 DeepSeek 解析。在浏览器合并追问、核对票夹和校园步行路网，支持比较方案、锁定、换场和手动排除忙碌时段。未授权时可用规则筛选。
- 修改个人计划前重新读取活动数据，确认替换后送出计划与场次版本并回读。报名仍需单独预览和确认。
- 调整手机端标题与操作区。Vite 按本次入口文件生成 WAR 版本清单。
- [协作交接](docs/HANDOVER.md) · [复核步骤、发现及限制](docs/AGENT175.md)

## batch-174 · 2026-12-15

Web 173-cloud，Android 0.3，versionCode 3。

- 学生电子票、签到员核验、公共码展示、原生 Camera2 识别、候补确认、个人资料库及前台通知。
- 临时 H2 双 Tomcat 联调覆盖连续三轮换码、并发重复签到、回执、入口统计与候补。个人资料使用单节点便携服务验证。真机相机、通知和原生界面尚待测试。
- [移动端构建说明](android/README.md) · [专项验收与局限](android/Acceptance174.md) · [竞赛要求](competition/rules.md)

## batch-173 · 2026-12-15

Web 173-cloud，Android 0.2。首次建立 Git 历史时以现有 Web 源码和第 173 批归档中的 Android 源文件重建。归档内 Main.java、Api.java 及本机留存 APK 与原账本摘要一致。不能由该快照推断早期分工、开发时间或参赛资格。

## 获取与复验

~~~powershell
git clone https://github.com/dhhjejjd/CampusMind.git
Set-Location CampusMind
git log --oneline --decorate -10
git diff --stat batch-173..batch-174
~~~

全新检出应先按 [工程说明](README.md) 运行 npm ci、npm run build 和 mvn -B package。Android 按构建说明先生成两个 APK。仓库排除了 work 目录，复核完整联调需配置临时实验环境并执行 python android/tools/check174.py --fresh，网页预览应已在本机 18088 启动。单独分发的移动工程压缩包另含脱敏测试结果，可直接运行其中的本地校验步骤。

## 版本约定

- main 保存可回溯的批次。后续变更按功能提交，验收时同步更新本页并创建 batch-编号 附注标签。不要移动已发布标签。
- 用 git switch --detach batch-173 在独立副本检查旧版。开发机已有数据和应用签名不随 Git 回退。
- 首次归档仅执行本机核验，提交记录标有 [skip ci]。后续正常推送仍按 .github/workflows/ci.yml 运行。以 v 开头的标签关联镜像发布，请只在明确安排发布时使用。
- 上传前审查 git diff --cached，排除密钥、隐私文档和账户文件。GatewayPolicyTest 中的 JWT 是用重复字符模拟签名的脱敏测试样本，扫描时需按具体位置复核，保留其他规则。
