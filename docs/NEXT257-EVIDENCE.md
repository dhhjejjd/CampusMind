# 第 257 批 · Android 可用性证据

## 已核对的 CI 结果

提交 `e9e6ab8` 的 Android Verification 运行 `50783608280` 于 2026-12-21 完成并通过。该运行在干净的 Android API 34 x86_64 模拟器中安装签名 APK 对，并执行了以下检查：

- 基础冷启动和导航检查通过。
- 设备密度为 320，系统字体缩放为 2.0。
- 设备宽度分别设置为 320 dp 和 390 dp，并在每次运行前等待系统报告目标配置。
- 检查要求输入法可见、焦点光标可见、主操作至少 48 dp，文字不截断。
- 日志中的 `PASS 27 synthetic instrumentation log cases` 只统计解析器自测。模拟器共运行基础配置、320 dp、390 dp 三个场景，分别核验完成状态、结束码、布局和耗时。
- 同一运行还通过 90 项 Android JVM 检查、APK v2/v3 签名核验、站点 A-B-A 与 HTTPS 证书边界检查。

运行日志和结果可在 [GitHub Actions 50783608280](https://github.com/dhhjejjd/CampusMind/actions/runs/50783608280) 复核。

## 证据边界

这些结果证明了当前提交在指定 API 34 模拟器配置下的布局、焦点、输入法和合成数据流程。它们不证明真实 Android 设备、读屏、相机、语音识别、生产网络、耗电或真实学生任务完成情况。两部授权真机和真人复核仍保留为待完成项。

## 本地复核入口

后续 Android 工作流会在三个场景均通过后，将实测宽度、字体缩放、键盘可见性与脚本耗时列入运行摘要。基础配置允许键盘不可见。耗时包含脚本等待，不能用作冷启动或真人操作耗时。下载并解压 android-verification 产物后可用 `python -B android/tools/check_run.py --summary 解压目录` 复算。

```text
python -B lab/mobile257.py
python -B -m unittest lab.test_android252
```

本地入口只使用合成数据，不访问学生账号、云模型或线上服务。
