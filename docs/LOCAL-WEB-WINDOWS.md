# Windows 本地网页演示

无需 Docker。项目提供一键启动入口，自动使用便携 Tomcat、H2 和演示数据。

最简单的方式是双击仓库根目录的 `start-campus.cmd`。也可以从 PowerShell 运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start-campus.ps1
```

脚本会先检查 `18088` 是否已有健康网页服务。已有服务时直接打开登录页，不会重复启动数据库或 Tomcat。没有服务时，脚本会在本地构建缺失的前端/WAR，下载并校验便携 Tomcat 与 H2，然后在独立 PowerShell 窗口启动服务，等待首页返回 HTTP 200 后打开登录页。整个流程不调用 Docker、Compose、MySQL、RabbitMQ 或外部模型。

如果项目已经有 `target/ROOT.war`，可以跳过构建：

```powershell
powershell -ExecutionPolicy Bypass -File .\start-campus.ps1 -SkipBuild
```

登录地址是 `http://127.0.0.1:18088/#/login`。账号和演示数据沿用 `local-data`，脚本不会删除或重置数据库。

只检查服务而不打开浏览器：

```powershell
powershell -ExecutionPolicy Bypass -File .\lab\open-local.ps1 -CheckOnly
```

服务日志位于 `.runtime/local-web.log`。如端口已被其他程序占用，先关闭占用程序，再重新运行脚本。服务会持续到该独立窗口被关闭或 Windows 重启。

停止本地演示服务：

```powershell
powershell -ExecutionPolicy Bypass -File .\stop-campus.ps1
```

一键入口需要 Windows、Python 3、JDK 17。首次从源码构建还需要 Node.js 和 npm。依赖下载失败时，脚本会保留现有数据并在 `.runtime/startup.out.log` 与 `.runtime/startup.err.log` 中记录错误，不会改用 Docker 作为隐式前置条件。

移动端工作台无障碍冒烟检查（需要本地演示账号文件和 Chrome）：

```powershell
$env:CAMPUS_UI_ACCOUNTS = (Resolve-Path .\local-data\private-accounts.json).Path
node .\lab\accessibility-smoke.cjs
```
