# 盲审扫描范围与失败关闭

## 现象

`competition/blind-review/check.py` 在目录模式中只扫描 Markdown、文本、JSON、CSV 和 HTML。Java、Python、Vue、TypeScript、脚本与配置等文本会被静默跳过；压缩包也只接受同一小集后缀。规则缺少学校简称、常见位置词、GitHub 令牌、JWT 与密码赋值形状。路径不存在、文件不是 UTF-8、超出扫描上限或遇到未知文件类型时，旧实现可能继续输出 `BLIND_REVIEW_CLEAN`。

## 修复

- 扩展显式选择目录与 ZIP 共用的文本后缀集合，覆盖 Java、Python、Vue、TypeScript、JavaScript、Shell、PowerShell、Kotlin、SQL、YAML、属性文件、XML、SVG 与常见配置。
- 补齐学校全称与简称、英文缩写、校区及所在省市行政区等身份线索（扫描规则在脚本内以编码形式存放，不在文档留存明文词表），并增加 GitHub 令牌、JWT、私钥头和密码赋值形状的启发式检测。
- 缺失路径、符号链接、非普通文件、非 UTF-8、超限文件、损坏压缩包、未知目录文件或不支持的归档成员都返回失败，不再静默跳过。
- 目录遍历按名称排序，并把无法遍历的目录报告为失败；没有任何可扫描文件时也不输出干净结果。

## 验证

`python -B competition/test_blind_check.py -v` 共 8 项，覆盖源码与配置后缀、ZIP 成员、学校简称与位置词、常见凭据形状、无效 UTF-8、超限文件、未知二进制成员、缺失或空目录、损坏压缩包以及 CLI 非零退出。默认选定材料 `README.blind-review.md` 与 `competition/daily-ai` 扫描为干净，现有盲审导出器 5 项回归保持通过。

## 边界

这是针对显式文件列表的启发式文本扫描器。它不定义盲审导出允许清单，不检查图片像素、音视频、文档元数据、Git 历史、公开代码关联、身份或许可，也不能证明整个仓库或完整参赛包已经合规。未知文件和不支持成员失败关闭是为了要求人工处理，不代表文件本身违规。导出白名单仍由 `competition/blind-review/export.py` 单独约束，人工身份、许可、团队授权和视觉元数据门禁保持不变。
