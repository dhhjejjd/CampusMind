# 2027 年 1 月 1 日复测记录

## Docker 双节点

在 Windows 的 WSL 环境中用 Docker 在单机上部署双节点。应用基线为 `7fc771d7f3ca`，压测脚本采用 `d72ccec` 中的状态码汇总修正。两份实测回执收录于提交 `2aaae4d`。

- [集群压测](../../dualnode/docker-cluster-receipt.json)采用 8 并发，60 次读取和 3 次写入均返回 HTTP 200。读取延迟的第 95 百分位为 67.036 毫秒。
- [故障切换](../../dualnode/docker-failover-receipt.json)中，69 次探测均通过校验。稳定阶段的 11 次请求均由 web1 处理。恢复探测记录的耗时为 9687.875 毫秒。

## 多轮交互仿真

[仿真回执](agent-simulation.json)记录了应用基线 `8984ae7` 上的 700 次 HTTP 请求。测试使用临时 Tomcat 和 H2，检索使用离线样本，50 个模拟角色均使用确定性回退逻辑。

脚本生成的 50 个角色全部完成预设任务，200 次非法操作全部被拦截。真人参与人数为 0。

## 浏览器截图

[截图清单](frames/manifest.json)列出基于 `0b2d01e` 采集的 6 张匿名浏览器截图及各自的 SHA-256 值。场景涵盖部分确认、撤回与版本冲突、规章问答、离线文字识别、三维路线和二维无障碍路线。

## 校验

在仓库根目录运行以下命令校验回执。截图和仿真回执的校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

```sh
python competition/dualnode/verify_docker_cluster_bench.py
python competition/dualnode/verify_docker_failover_check.py --require-measured
python competition/daily-ai/persona_sim/verify_receipt.py competition/retests/2027-01-01/agent-simulation.json
cd competition/retests/2027-01-01
sha256sum -c SHA256SUMS.txt
```
