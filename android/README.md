# CampusMind Android 0.4　内部验证包

适配 已部署个人计划服务的 Web 端。Android Java Views、Camera2、系统文档选择器和本地 ZXing。仅声明网络、相机、通知权限，摄像头为可选硬件。最低 API 26，目标与编译参考 API 34。使用内部签名，未进行应用商店或参赛匿名放行。

## 连接与操作

仅安装 CampusMind.apk 即可。客户端需要已有校园后台。现场调试时保持电脑预览服务在线，先在本人授权的测试机启用 USB 调试，确认电脑连接授权，再从解压目录运行。多设备时对每台分别使用 adb -s 选择序列号。

~~~powershell
adb devices
adb install -r android/CampusMind.apk
adb reverse tcp:18088 tcp:18088
adb shell am start -n app.campusmind.mobile/.Main
~~~

测试机打开后用默认地址 http://127.0.0.1:18088。没有 USB 转发时该地址指向手机自身。标准模拟器可用 http://10.0.2.2:18088。其他服务须使用受信任的 HTTPS 根地址。不自动跟随重定向。会话仅在内存中保存，请勿向第三方输入账号。USB 调试结束可执行 adb reverse --remove tcp:18088。

1. 学生打开「日程」查看票夹。已确认活动进入「电子票与签到」。个人票到时自动申请短码，公共码模式点「打开相机」，对准签到员的投屏，核对入口后再确认。此前已签到时可查看回执。
2. 签到员从「核验」进入服务端授权场次，个人码场次核对到场人后确认，公共码场次主动开启展示。公共码可能被转发，不能单独证明本人到场。停止展示会隐藏图像，已发出的码仍受服务端原有有效期和撤销规则约束。
3. 学生从活动详情报名或进入候补。收到邀请后核对席位与截止时间并确认，取消需二次确认。若网络中断，重新读取日程或签到记录后再决定下一步。
4. 在「我的」进入隐私库，选择有权使用的测试文件，核对名称与服务后上传，再刷新查看索引和引文。删除前确认版本。详见 Library.md。
5. 「我的」或「查看个人提醒」可手动开启本次登录的提醒。前台每 30 秒查询，恢复时补查，后台暂停。通知不展示标题或正文。详见 Notifications.md。
6. 手机小知沿用学生端云端授权问答，未将其他角色的 Web 助手迁入原生界面。系统日历由本人核对保存。聊天草稿在登录期间切换页面时保留。

## 手机接续网页端计划

学生登录后，从「首页」「日程」或「我的」进入「我的计划」。每次打开和手动刷新都重新验证身份，读取网页端保存的计划及活动快照。时间使用北京时间。点开场次详情可对照原安排和当前场地、时间、票据或候补状态。时间冲突只核对计划场次、持票场次和未过期的候补邀请，首尾相接不算重叠。未计算值班、通勤、课表和设备日历。报名开放仅说明最近一次核对的状态，余位并未锁定。

在详情中选择「从计划中移除」，核对标题、时间、地点及剩余场次后点「确认移除」。若保留场次有更新，确认框会列出将同步的新安排。其余场次已经开始或不可用时会阻止整份改写。计划页面没有报名、退票或取消候补操作。只移除最后一场会清空计划。多人设备请先退出再切换账号。

应用提交当前计划版本和保留场次的版本号。冲突后重新读取，网络异常不会重放写请求。确认窗口在应用转入后台时关闭，返回后请刷新再操作。登录和计划仅在进程内使用。服务端已有的报名或电子票可返回日程查看。

## 回归和构建

Windows、JDK 17 或 21、Python 3.10+。设置 JAVA_HOME 和私有目录 CAMPUS_ANDROID_TOOLS，默认工具目录 D:/CampusMindTools。下载脚本校验哈希。首次构建生成本机测试证书，仅在私有工具目录保存。换机生成的签名无法直接覆盖原包，请使用独立测试机。私钥与账号未随包提供。

~~~powershell
python android/tools/bootstrap.py
python android/build.py
python android/tools/device_build.py
python android/tools/check174.py --apk-only
~~~

上述 --apk-only 检查运行合成 JVM 回归、验签以及 Manifest 与 DEX 检查，不连接日常预览。重跑本次计划联调请在完整后端工程根目录执行 python android/tools/lab176.py，需已有 target/ROOT.war、Tomcat、H2 和 psutil，无需云端模型。它会在两个随机回环端口启动临时 Tomcat，共享临时 H2，用合成账号测试。Android 源码压缩包不包含后端或数据库。详见 Acceptance176.md。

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

预计出现 PASS login, registration, return, empty form, secure window。该测试只检查冷启动、表单切换、账号输入隔离、空表单与安全窗口。摄像头识别、拍摄方向、断网、拒权、后台恢复、系统通知、日历和无障碍须单独真机验证。不要把 JVM 编译结果或预期结果当作真机测试通过。

## 第三方依赖

ZXing core 3.5.3 使用 Apache License 2.0，见 ZXing-LICENSE.txt。构建工具 aapt2 8.7.3、R8 8.7.18、apksig 8.7.3、Robolectric Android 14 编译参考和 org.json JVM 测试包来自 Google Maven 与 Maven Central，版本、来源及固定摘要见 tools/bootstrap.py。没有把私有配置、服务端模型密钥、账号文件和云端客户端 SDK 打入发行包。

