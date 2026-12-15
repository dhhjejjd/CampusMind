# CampusMind Next · 198　排班回放、移动联调与试点放行

[协作手册](HANDOVER.md)

第 198 批用同一个 WAR 复跑求助至复测，补齐同预算对照、离线验收页和两类试点工具。

## 先看证据

下载私有仓库的 batch-198，离线打开 [复核页](acceptance198/index.html)。点击四个条件，右侧显示各自对应的浏览器截图。这里的学生、时段和预约都是临时服务中的合成案例。页面不发送网络请求，也不触碰正常票务。截图可能来自不同案例，不能据此拼成同一学生的效果记录。

|入口及要求|代码、自动化与观察|结论范围|
|---|---|---|
|192　学生确认疑点|HelpDiagnosis、StudyHelp、lab/help192.py。模拟错误建议改为转场问题，取消或撤回、跨人访问、重复提交与刷新均检查|本版回归使用无云环境。第 192 批 DeepSeek 单独抽查 3 个自编问题，3 个符合预期，不能代表准确率|
|193　短讲|PeerStudy、lab/peer193.py。两台临时 Tomcat 竞争同一名额，一次 200 一次 409。保留到期、拒绝释放、撤权、双端回读|同一 H2，不等同生产主从部署|
|194　独立练习|StudyLab、lab/study194.py。并发提交首答仅一次有效；讲解者无权看学生作答。学生可登记试讲申请，仍需人工核准|合成时间；未检验题目等难或真实次日保持率|
|195　小班筹备|Demand、lab/demand195.py、lab/benchmark198.py。10 人按两个疑点各登记两次，共 10 条。授权后分别显示两个区间，撤回后先剩一类再全部隐藏。双社团只建一份草稿|按学生自选主题，未自动归并。标题匹配不保证余位。小组区间无法消除跨时段推断风险|
|196　场地改变|MixPlanner、lab/mix196.py。六人八票，正常双场覆盖六人，失去 B 后四人，补线上回到六人，一人拒绝后五人。默认隐藏精确人数与个人决定|无实际占位。可见明细只在本地 H2 合成演示开关下测试|
|197　Android 0.9|lab/mobile197.py、[真机测试表](../android/Acceptance197.md)。测试回执丢失、对象失效、换号、首答与合成 21/29 小时窗口。签名使用内部测试证书|JVM 网络层和离线状态检查，不是实机测量。语音质量、相机和弱网不作实测承诺|
|198　试点与投入|[试点协议](PILOT192.md)、[收表规则](PILOT198.md)、[空白模板](acceptance198/pilot-blank.json)、[空表输出](acceptance198/no-data.json)、[算法对照](acceptance198/replay.json)|11 个分析测试通过。当前 NO_DATA，未招募或收集真人资料|

## 三分钟答辩演练

- 0–40 秒。学生从“哪一步没想通”发起。区分“首尾相接算不算重叠”和“来不及走过去”。先改选择再确认，私密求助与参与统计分开授权。
- 40–100 秒。组织者先找已有公开场次。在离线页撤去 B 场，打开短讲并让一人拒绝，指出授权与票务的界线。现场网络可用时用独立合成实例核验撤回后旧请求被拒绝。
- 100–145 秒。展示预约、讲解提示和一次答错。给评委看错题的原始反馈，说明不能通过刷新覆盖成绩。复测使用标注为模拟的提前准备记录。
- 145–180 秒。打开同预算对照，指出覆盖更多需要什么条件，展示公平反例。手机真机和真人回访未验收前，只展示网页和安装包检查记录。

## 同一份样本，两种预算

1,024 组、4,503 项独立合成需求，先到先得覆盖 2,745，原双场 2,678，不限授课分钟的混合方案 2,943。与原双场相比，不限时版本多用 4,755 分钟。逐例以原双场的时间为上限，混合覆盖 2,682，用时 56,700 分钟，原双场用时 59,040 分钟。4 组多覆盖，1,020 组持平。基线本身是可行选项，因此没有覆盖下降的样本。原双场用时为零的 279 组也保留在分母。限时枚举是独立评估脚本的能力。

第 76 例 B 场关闭，A 有两个位置，线上可接三人。预算内可以把线下改成一次短讲，覆盖从二变三，但受益者可能变化。另一反例中，先来的两名学生只能参加 B，后来的两人只能参加 A，两场互斥。求解器平局偏向 A，因此未保证按等待时长公平。不能据此自动替换真实预约。没有引入校外路程和私人日历。

## 复现与部署

先读 [交接手册](HANDOVER.md)。在独立构建副本运行，环境需要 Java、Maven、Python 与 psutil、Node、Chromium、Tomcat 10.1、H2 2.2.224。配置 CM_TOMCAT、CM_H2、CAMPUS_BROWSER 与 CAMPUS_ANDROID_TOOLS。内部 Android 构建另需本机工具与独立签名，签名文件不提交。不要把临时账号或测试开关带到日常服务。

~~~sh
npm ci
npm run build
mvn -B clean package
python -B lab/wishes191.py
python -B lab/help192.py
python -B lab/peer193.py
python -B lab/study194.py
python -B lab/demand195.py
python -B lab/mix196.py
python -B lab/mobile197.py
python -B lab/benchmark198.py
python -B lab/replay198.py
python -B lab/pilot198.py self-check
python -B -m unittest discover -s lab -p test_pilot198.py
node lab/evidence198.cjs
python -B lab/check_fixes.py
~~~

自建本地环境需保留完整工程。可将本次 ROOT.war 放在独立副本的 target 下。用空白临时目录和独立端口，私密配置单独提供，未配置时可手选问题。以下示例在项目根 PowerShell 执行，勿复用已有库或端口。

~~~powershell
$test = Join-Path $env:TEMP ("cm-" + [guid]::NewGuid())
$env:CAMPUS_SECRET_DIR = Join-Path $test "unconfigured"
python local_run.py --tomcat "$env:CM_TOMCAT" --h2 "$env:CM_H2" --data "$test" --port 18197 --rmi-port 31197 --rmi-service-port 32197
~~~

正式数据库先备份并在副本对照 init.sql、lab/wishes.sql、lab/study-help.sql。未核实真实 MySQL 复制、容量、密钥、保留期限和回滚前不得切流。Web 预览站保留原数据和配置，仅更新已测 WAR。回滚须恢复之前的 WAR 和同一服务配置，保留新增表以免丢失记录。

## 测量与许可

- Windows 11、Ryzen 7 7840HS、HotSpot 21，代码以 Java 17 为目标。Maven 首轮 70 通过，缺少空图数据库而跳过 1 项。通过 CM_NEO_LIB 指向 Neo4j Community 2026.08.1 的 lib，CM_MVN 指向 Maven 3.9.16 可执行文件，运行 python -B lab/graph198.py，自动建立全新临时目录与随机回环端口。复跑 71 项全部通过，随即关闭清理。
- [HTTP 逐次记录](acceptance198/http.json) 为单机临时 H2 和 Tomcat，各接口预热 5 次，串行测量 60 次。本人进展中位 28.44 ms、P95 33.10 ms，社团汇总中位 30.83 ms、P95 55.30 ms。包含客户端序列化和解析。不代表公网吞吐或手机帧率。原始算法用时另见回放 JSON。
- [包摘要与回归摘录](acceptance198/run.json) 仅保留无凭据的合成测试输出。CI 配置已登记，执行证据来自本机。远端未跑 CI。
- [依赖清单](acceptance198/components.csv) 列 267 项，含网页非开发锁项、WAR 内实际 JAR、Android ZXing。运行 python lab/inventory198.py target/ROOT.war 新文件名.csv 再生成。JAR 缺声明时以文件摘要对照本机 Maven 包，沿父 POM 查找。声明线索不能替代授权审查。注意 GSAP、MySQL 连接器的具体条款。
- 团队实现疑点确认、授权、排班和回执逻辑。DeepSeek 为外部云服务，未分发模型或密钥。Android 语音依赖设备服务，照片仅本机手动转述。校园图片、校名标识、地图、原有模板、学生出镜、外部服务和第三方依赖均须分别归档授权或替换。当前仅作私有内部复核。

无真人结论。手机、正式数据库拓扑、资产授权与参赛匿名检查仍待完成。
