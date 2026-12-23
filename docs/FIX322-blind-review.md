# 322 · 匿名材料扫描覆盖代码与凭证

原 `competition/blind-review/check.py` 默认只检查 `README.blind-review.md` 与 `competition/daily-ai` 的少量文档后缀。Java、Python、Vue、TypeScript、JavaScript、YAML 等源码不在范围内，学校简称 `石大`、`中石大`、`UPC`、`青岛`、`黄岛` 也不在词表中，常见 GitHub 令牌、JWT 和字面量凭证赋值同样无法发现。

现在默认范围覆盖 `src/`、`ui/`、`ai-service/`、`android/`、`competition/` 与 `docs/`，递归检查代码、配置、样式、文档与数据库文本，并检查文件名。`dist/`、`build/` 与 `outputs/` 不再整体跳过，避免进入交付包的构建产物绕过检查；依赖目录、虚拟环境和构建缓存仍被排除。命中结果只输出文件、行号与类别，不回显敏感值。`competition/test_blind_review.py` 用临时 Java、Vue、YAML、Python、TypeScript、JSON、Dockerfile 与构建产物验证新增范围和凭证规则；匿名导出测试还会解压真实候选并确认其通过扩展扫描。

人工查看了 `ui/src/assets/images/bay.webp` 与 `ui/src/assets/images/bay-217.webp`。图片没有可见校名、校徽或人物，但海岸、山体与校园布局仍可能引发地点联想，不能认定为完全中性。匿名导出继续排除原图，并把 `shore.css` 中的 `bay.webp` 引用替换为占位图；详细记录与版本哈希见 `competition/blind-review/README.md`。自动扫描和候选测试不替代官方匿名审查。
