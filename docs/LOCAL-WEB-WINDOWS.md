# Windows 本地网页演示

无需 Docker。项目自带便携 Tomcat、H2 和演示数据，推荐从仓库根目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\lab\open-local.ps1
```

脚本会先检查 `18088` 是否已有健康网页服务。已有服务时直接打开登录页，不会重复启动数据库或 Tomcat。没有服务时，脚本会在独立 PowerShell 窗口启动 `local_run.py`，等待首页返回 HTTP 200 后打开登录页。

登录地址是 `http://127.0.0.1:18088/#/login`。账号和演示数据沿用 `local-data`，脚本不会删除或重置数据库。

只检查服务而不打开浏览器：

```powershell
powershell -ExecutionPolicy Bypass -File .\lab\open-local.ps1 -CheckOnly
```

服务日志位于 `.runtime/local-web.log`。如端口已被其他程序占用，先关闭占用程序，再重新运行脚本。服务会持续到该独立窗口被关闭或 Windows 重启。

移动端工作台无障碍冒烟检查（需要本地演示账号文件和 Chrome）：

```powershell
$env:CAMPUS_UI_ACCOUNTS = (Resolve-Path .\local-data\private-accounts.json).Path
node .\lab\accessibility-smoke.cjs
```
