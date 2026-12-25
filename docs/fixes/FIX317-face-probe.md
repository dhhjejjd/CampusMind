# 本机刷脸能力探测失败关闭

## 触发条件

本地集成运行启用了 `campus.local=true`，但既没有设置 `CAMPUS_AI_URL`，Tomcat 配置目录也没有 `library.port`。这是没有配置 AI 服务的正常浏览器回归环境。

## 根因

2026-12-22 的 `fix(317)` 允许本地模式在无 Redis 时检查刷脸能力，但同时把原本的本地短路改成了直接访问 AI 服务。缺少本地配置时，`/api/face/prepare` 会尝试连接默认的 `ai-service:8000`。连接失败会让接口返回 500，或在校验等待时间内没有响应；前端契约要求接口以 200 返回 `{"state":"unavailable"}`，以便关闭摄像头并保留密码登录。

## 改动

- `AiGateway` 记录是否显式配置了 `CAMPUS_AI_URL` 或本地 `conf/library.port`。
- `AiController.available()` 在没有本地 AI 配置时直接返回不可用，不发起网络连接。
- 能力探测遇到连接异常、超时、非 2xx 或无效 JSON 时统一失败关闭为不可用，不向登录入口暴露异常。
- 新增 `AiControllerTest`，覆盖连接失败、畸形 JSON、未就绪和 503 响应对照。

## 复测

- `AiControllerTest` 2/2、`FaceDeviceTest` 4/4。
- 本地隔离双节点回归 `lab/entry183.py` 的 1366/390/320 刷脸入口检查输出 `PASS`，确认返回不可用、未请求凭据、未调用摄像头且可回退账号登录。
- GitHub Actions 继续执行完整 `lab/entry183.py` 及既有双节点回归。

## 边界

本次验证的是未配置或不可达 AI 服务时的失败关闭行为，不等于验证真实人脸登记或核验准确率。摄像头合成契约和真实设备仍需由原浏览器及 Android 真机回归分别证明。
