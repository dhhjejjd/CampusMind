# CampusMind Android 0.13　内部验证包

推荐使用 Web 197-cloud 及之后版本。学生从首页、日程或小知进入「学习求助」，按 [Android 0.9 验收清单](Acceptance197.md) 核对语音、拍照、互助、回执和测验。运行 python -B lab/mobile197.py 检查隔离服务与安卓网络层。

## 保留的 0.7 能力与基础工具

本版从「日程」票夹或活动详情进入「工位分轮与回执」，见 [验收说明](Acceptance190.md)。需要 Web 189-cloud 或兼容服务，原票和签到流程保持不变。沿用第 177 批个人计划与票夹协议。第 180 批新增首页行程接续，见 Acceptance180.md。Android Java Views、Camera2、系统文档选择器和本地 ZXing。仅声明网络、相机、通知权限，摄像头为可选硬件。最低 API 26，目标与编译参考 API 34。使用内部签名，未进行应用商店或参赛匿名放行。

## 线上评审包

从仓库根目录运行以下命令。示例域名只用于离线检查构建，联调时换成团队提供的 HTTPS 根地址。

~~~powershell
python android/tools/bootstrap.py
python android/build.py --variant review --review-origin https://review.example.org
~~~

生成的 `android/CampusMind-review.apk` 使用独立应用 ID `app.campusmind.mobile.review` 和本机测试签名。首次打开直接显示体验账号登录页。认证成功后若日程读取失败，可点「重新加载」复用本次会话。评审包固定使用匿名展示和 HTTPS 地址，标准包继续使用下方的校园配对流程。

GitHub Actions 的 Android 检查会在隔离模拟器上安装评审包和专用检查包。使用 `python android/tools/device_build.py --review` 构建检查包，检查首次登录、历史站点设置、断网重试和合成待办。跨端回执使用 `python -B lab/mobile245.py --isolated --https --browser`，需要已构建的 WAR、Tomcat、H2 和 Chromium 浏览器。Android JVM 客户端通过临时 HTTPS 服务登录并确认换场，模拟回执写入后响应丢失，核对客户端只提交一次。浏览器通过回环地址读取同一临时数据库中的回执和新地点。证书和域名映射仅用于本次 JVM 测试。

公网联调前，用 `python -B lab/mobile243.py --review-origin <团队测试HTTPS根地址>` 检查证书、域名和公告板接口。若已安全注入专用学生账号的 `CM_USER` 和 `CM_PASSWORD`，追加 `--student` 验证登录、日程及待确认换场。检查结束后退出会话，保留待确认任务。

正式评审构建追加 `--release`。在受控环境中提供 `CAMPUS_REVIEW_ORIGIN`（与命令行地址一致）、`CAMPUS_REVIEW_KEY`（团队 PKCS12 文件，别名为 `demo`）及 `CM_BUILD_PASS`。构建产物为 `android/CampusMind-review-release.apk`。构建结束核对证书和 APK 的 SHA-256。用正式地址和体验账号在真机上验证登录、换场及网页回执后再提交。

## 连接与操作

仅安装 CampusMind.apk 即可。客户端需要已有校园后台。现场调试时保持电脑预览服务在线，先在本人授权的测试机启用 USB 调试，确认电脑连接授权，再从解压目录运行。多设备时对每台分别使用 adb -s 选择序列号。

~~~powershell
adb devices
adb install -r android/CampusMind.apk
adb reverse tcp:18088 tcp:18088
adb shell am start -n app.campusmind.mobile/.Main
~~~

首次使用请在“连接校园”中配对。管理员运行 python -B lab/mobile243.py --poster https://school.example new-site.png，将示例换成学校已部署且证书受信的根地址，通过学校官方渠道单独分发地址核对码。学生扫描连接码或手工输入地址，输入核对码后选择“核对并连接”。登录前显示已选择地址。测试机选择“本机调试连接”中的数据线方式使用 http://127.0.0.1:18088。没有 USB 转发时该地址指向手机自身。标准模拟器可用 http://10.0.2.2:18088。其他服务须使用受信任的 HTTPS 根地址。不自动跟随重定向。会话仅在内存中保存，请勿向第三方输入账号。USB 调试结束可执行 adb reverse --remove tcp:18088。

1. 学生打开「日程」查看票夹。已确认活动进入「电子票与签到」。个人票到时自动申请短码，公共码模式点「打开相机」，对准签到员的投屏，核对入口后再确认。此前已签到时可查看回执。
2. 签到员从「核验」进入服务端授权场次，个人码场次核对到场人后确认，公共码场次主动开启展示。公共码可能被转发，不能单独证明本人到场。停止展示会隐藏图像，已发出的码仍受服务端原有有效期和撤销规则约束。
3. 学生从活动详情报名或进入候补。收到邀请后核对席位与截止时间并确认，取消需二次确认。若网络中断，重新读取日程或签到记录后再决定下一步。
4. 在「我的」进入隐私库，选择有权使用的测试文件，核对名称与服务后上传，再刷新查看索引和引文。删除前确认版本。详见 Library.md。
5. 「我的」或「查看个人提醒」可手动开启本次登录的提醒。前台每 30 秒查待办。学生首页每分钟及返回时核对计划，后台暂停。通知不展示标题或正文。详见 Notifications.md。
6. 手机小知沿用学生端云端授权问答，未将其他角色的 Web 助手迁入原生界面。系统日历由本人核对保存。聊天草稿在登录期间切换页面时保留。

## 手机接续网页端计划

学生登录后，从「首页」「日程」或「我的」进入「我的计划」。每次打开和手动刷新都重新验证身份，读取网页端保存的计划及活动快照。时间使用北京时间。点开场次详情可对照原安排和当前场地、时间、票据或候补状态。优先展示服务端对改址、步行、缓冲、已接受岗位与持票冲突的判断。可看到计划锁定、预留分钟和避开台阶偏好。首尾相接不算重叠，但未必能及时跨馆。若审查结果缺失、过期或涉及场次跨版本，明确提示未完整核对，退回本机的时间交集检查。未读取课表和设备日历。报名开放仅说明最近一次核对的状态，余位并未锁定。

在详情中选择「从计划中移除」，核对标题、时间、地点及剩余场次后点「确认移除」。保留场次沿用网页端保存时的地点、时间和版本，不覆盖原安排。已开始、下架或改址的其他场次不妨碍移除。选中锁定场次时，确认框提示该场将同时解除锁定。计划页面没有报名、退票或取消候补操作。只移除最后一场会清空计划。多人设备请先退出再切换账号。

应用提交 preserve=1、当前计划版本和保留场次原始版本。旧服务不支持原样保留时禁用移除。冲突后重新读取，网络异常不会重放写请求。确认窗口在应用转入后台时关闭，返回后请刷新再操作。登录和计划仅在进程内使用。服务端已有的报名或电子票可返回日程查看。

## 继续处理待办

以学生本人登录，首页优先显示临近截止的候补或换场任务。日程列出全部待办。即使应用进程已被关闭，重新登录仍按服务端最新安排恢复。点开任务时若网页已经确认，手机会重读并停止旧操作。切换账号不会沿用他人待办。选择“确认新地点”只发送已知悉回执，不会代签或写入系统日历。详见 docs/NEXT245.md。

## 工位分轮

已报名或已签到的学生在日程或详情页点击「工位分轮与回执」。每人仅答复自己的意愿。确认后核对轮次、原签到窗口、工位和回执，按原票进入签到。页面显示「分轮安排已失效」时请重新核对票夹。原生客户端支持工位分轮，手机与网页均可核对场地变更通知。

## 改址与退票

「日程」和详情显示待回执的新地点。请在手机场次详情或网页端核实并确认，手机端移除计划不会替你确认改址。已写入系统日历的旧地点需要手动更新。

从活动详情选择「取消报名」「退出候补」「放弃预留席位」或「确认候补席位」，核对场次、地点和时间后确认。已开始但尚未结束的场次仍按服务端权限办理，结束时刻起关闭。候补还受邀请到期时间约束。已签到者不可退，队长须先完成队伍处理。操作前会重读票据和场次，变更后请重新核对。旧服务缺少新版权限标记时禁用这些操作。

## 回归和构建

Windows、JDK 17 或 21、Python 3.10+。设置 JAVA_HOME 和私有目录 CAMPUS_ANDROID_TOOLS，默认工具目录 ~/.campusmind-android-tools。下载脚本校验哈希。首次构建生成本机测试证书，仅在私有工具目录保存。换机生成的签名无法直接覆盖原包，请使用独立测试机。私钥与账号未随包提供。

~~~powershell
python android/tools/bootstrap.py
python android/build.py
python android/tools/device_build.py
python android/tools/check174.py --apk-only
~~~

上述 --apk-only 检查运行合成 JVM 回归、验签以及 Manifest 与 DEX 检查，不连接日常预览。重跑本次计划联调请在完整后端工程根目录执行 python android/tools/lab176.py，需已有 target/ROOT.war、Tomcat、H2 和 psutil，无需云端模型。它会在两个随机回环端口启动临时 Tomcat，共享临时 H2，用合成账号测试。Android 源码压缩包不包含后端或数据库。详见 Acceptance177.md。第 190 批工位回执复测用 python -B lab/rounds190.py，需在完整工程中执行。打包工具为 python android/tools/pack190.py，默认写入 android/dist190。

第 174 批旧版回归另行执行。全部后端联调需在原工程根运行下列命令，具备 target/ROOT.war、数据库建表脚本、Tomcat 10.1.34、H2 2.2.224、Python psutil 和安装了 ai-service 所需依赖的解释器。自定义路径通过 CM_TOMCAT、CM_H2、CM_LIBRARY_PYTHON 设置。测试脚本使用临时库、随机回环端口、合成账号，完成后关闭自建进程。不要对日常预览手动执行测试写操作。

~~~powershell
python android/tools/check174.py --fresh
~~~

### 在专用真机执行登录界面检查

本步骤只在测试设备上执行。独立测试程序会启动并重置测试应用的当前界面。主 APK 与检查 APK 签名必须相同。无须填写真实身份资料。

~~~powershell
adb install -r android/CampusMind-check.apk
adb shell am instrument -w app.campusmind.mobile.check/.Check
~~~

预计出现 PASS login, registration, return, empty form, secure window, synthetic next card。该测试检查冷启动、表单切换、账号输入隔离、空表单、安全窗口和使用合成数据渲染下一场卡片。摄像头识别、拍摄方向、断网、拒权、后台恢复、系统通知、日历和无障碍须单独真机验证。不要把 JVM 编译结果或预期结果当作真机测试通过。

## 第三方依赖

ZXing core 3.5.3 使用 Apache License 2.0，见 ZXing-LICENSE.txt。构建工具 aapt2 8.7.3、R8 8.7.18、apksig 8.7.3、Robolectric Android 14 编译参考和 org.json JVM 测试包来自 Google Maven 与 Maven Central，版本、来源及固定摘要见 tools/bootstrap.py。没有把私有配置、服务端模型密钥、账号文件和云端客户端 SDK 打入发行包。


### Android 多主机连接说明

- 正式学校地址只能使用 HTTPS，可通过连接码或手工输入根地址配对。
- USB 调试和模拟器调试仍可从“本机调试连接”进入，地址由用户输入，默认快捷项只提供回环地址。
- 明文 HTTP 不开放给局域网地址，这是 Android 的网络安全策略要求。跨设备联调请为测试服务配置 HTTPS，或使用 USB reverse / 模拟器 `10.0.2.2`。
- 应用不会把某台电脑的 IP 写入正式连接配置。站点切换前会重新探测 `/api/board`，失败时保留原站点。

本轮已通过 JVM SitePair QR、地址、重定向和响应上限回归，并重建 APK。未连接真实 Android 设备，HTTPS 双主机和现场 Wi-Fi 仍待验证。
