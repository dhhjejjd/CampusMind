# 归档回归脚本

这里保存从根目录收拢的历史诊断与回归脚本。它们不是主入口，本地启动仍使用根目录的 `CampusMind-一键启动.cmd` 与 `CampusMind-一键停止.cmd`。

- `agent_health.py`：只检查本地配置项是否齐备，不调用远端收费接口。
- `health134.py`：核对已部署 WAR 的入口、资源版本与大屏快照，需要本机服务已启动。
- `plan_save310_regression.py`：核对个人计划保存路径的私有请求头作用域与账号资料传输复用。
- `resume-campus.ps1`：保留早期本机恢复流程，依赖仓库外的同级目录和历史数据布局，只作溯源，不替代 `start-campus.ps1`。

运行 `python -B lab/root_cleanup319.py` 可检查归档文件是否存在、主入口是否仍在根目录。
