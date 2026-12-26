# CI 运行级 Docker 网络隔离

## 现象

`campus-delivery / integration` 在启动 `gateway` 时失败：

```text
Error response from daemon: failed to set up container networking: Address already in use
```

同一作业中的 MySQL、Redis、RabbitMQ、Neo4j、AI 服务和两个 Web 实例已经启动，失败只发生在绑定固定网关地址的容器上。

## 根因

上一轮只让 Compose 项目名按 GitHub 运行编号隔离，但默认网络仍固定为 `172.30.0.0/24`，`gateway` 仍固定占用 `172.30.0.10`。同一 Docker 守护进程上已有相同网段或地址时，即使项目名不同，新容器仍无法建立网络。

## 修复

- `compose.yaml` 的默认网络改为可由 `CAMPUS_SUBNET` 覆盖，移除网关固定 `ipv4_address`，由 Docker 在专用网段内动态分配地址。
- 后端只信任 `CAMPUS_TRUSTED_PROXY_IPS` 指定的专用网段，不再信任单个固定地址。默认仍为 `172.30.0.0/24`。
- 集成作业从 `GITHUB_RUN_ID` 推导一个运行级 `/24`，同时写入 `CAMPUS_SUBNET` 与 `CAMPUS_TRUSTED_PROXY_IPS`。项目名、网段和网关地址均随运行隔离。

## 验证

- `python -B -m unittest lab.test_gateway207`：验证不同运行编号得到不同网段、信任列表只包含本地回环与该专用网段，并拒绝无效运行编号。
- `python -B lab/audit344.py`：确认 Compose 不再固定网关 IP，默认信任范围仅为专用网段。
- `python -B lab/check_fixes.py`：确认纠错索引、实现和回归入口一致。

## 边界

本地没有 Docker 引擎，无法在本机创建真实容器网络。该修复的真实部署证据以随后重新运行的 GitHub `campus-delivery / integration` 作业为准。
