# 318 · 模型请求传输复用

`RoomMinutes` 与 `WishLinks` 原先在每次同步模型请求中新建 `HttpClient`，并各自重复端点、请求头、超时、请求体序列化和状态码检查。持续调用会重复创建工作线程与连接池对象，连接也不能在请求间复用。

现在 `ModelService` 持有一个共享客户端，统一设置 3 秒连接超时与禁止重定向，并通过 `post` 构造模型请求；非 200 响应在解析前转为异常。`RoomMinutes` 保留 45 秒请求超时，`WishLinks` 保留 50 秒请求超时，调用方原有 503 降级语义不变。

`ModelServiceTest` 用本机临时 HTTP 服务验证：两次顺序请求复用同一个 TCP 连接；503 响应在进入 JSON 解析前失败。`lab/model_transport318.py` 在常规 CI 中阻止同步模型路径重新创建独立客户端。它与 `mvn package` 中的 JUnit 测试一起防止契约回退。

本地验证：`ModelServiceTest` 2/2；完整 `mvn test` 143 项，0 失败，1 项因外部环境跳过；`check_fixes.py` 与 `preflight206.py` 通过。该改动只证明客户端复用与状态码边界，不宣称生产吞吐、真实模型服务稳定性或竞赛实测指标发生变化。
