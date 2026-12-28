# 50 角色多轮自动化仿真评测

本目录是 **自动化仿真评测（automated-synthetic-persona-simulation）**，`humanParticipants = 0`。50 个画像、请求和期望由脚本构造，不是真人问卷、真人可用性走查、学校审批记录或正式预约数据。

运行器在隔离的 Tomcat + H2 环境中登录两个临时测试身份，再通过真实 HTTP 接口依次完成：

1. 生成预览并核对规范化工具参数、工具轨迹和制度引用；
2. 以另一账号尝试确认，要求中性拒绝且原状态不变；
3. 两个独立 HTTP session 以同步屏障同时确认同一草稿，要求恰好一个成功、一个 409，随后回读只有一条待办；
4. 用旧版本重复确认，要求拒绝且状态不变；
5. 本人撤回并回读待办已取消；
6. 拒绝额外字段或非法参数，并确认没有新增记录。

指标定义、逐画像状态码和耗时均在 `receipt.json`。回执不保存密码、令牌、Authorization 头或账号标识。`verify_receipt.py` 会重新汇总全部指标并检查凭据样式字段；CI 会在新启动的隔离环境中重新运行，不只信任提交的回执。

并发确认的脱敏复核摘要保存在 `concurrency_evidence385.json`。它引用一次性 HTTP 回执的 SHA-256，并明确标注合成账号、Tomcat + H2 环境与生产容量边界。

运行方式：

```powershell
python -B competition/daily-ai/persona_sim/verify_receipt.py
python -B -m unittest discover -s competition/daily-ai/persona_sim -p "test_persona_sim.py"
```

真实 HTTP 重跑由 `lab/run_spring_checks.py` 自动调用。该实验只验证合成画像下的接口状态机、权限隔离、参数契约和本地副作用，不测量真人效率，也不证明学校正式业务办理成功率。

## 自然语言工作流解析回归

`run_workflow_parse12.py` 通过真实的学生登录和隔离服务调用 `POST /api/agent-workflows/parse`，覆盖请假/缓考、空间 3D 路线和学业资助资格三类合成语句，以及缺参追问、数值越界和越权字段注入。`workflow_parse12_receipt.json` 只保存逐例哈希、状态、耗时与白名单投影，不保存原句、账号、令牌、模型原文、密钥或服务地址。

当前 12 句回执全部通过，其中 12 次进入 `live-llm`，7 条生成受控草稿，5 条进入缺参追问或拒绝分支。模型只抽取槽位，完整参数仍须经过 `AgentWorkflowPolicy`；明确场馆、普通请假与空间用途会按原句做接地校正，单独一个时刻不会被扩写成臆造的结束时间。运行器不把 `live-llm` 等同于答案正确，也不把自动化合成句计作真人可用性实验。

离线复核命令：

```powershell
python -B competition/daily-ai/persona_sim/verify_workflow_parse12.py
python -B -m unittest discover -s competition/daily-ai/persona_sim -p "test_workflow_parse12.py"
```
