# 可迁移运行配置

CampusMind 的业务前端采用同源 API 路径（`/api/...`），部署到新主机或挂到反向代理时不需要重新编译前端，也不需要修改 JavaScript 里的地址。部署差异通过环境变量或启动参数注入。

## Windows 无 Docker 演示

```powershell
.\start-campus.ps1
.\start-campus.ps1 -Port 19088 -BindHost 0.0.0.0 -RmiHost campus-demo.local
```

`-Port`、`-BindHost`、`-RmiHost` 和 `-DataDirectory` 都是可迁移参数。对外访问时应设置 `CAMPUS_PUBLIC_HOST` 或 `CAMPUS_PUBLIC_URL`，不要把内网地址写进页面。

## Vite 开发

生产构建不依赖 Vite 代理。开发时如需把 `/api` 转到另一台后端，设置 `CAMPUS_UI_BACKEND` 或 `CAMPUS_BACKEND_URL`。未设置时 Vite 不创建代理，浏览器仍按同源路径请求，方便反向代理、远程开发容器和测试网段复用。

## 原生依赖

`local_run.py` 支持 `--bind-host`、`--rmi-host`，数据库、消息队列、缓存和图数据库地址分别由 `CAMPUS_PRIMARY_*`、`CAMPUS_REPLICA_*`、`CAMPUS_MQ_*`、`CAMPUS_CACHE_*` 和 `CAMPUS_GRAPH_URL` 提供。示例见 [`config/runtime.example.conf`](../config/runtime.example.conf)。

本地演示默认回环地址只是安全的开发默认值，不能作为生产部署地址。跨主机部署必须使用受信任的 DNS/HTTPS、网络访问控制和独立凭据。当前提交只验证了配置注入和本机冷启动，尚未替代真实多主机、TLS、移动端扫码配对和负载均衡验收。

本地刷脸/通行密钥的来源校验也随请求 Host 计算。若部署在反向代理后，显式设置 `CAMPUS_LOCAL_ORIGIN` 或 HTTPS 下的 `CAMPUS_PASSKEY_ORIGIN`，并让代理传递正确的 `Host`/`Origin`。这避免把 `localhost` 写死在认证逻辑中。

