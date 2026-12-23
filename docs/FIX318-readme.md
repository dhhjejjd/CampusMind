# 318 · 竞赛 README 门面校正

原 README 以旧课程提交版命名，保留过期 WAR SHA-256、旧照片和场次描述，并写明“真实刷脸仍需 Docker 分布式服务”，与当前 Windows 无 Docker 一键启动及本地人脸链路冲突。根目录入口和详细说明也把评委引向不同位置，难以在首屏判断项目当前定位。

现在 README 以“AI融入日常”为主线，首屏说明日常任务闭环、今日副驾驶与受控 Action Card 等核心体验，随后给出系统架构、Windows 一键启动、开发回归、可信 Agent 边界、已验证与未验证范围、匿名导出和文档入口。版权与素材来源见 `docs/credits.md`，开源许可见根目录 `LICENSE`。历史 SHA、排障细节和真实校区资料来源继续保留在 `docs/`，不在门面重复维护。

没有新增截图、GIF、压测图表或模型对比图，因为当前仓库没有可直接作为最终答辩素材的确凿产物。没有声明本项目已通过官方盲审或第三方授权审查。公开仓库仍包含真实校园演示资源，匿名提交必须使用 `competition/candidate206.py` 并完成人工阻断项。

`lab/readme318.py` 在常规 CI 中核对关键章节、当前启动入口、本地链接以及已移除的过时陈述。复测命令：

```console
python -B lab/readme318.py
python -B -m unittest competition.test_candidate206
python -B competition/candidate206.py --verify
python -B lab/check_fixes.py
python -B lab/preflight206.py
```
