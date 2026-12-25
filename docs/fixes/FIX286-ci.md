# 286 · CI 修复与发布闸门

第285批遗留的远端失败来自 `mobile255.py` 的 Android 样本与当前分类器输出漂移。当前本地已完成同步，120条移动端响应逐题一致，12条进入规则路径，108条保留人工确认。Android 构建及签名通过。

第 296 批修正了评测口径。274 题集仅用于历史回归，文件检查不能证明模型实际调用。当前流程见 [独立 AI 对照协议](FIX287-ai.md)。

实际验证：
- `python -B lab/mobile255.py` 通过；
- `python -B android/tools/check279.py` 通过；
- Android APK 构建、v2/v3 签名通过；
- `python -B lab/ai_gate287.py --self-test` 通过。

远端 CI 的最终状态以提交后的 GitHub Actions 为准。真机仍待验证。
