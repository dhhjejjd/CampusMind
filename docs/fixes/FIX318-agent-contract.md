# 318 · Agent 工具契约严格复验

## 问题

模型返回的 JSON Schema 只能约束生成，不能代替服务端校验。第 308 批已让
`StudentIntent` 拒绝额外字段，但 `StudentChat` 的只读工具计划与批量查询只检查了
部分字段类型，没有要求对象恰好包含协议字段。异常模型响应可能携带额外字段继续进入
后续逻辑；既有 Python 门禁主要检查源码字符串，缺少可执行的合法与非法输出样例。

## 改动

- `StudentIntent.checkedIntent` 集中校验两个字段、工具白名单、关键词长度与原文连续，
  并在查询前保留否定和多意图降级。
- `StudentChat.checkedReadPlan` / `checkedPlanNode` 要求只读计划恰好包含
  `tool`、`keyword`、`day`、`position`，重新核对类型、枚举和范围，再输出规范化对象。
- `StudentChat.checkedTasks` 要求批量查询外壳及每个任务均为精确字段，拒绝未知工具、
  未知日期、重复任务和错误类型；解析失败时回到澄清，不执行写操作。
- 新增 JUnit 行为回归，覆盖合法边界、额外字段、缺字段、错误类型、越界值、重复任务、
  否定输入与多意图输入。

## 验收

- `mvnw.cmd -B -Dtest=AgentContract319Test test`
- `python -B -m unittest lab.student_intent308`
- `python -B lab/agent_gate288.py`
- `python -B lab/check_fixes.py`

这些检查证明服务端会拒绝或降级已构造的畸形模型输出，并保持已知合法输出路径。
它们不证明真实云模型从未输出异常，也不替代当前仍待完成的真人、真机与生产环境验收。
