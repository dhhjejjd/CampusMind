# CampusMind · 匿名评审展示版

这是一个面向校园日常安排与学习协作的端云协同可信 AI 副驾驶示范项目（初赛方案详见 [项目计划书](docs/PROJECT-PROPOSAL.md)，测试与流量数据详见 [测试与数据流量性能分析报告](docs/TESTING-PERFORMANCE-REPORT.md)）。匿名评审模式将学校名称、校区名称、新闻来源域名和演示场馆统一替换为中性名称，便于在不暴露学校身份的材料中展示产品能力。

## 快速演示

1. 使用竞赛演示构建启动本地环境。
2. 在地址栏追加 `?profile=blind-review`，或在浏览器控制台执行 `localStorage.setItem('campus-profile','blind-review')` 后刷新。
3. 页面标题、首页场馆和可见演示文案会切换为“示范校园”体系，数据接口与权限模型保持不变。

## 可核验边界

- 该模式只改变展示层配置，不修改数据库、账号、活动或 AI 服务。
- 真实运行结果仍由原服务和真实接口产生；匿名展示不会生成或伪造实验截图。
- 正式提交前运行 `python -B competition/blind-review/check.py`，检查选定材料中的学校专属词和凭证残留。
