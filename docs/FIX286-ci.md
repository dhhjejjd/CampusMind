# 286 · CI 修复与发布闸门

第285批遗留的远端失败来自 `mobile255.py` 的 Android 样本与当前分类器输出漂移。当前本地已完成同步，120条移动端响应逐题一致，12条进入规则路径，108条保留人工确认。Android 构建及签名通过。

新增 `lab/ai_gate287.py` 作为独立评测闸门。它只接受冻结 `lab/blind274/cases.jsonl` 的完整响应，拒绝缺题、非法标签和伪造 AI 分数，不会调用云模型。缺少云端响应时明确输出 pending。

实际验证：
- `python -B lab/mobile255.py` 通过；
- `python -B android/tools/check279.py` 通过；
- Android APK 构建、v2/v3 签名通过；
- `python -B lab/ai_gate287.py --self-test` 通过。

远端 CI 的最终状态以提交后的 GitHub Actions 为准。真机仍待验证。
