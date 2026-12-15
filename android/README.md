# CampusMind Android 0.2 · 参赛工程验证包

原生 Java Android Views，系统网络与 JSON API，无 WebView。最低 API 26，目标 API 34。仅申请 INTERNET。调试自签包用于内部评测，未经设备兼容性和分发审查。

## 构建及运行

Windows，Python 3.10+，JDK 17 或 21。JAVA_HOME 指向 JDK。可用 CAMPUS_ANDROID_TOOLS 指向本机私有工具目录，默认 D:/CampusMindTools。该目录含本机演示签名材料，严禁分发。构建须在当前目录运行。

1. python tools/bootstrap.py 从 Google Maven 获取 aapt2 8.7.3、R8 8.7.18、apksig 8.7.3，从 Maven Central 获取 Robolectric Android 14 编译参考库及 JVM 测试用 JSON 库。校验固定 SHA256。工具库均不打入应用。
2. python build.py 生成 CampusMind.apk 并检查 v2、v3 签名。使用独立命令行构建，未使用 Android Studio、Gradle 或 Compose。
3. 测试机在用户同意并启用 USB 调试后执行 adb install -r CampusMind.apk 和 adb reverse tcp:18088 tcp:18088。应用默认访问 http://127.0.0.1:18088。标准模拟器可改用 http://10.0.2.2:18088，远程服务必须使用经授权 HTTPS 根地址。服务须单独启动。
4. 用测试账号登录。浏览活动、打开详情，查看日程。报名会写入真实服务，限专用测试数据。小知仅供学生，每次发送先提示云端授权。退出账户后清空内存状态。
5. tools/Probe.java 使用同一 Api.java，需设置 CM_USER、CM_PASSWORD 为本地专用测试账号，与 json.jar 一同在 JVM 编译执行。登录后执行会话续期，读取待办、当前身份、活动、票夹及模型配置，最后退出。

## 已核验与边界

已在 Windows 编译、验签、检查 Manifest，并通过 JVM 对本地服务执行登录与只读接口联调、注销。没有真机或模拟器测试证据。安装、UI、网络切换、注册、报名和模型对话、辅助功能均待 Android 端验证。日程显示未结束的参与记录。支持调用系统日历编辑器，由本人决定保存。会话仅驻内存，网络请求按需续期，失效须重新登录。

后续补齐票码与扫码、候补确认、知识库、系统通知、导航、跨设备任务、无障碍和深色模式。匿名分发前必须同时配置匿名后端与媒体，普通业务数据不保证匿名。不得直接向评委展示个人账号资料。
