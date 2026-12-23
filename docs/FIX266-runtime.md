# 生产同构证据清单

第 266 批最初拒绝 NaN、无穷、负数、布尔值和空来源。2026-12-23 的后续复核发现，清单仍允许把任意文本来源与 `measured` 搭配，容易让合成评测、模拟契约或模型估算混入生产实测。

当前使用 `campus-evidence-v2`：

- `commit` 必须绑定完整的 40 位小写 Git SHA，`environment` 用非空文本申报本地、隔离 CI 或实际部署范围。
- 每项已测数值必须提供 `evidence_class`、单位、来源和有限非负数值；本地执行、合成评测和模拟契约还必须给出可重跑命令。
- `production_observation`、`local_measurement`、`synthetic_evaluation`、`mock_contract` 和 `model_estimate` 分开统计。
- 模型估算只能标为 `estimated`，不得标为 `measured`；待测和跳过项不能携带数值。
- 待测和跳过项可保留申报分类与复核命令；`declared_evidence_counts` 记录所有申报分类，`evidence_counts` 只统计已有数值的实测与估算，避免未测分类在汇总中消失。
- Markdown 报告按申报来源分栏并展示复核命令，同时转义表格特殊字符并拒绝隐藏格式控制符。`environment` 和 `evidence_class` 都是清单申报值：代码只检查格式、组合和有限数值，无法认证数据确实来自生产、目标设备或真实用户，也不自动证明匿名性、外推性或生产性能。

本地复核命令是 `python -B lab/test_runtime266.py`；`python -B lab/runtime266.py <manifest.json>` 输出分组 Markdown，加 `--json` 输出规范化报告。这些校验不生成生产吞吐、真机帧耗时、耗电或恢复时长。真实双实例、MySQL 主从和目标 Android 设备仍需单独执行并保留原始日志。
