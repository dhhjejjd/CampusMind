# 319 · 剩余模型调用统一传输

`StudentIntent` 与 `PlanAssistant` 仍各自保存 `HttpClient`，并在调用点重复构造 `/api/generate` 请求的 JSON 序列化、请求头、超时和 body publisher。`ModelService` 虽已被 `RoomMinutes`、`WishLinks` 使用，但这两条路径仍会创建独立客户端对象与请求代码。

现在 `ModelService` 集中提供 `request`、`post`、`sendAsync` 三种入口：

- `StudentIntent` 改用共享客户端的 `post`，保留 45 秒请求超时和原有 503 降级语义。
- `PlanAssistant` 改用共享客户端的 `request` 与 `sendAsync`，保留可取消的异步请求、每秒数据库状态检查和动态超时上限。
- 共享客户端统一使用 3 秒连接超时并禁止重定向，HTTP 版本沿用 JDK 默认设置。`StudentIntent` 原来的 2 秒连接超时因此变为 3 秒，其余端点、请求体和降级路径不变。

`lab/model_transport318.py` 扩展为同时检查同步与异步调用者不再出现任何 `HttpClient` 或 `HttpRequest` 构造。`ModelServiceTest` 新增先同步 `post`、再异步 `sendAsync` 复用同一 TCP 连接的测试，原有同步复用与 503 状态测试保留。`sendAsync` 将状态码交回调用方，`PlanAssistant` 原有非 200 降级与每秒状态轮询保持不变。

本地验证范围覆盖客户端复用、请求构造、同步状态码边界与编译回归。本轮未新增 `PlanAssistant` 取消或权限轮询的独立 Java 测试，也不宣称真实模型吞吐、GPU 利用率或端到端时延发生变化。
