# 真实公开文档冻结留出集（holdout368-v1）

本目录用于补上一项过去缺失的真实世界证据：从公开高校规章中抽取脱敏原文，走 CampusMind 真实的文档分块、LLM 关系抽取、检索、生成和引用校验链路，并对第一次运行结果原样留档。

当前状态是 **已冻结、待真实服务运行与人工裁决**。仓库中没有把静态门禁、自检或模拟传输写成模型成绩，也没有把本集计入 `SCORECARD.md` 的准确率。

## 语料与题单

- 6 份公开文档：学生管理、实验室安全、国家奖学金、本科选课、图书馆借还、体育馆预约。
- 30 道可答题，每份文档 5 道，包含跨条款或跨段落组合。
- 10 道必须拒答题，涉及宿舍作息、学费、心理咨询、访客、食堂补贴、图书馆假日开放、奖学金生活补助、保险理赔、成绩复核和宿舍电动车等语料未规定的事项。
- `sources.json` 记录官方 URL、发布日期、抓取时间、原始 HTML 哈希、脱敏文本哈希和脱敏规则。
- `documents/` 只保存脱敏后的模型输入；未脱敏网页和个人联系方式不进入仓库。
- `questions40.json` 逐题保存题型、来源定位和可接受事实组。必须拒答题另存“语料为何不支持”的理由。

题目由项目作者与 AI 助手依据上述文档编写。它是开发过程未使用过的冻结留出集，但**不是独立人工盲测**：编写者知道答案，也没有声称评审者被隔离于题单之外。评委若要求独立盲测，应由未参与编写者保管题单并在运行后裁决。

## 冻结规则

1. 第一次真实服务调用之前生成 `freeze.json`，绑定 `sources.json`、`questions40.json` 和六份脱敏文档的 SHA-256。
2. 运行后不得删除失败题、改写期望事实、调整提示词或阈值来美化成绩。
3. 发现语料、题面或评分口径有缺陷时，另建 `holdout368-v2` 等新版本，保留旧版本与失败回执。
4. `freeze.json` 一经生成便不允许覆盖。CI 只执行验证，不调用付费模型。

静态核验：

```powershell
python -B competition/daily-ai/holdout368/freeze.py --verify
python -B competition/daily-ai/holdout368/test_freeze.py
```

## 真实服务运行

运行器会先确认冻结哈希，然后向一个**空 scope**上传六份脱敏文档，等待后台索引完成，再逐题调用真实 `/ask`。它不会读取或记录令牌值，不会自动重试模型错误，也不会覆盖已有回执。若服务返回“本地原文检索 · 未调用生成模型”的便携模式标记，回执会记录 `portable-mode-detected`，并将该次运行标为不能进入人工裁决的模型证据。

```powershell
$env:CAMPUS_AI_TOKEN = "<real service bearer token>"
python -B competition/daily-ai/holdout368/run_holdout.py `
  --base-url https://<campusmind-ai-service> `
  --uid holdout-reviewer `
  --scope holdout368-v1-20261227a `
  --model "<operator-supplied deployment model>" `
  --modes hybrid `
  --output competition/daily-ai/holdout368/runs/holdout368-v1-hybrid.json
```

默认每次请求间隔 2.1 秒，低于服务每分钟 30 次用户限额。运行器先写 `.partial.jsonl` 日志，再写不可覆盖的最终 JSON。脚本只接受可信 HTTPS 或本机回环 HTTP，地址中不得嵌入账号或密码。

## 回执与裁决边界

本仓库中的 `receipt.json` 是一次 Zero-Tuning DeepSeek 配对运行的脱敏回执。它由 `run_deepseek_zero_tuning.py` 生成，固定使用本文件夹中的冻结文档、题集和提示词。离线复核命令如下：

```powershell
python -B competition/daily-ai/holdout368/freeze.py --verify
python -B competition/daily-ai/holdout368/verify_holdout.py
```

复核输出是词面筛查和引用结构统计。它不会把模型回答自动升级为人工语义正确率，也不会在 CI 中再次调用云模型。

Zero-Tuning 运行器的检索候选固定来自六份冻结文档，禁止使用题目中的 `sourceIds` 过滤候选。GraphRAG 臂调用仓库中的 `ai-service/graph_rag.rank_edges`，不是用题目答案拼接邻行。密钥只通过 `DEEPSEEK_API_KEY` 或操作者在命令行显式提供的私密文件读取。

`run_holdout.py` 记录：

- 冻结数据集哈希、实际上传文档 UUID 与哈希；
- 操作者声明的模型标签、模式、scope、请求间隔和 UTC 时间；
- 每题原始响应、响应哈希、客户端延迟和传输错误；
- 便携模式误用、协议错误与是否具备进入人工裁决的资格；
- 逐题“词面事实命中”和“引用片段命中”的候选筛查；
- 人工裁决字段全部保持 `null`，状态保持 `pending-manual-review`。

词面筛查会漏掉同义表达，也可能把关键词碰巧出现误当候选命中，所以它不叫准确率。最终裁决需要逐题判断答案是否忠实于引用，并由第二位复核者抽查分歧；只有人工填写并另行哈希封存后，才能计算正式成绩。

回执中的 `modelReportedByOperator` 是操作者提供的部署标签，不是供应商签章。服务端未提供可远程核验的源码或模型版本时，`remoteSourceRevisionAttested` 保持 `false`。

## 为什么这不算“为了凑数”

本集没有真人样本，也不声称有真人样本。它验证的是当前 AI 服务面对真实、非模板、公开规章原文时的检索、抽取、回答、拒答和引用表现。即使结果不理想，失败题也会原样保留；只有真实服务回执和人工裁决都存在时，`SCORECARD.md` 才能把状态从“待验证”改成“实测”。
