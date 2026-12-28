# 公开规章问答 · 历史回执审计

**对照无效，不能据此判定生产 GraphRAG 的优劣。** 本目录保留 6 份脱敏规章、30 道可答题、10 道拒答题及替换版的 80 行回执。两次采集使用了同一题集。该题集已公开且已用过，新盲测须另行冻结未见材料。

## 为什么撤回

| 版本 | 实际检索路径 | 可核对的范围 |
| --- | --- | --- |
| [首版 ad406fa](https://github.com/dhhjejjd/CampusMind/blob/ad406fa118b850703c45d7033cdbca73e371736d/competition/daily-ai/holdout368/run_deepseek_zero_tuning.py) | 用题单中的 `sourceIds` 限制可答题的候选文档，用相邻行扩展模拟图检索，分词表达式还会丢失数字。 | 结果受答案来源泄漏影响，旧回执仅留在 Git 历史。 |
| [替换版 adb525a](https://github.com/dhhjejjd/CampusMind/blob/adb525a4f5426297331ece700eb543902a8f795d/competition/daily-ai/holdout368/run_deepseek_zero_tuning.py) | 移除了来源过滤，按词面遍历六份文档。交给 `rank_edges` 的关系和目标是行号，未走生产入库、关系抽取和图查询。先跑完普通组再跑图组。 | [现有回执](receipt.json) 的 40 对前六条证据全部相同，图组每题额外两条。差异混有证据预算和请求顺序影响。 |

`sources.json` 记录原文出处及脱敏文件哈希。`freeze.json` 绑定六份文本、出处和题集。归档回执的 LF 规范化 SHA-256 固定在 [verify_holdout.py](verify_holdout.py) 中。哈希可以识别内容变化，无法证明远程模型身份或实际计费。

## 离线复核

在仓库根目录执行以下命令，不访问云模型。

```powershell
python -B competition/daily-ai/archive/public-policy-v1/freeze.py --verify
python -B competition/daily-ai/archive/public-policy-v1/verify_holdout.py
python -B -m unittest discover -s competition/daily-ai/archive/public-policy-v1
```

校验器检查每题每组恰好一行、证据属于冻结语料、行内引用与编号一致且未越界、响应摘要及拒答标记。它重新统计输入 41,056 tokens、输出 3,708 tokens、全部请求 P95 961.81 ms。按旧脚本的单价假设估算 ¥0.111776。

历史词面筛查命中 36/40 与 34/40，均含 10 道零引文拒答。此处只为复核历史记录。报告固定标明 `ARCHIVED_INVALID_CONTROL`，语义准确率与多跳净差均为空。加 `--require-valid` 时必须以非零状态退出，CI 另有负例验证这一点。

## 运行边界

本目录的采集命令已停用。两个旧提交的链接保留历史路径，便于复查问题。与[自然语言制度原始对照](../natural-v1/README.md)分开审计。当前[服务客户端与双账号探针](../../holdout/README.md)只用于新材料和合成协议检查。
