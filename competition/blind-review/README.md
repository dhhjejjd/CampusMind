# 匿名材料扫描与素材复核

`check.py` 默认覆盖 `README.blind-review.md`、`src/`、`ui/`、`ai-service/`、`android/`、`competition/` 与 `docs/`，扫描 Java、Python、TypeScript、Vue、JavaScript、配置、样式、文档和数据库文本。它检查学校全称与简称、校区、城市、域名、常见令牌格式、私钥、带凭证的 URL 和字面量凭证赋值；结果只输出位置与类别，不回显命中的值。

公开源码仓库本身保留真实项目名称，因此扫描应指向准备提交或导出的材料目录：

```powershell
python -B competition/blind-review/check.py <材料目录>
```

自动扫描不能证明匿名性。它不能识别改写后的地点描述、图片内容、代码风格或公开提交历史关联；这些仍需人工复核。`competition/candidate206.py` 生成的是内部源码候选，仍保持 `BLOCKED`。

## 海岸意象素材人工复核

2026-12-23 实际查看了 `ui/src/assets/images/bay.webp` 与 `ui/src/assets/images/bay-217.webp`。两张图均为蓝天、云、山脉、校园建筑、海湾与帆船的风格化俯瞰图，没有可辨认的校名、校徽、门牌或人物。海岸、山体和建筑布局仍可能让熟悉特定校园的人产生地点联想，因此不能认定为完全中性，也不应原样进入匿名提交包。

`ui/src/assets/styles/shore.css` 是样式文本，不含学校词，但使用 `../images/bay.webp` 作为首页背景。`candidate206.py` 已排除原始图片，并把该引用改写为 `../placeholder.svg`；回归测试验证导出候选不再引用 `bay.webp`。

复核版本：

- `ui/src/assets/images/bay.webp`：`79c9769f0965db61aa33905436f2691eb4680c595f766511bcbffbc816327fa8`
- `ui/src/assets/images/bay-217.webp`：`dec69c72b0ed8e90213ec6e36bebc4017a043db7cee703766b18f489fcf53a61`
- `ui/src/assets/styles/shore.css`：`a9b2938b2ab70c829ed41fd04459c49ed9d781a236ae97f22ac108cd67992f89`
