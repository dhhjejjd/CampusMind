# 第261批：助教解释负担的可复验统计入口

现有学习卡服务已经记录讲解者从首次查看到采用、改讲或拒绝的服务端秒数。这个时长只能作为复核延迟代理，不能直接解释为助教工时，也不能证明学生学习效果。本批新增 `lab/explanation_burden261.py`，只接收脱敏合成编号和预先登记的字段。

## 统计字段

- `case_id` 只能是合成编号，例如 `case-a01`
- `group` 为 `baseline`、`card` 或 `campus`
- `consent` 必须为 `true`
- `review_seconds` 为服务端复核延迟代理
- `followups` 为登记的追问次数
- `decision` 为 `adopt`、`edit` 或 `reject`
- `student_completed` 只作描述性计数
- `withdrawn` 的记录不得贡献结果

统计结果保留各组分母、撤回数、采用/改讲/拒绝数、学生完成数、平均和 P95 复核延迟以及平均追问次数。样本不足时返回 `insufficient_sample`，样本达到最低门槛时也只返回 `descriptive_only`。

## 复验

```powershell
python -B -m unittest lab.test_explanation_burden261
```

本批没有真人助教、真实课程或付费模型数据，不能据此宣称减少工时、提高学习效果或提高采用意愿。正式试点前应由未参与实现的人员冻结分组、分母、追问定义和退出规则，并把该统计器输出与人工访谈、实际协调分钟和未解决人数并列分析。
