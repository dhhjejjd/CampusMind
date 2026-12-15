# Android 个人隐私库

从个人中心进入「我的隐私库」。列表每页八条，显示当前账号的 personal 分区，排除回收站。按名称、标签、文件夹筛选，点击文件名可核对版本、索引状态和占用字节。占用量包含历史版本。页面不保存文档到本地文件，刷新按钮主动获取最新状态，离线时无需提交重复写入。

## 使用与边界

1. 使用系统文件选择器选择一份授权文件。仅在确认上传后读取内容并发送至当前服务。允许 PDF、DOC、DOCX、XLS、XLSX、TXT、MD，单份大小不超过 8 MiB。文件选择使用临时 URI 授权，无需全盘权限。
2. 上传返回受理回执后刷新列表。索引完成时打开「查看引用与原文」，按每组四段浏览服务返回的原文及位置。每段需同时匹配文档 ID 和版本。上限为 100 段，不能替代完整原文下载，也不代表已运行生成式问答。
3. 删除需再次确认，使用当前版本提交永久删除。冲突时重新读取列表，网络异常后先核对，再决定是否重新操作。回收站、历史版本下载及索引重试仍使用网页端。
4. 服务地址使用受信任的 HTTPS，HTTP 仅用于允许的本机调试地址。文件名按服务端现有契约在上传 URL 查询参数中传送，应使用不包含个人信息的名称，部署时禁止代理记录查询参数。正文和身份令牌不应进入日志。仅应用内的静态检查不能保证外部服务安全。
5. 真机应检查文件选择取消、屏幕旋转后恢复、超限文件、后台切回、拒绝授权及丢失网络。未执行的实机项目需单独记录。Android 端目前只读预览索引片段，不提供离线文档缓存或断点续传。

## 契约

服务端入口见 AiController.java 和 ai-service/app.py。GET /api/knowledge 返回数组。GET /api/knowledge/personal/{id}/preview 返回 sources 数组。PUT /api/knowledge/personal/{id} 发送二进制文件，新 UUID 对应 expectedVersion=0。DELETE 使用 expectedVersion 并核对响应文档及版本。写操作接受 HTTP 200 或 202，受理后仍需单独核实最终状态。客户端复用 Api.renewIfDue 和当前登录凭证。所有者由服务端身份决定。

## 合成接口验证

在项目根目录运行以下 PowerShell，JDK 17，测试使用独立临时目录。JSON_JAR 指向本地 JVM 测试用 org.json 实现，不装入 APK。

~~~powershell
$dest = Join-Path $env:TEMP ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dest | Out-Null
javac --release 17 -proc:none -encoding UTF-8 -cp $env:JSON_JAR -d $dest android/src/Api.java android/src/LibraryApi.java android/tools/LibraryProbe.java
java -cp "$dest;$env:JSON_JAR" app.campusmind.mobile.LibraryProbe
~~~

默认模式仅在回环随机端口启动合成接口，覆盖个人分区及回收站过滤、搜索、引用文档和版本核对、上传和删除格式、令牌刷新、无权限、版本冲突、服务不可用、非法文件名及大小边界。此验证不运行设备界面。

仅当指定服务为独立空白测试实例且账号为专用学生测试账号时，才可附加 --isolated。环境变量 CM_BASE 为独立回环 HTTP 地址，CM_USER 与 CM_PASSWORD 由本机安全注入。禁止对真实业务服务运行。该模式写入随机标识的合成 Markdown 文件，验证索引和引用，检查错误版本删除被拒绝，最后只移除本次新建文档并核对列表。列表不再展示仅证明 API 结果，不能据此推断全部异步索引副本已清除。
