# 320 · 云端模型传输统一

`StudentChat`、`WorkAssistant`、`HelpDiagnosis`、`NoticeDraftController` 与 `JourneyIntent` 原先各自持有 `HttpClient`，部分调用点还会从基础请求重新构造 15 秒超时请求。这使连接池和超时策略分散在五处，流式与普通响应也走不同入口。

现在 `CloudGateway` 持有一个共享同步客户端，统一使用 3 秒连接超时并禁止重定向。调用方通过 `request` 指定 75 秒默认超时或 15 秒短超时，再经 `sendString` 或 `sendStream` 发送。普通响应统一按 UTF-8 解码，学生聊天的 SSE 路径继续使用 `InputStream` 并保留逐行解析。非 200 状态码仍由原调用方处理，`WorkAssistant` 的连接超时由 2 秒变为共享的 3 秒，其余端点、请求体、超时与降级语义不变。

`CloudGatewayTest` 使用本机临时 HTTP 服务，先发送字符串响应再读取流式响应，验证两者复用同一 TCP 连接、503 与 429 状态码原样返回且响应正文可读。`lab/cloud_transport320.py` 在常规 CI 中阻止五个调用方重新创建客户端、请求或响应处理器。该测试证明客户端复用和传输契约，不表示真实模型服务的吞吐或端到端时延发生变化。

本地验证：`CloudGatewayTest` 1/1；完整 `mvn test` 156 项，0 失败，1 项因外部环境跳过；传输、模型复用、Agent 契约、根目录与纠错索引门禁通过。暂存后的 `preflight206.py` 通过，匿名候选仍保持人工 `BLOCKED`。
