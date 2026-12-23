# 319 · 根目录归档清理

根目录原有 `agent_health.py`、`plan_save310_regression.py`、`resume-campus.ps1` 三个无仓库内引用的历史文件，使首次打开仓库时难以区分主入口与一次性回归。

本轮只做可恢复的路径收敛：

- 三文件移动到 `lab/regressions/`，原内容保留在 Git 重命名历史中。
- `plan_save310_regression.py` 将仓库根改为 `parents[2]`，移动后仍能读取 `lab/plan_save175.py` 与 `lab/profile183.py`。
- `resume-campus.ps1` 通过 `$PSScriptRoot/../..` 显式回到仓库根，保持其原有相对路径语义。它仍依赖仓库外的历史目录，只作归档，不替代主启动器。
- 根目录继续保留 `CampusMind-一键启动.cmd`、`CampusMind-一键停止.cmd` 以及被 README、CI 和启动链引用的脚本。

验证：`python -B lab/root_cleanup319.py`、`python -B lab/regressions/plan_save310_regression.py`、`python -B lab/check_fixes.py`。清理只改变脚本位置和根路径计算，不修改业务接口、启动流程或构建产物。
