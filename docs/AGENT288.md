# 288 · 可控 Agent 闭环

Agent 查询和业务执行分成两个边界。`StudentIntent` 只做单意图分类，不写入报名或签到；`Identity.prepareAction` 生成绑定学生、场次、版本和短时有效期的一次性预览；确认请求由现有 `Workflow` 消费 intent；撤销通过 `discardAction` 清理未执行意图。

新增 `lab/agent_gate288.py`，检查分类器不得直接执行、执行只能使用明确动作白名单、预览必须有时效、凭证输入必须拒绝。现有 `lab/assistant_review.cjs`、`lab/attendance_time_actions.py` 和 `lab/attendance_isolation.py` 继续覆盖确认、过期和撤销。

验收口径：查询不产生写入，未确认不报名，过期确认被拒，同一意图不能重复执行，其他账号不能消费意图。自动检查不替代真人现场操作。
