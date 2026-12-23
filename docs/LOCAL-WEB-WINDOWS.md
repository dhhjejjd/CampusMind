# Windows 本地网页演示

无需 Docker。项目提供一键启动入口，自动使用便携 Tomcat、H2 和演示数据。

## 启动

最简单的方式是双击仓库根目录的 **`CampusMind-一键启动.cmd`**。也可以从 PowerShell 运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start-campus.ps1
```

脚本先检查目标端口上是否已有健康 CampusMind。识别条件同时包含已构建的网页入口和公开看板 API，避免把同端口的其他网页程序当成已有实例。已有健康服务时直接复用，不会重复启动数据库或 Tomcat。

没有健康服务时，脚本会：

1. 检查端口是否被其他程序占用；若占用则报错退出，不结束该程序。
2. 在缺少 `target/ROOT.war` 或源码比 WAR 更新时，执行锁定依赖安装、前端构建和项目内 Maven Wrapper 打包。
3. 下载并校验便携 Tomcat 与 H2，启动独立进程。
4. 等待网页入口和 `/api/board` 同时健康，再输出登录地址。

首次从源码构建需要 Node.js 22、npm、JDK 17、Python 3 和网络。构建发生在服务启动前，耗时取决于依赖下载；服务进程启动后的等待上限默认为 240 秒。项目已有最新 `target/ROOT.war` 时可显式跳过构建：

```powershell
powershell -ExecutionPolicy Bypass -File .\start-campus.ps1 -SkipBuild
```

登录地址是 `http://127.0.0.1:18088/#/login`。账号和演示数据沿用 `local-data`，脚本不会删除或重置数据库。

## 自动化与排障

不打开浏览器：

```powershell
powershell -ExecutionPolicy Bypass -File .\start-campus.ps1 -NoBrowser
```

只检查健康状态，不启动或打开浏览器：

```powershell
powershell -ExecutionPolicy Bypass -File .\start-campus.ps1 -CheckOnly -NoBrowser
```

成功启动后，启动器在 `.runtime/instance-<端口>.json` 记录本次进程树与数据目录。日志位于 `.runtime/startup-<端口>.out.log` 和 `.runtime/startup-<端口>.err.log`。自定义端口使用对应端口号的文件名。

停止本地演示服务：

```powershell
powershell -ExecutionPolicy Bypass -File .\stop-campus.ps1
```

也可以双击根目录的 `CampusMind-一键停止.cmd`。停止脚本只接受当前启动器写出的有效实例标记，并按角色核对启动器脚本、H2 的 `-baseDir`、Python worker 的 `--data`、Tomcat 的直接 `tomcat-*` 工作目录、RMI classpath 以及标记记录的 RMI 端口。相似前缀目录、嵌套目录或使用其他端口的 RMI 进程不算归属。端口属于其他程序或没有标记的旧版实例时会返回非零退出码并保留这些进程。停止会清理 Web、RMI、H2 与启动器进程，保留数据库供下次启动。

兼容入口 `start-campus.cmd` 仍调用同一 PowerShell 启动器，但新文档和自动化统一使用 `CampusMind-一键启动.cmd`。

## 可复现验收

Windows 验收脚本从隔离端口和临时数据目录执行以下链路：

- 其他程序占用端口时，启动和停止入口都拒绝接管且不结束该程序；
- 主入口启动网页、检查真实页面与公开 API、重复调用复用同一进程；
- 同一数据目录已有实例时拒绝第二个端口；同端口并发启动遵守正在启动的标记；
- 相似前缀目录中的 worker、嵌套 Tomcat 目录中的无关进程和另一组端口的真实 Java RMI 不会被停止；
- 主入口停止后端口关闭且不残留 Java/Python 进程；
- 使用保留的数据目录再次启动。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\lab\windows-launcher-smoke.ps1
```

GitHub Actions 的 `windows-launcher` 任务在全新 checkout 上运行同一脚本，不预置 `node_modules`、`target` 或 `.runtime`，因此首次调用还覆盖前端依赖安装、WAR 打包和便携运行时准备。Actions 的包缓存只减少下载，不会替代这些安装和构建步骤。该验收证明本地 Web 核心链路，不代表真实摄像头、Android 真机或生产双主机已经验收。

移动端工作台无障碍冒烟检查（需要本地演示账号文件和 Chrome）：

```powershell
$env:CAMPUS_UI_ACCOUNTS = (Resolve-Path .\local-data\private-accounts.json).Path
node .\lab\accessibility-smoke.cjs
```
