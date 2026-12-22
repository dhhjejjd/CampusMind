# 第266批：生产同构证据清单

新增 `lab/runtime266.py`，用于绑定提交、环境和性能/恢复/终端指标。每项指标必须明确为 `measured`、`pending` 或 `skipped`。`pending` 项禁止携带数值，避免把待测项目伪装成实测结果。

## 已实测

- `python -B -m unittest lab.test_runtime266 lab.test_cost265 lab.test_pilot264`：9/9 通过。
- 未提供真实双实例、MySQL 主从或 Android 设备测量，清单会保留 `pending_evidence`。
- `measured` 项现在还必须提供有限、非负数值和非空来源。`NaN`、无穷、负数、布尔值或空来源会被拒绝。

## 未验证

本批没有进行部署、真机压测或生产流量测试，不报告吞吐、帧耗时、耗电或恢复时长。
