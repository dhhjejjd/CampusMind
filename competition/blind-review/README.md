# 匿名材料扫描与素材复核

`check.py` 默认覆盖 `README.blind-review.md`、`src/`、`ui/`、`ai-service/`、`android/`、`competition/` 与 `docs/`，扫描 Java、Python、TypeScript、Vue、JavaScript、配置、样式、文档和数据库文本。它检查学校全称与简称、校区、城市、域名、常见令牌格式、私钥、带凭证的 URL 和字面量凭证赋值；结果只输出位置与类别，不回显命中的值。

公开源码仓库本身保留真实项目名称，因此扫描应指向准备提交或导出的材料目录：

```powershell
python -B competition/blind-review/check.py <材料目录>
```

自动扫描不能证明匿名性。它不能识别改写后的地点描述、图片内容、代码风格或公开提交历史关联；这些仍需人工复核。`competition/candidate206.py` 生成的是内部源码候选，仍保持 `BLOCKED`。

## 媒体素材盘点与人工复核

2026-12-23 对媒体根目录做了全量盘点，并用 Pillow 实际解码了 131 张位图，检查 EXIF、XMP、文本块和可读取的图像元数据。清单包括 `ui/src/assets/images` 的 6 张主题图、`ui/src/assets/topics` 的 12 张封面，以及 `src/main/webapp/assets` 的 113 张图片，其中 101 张是活动海报。另检查了 `src/main/webapp/assets/shore-mark.svg` 与安卓矢量图标 `android/res/drawable/campus.xml`。

全部位图均可解码。Pillow 只在 `src/main/webapp/assets/tangdao-guide.jpg` 中读到 EXIF/XMP 元数据，包含 Photoshop、创建时间和分辨率等信息；其余位图没有 EXIF，也没有图像文本块。这个结果只覆盖文件元数据，不能代替图片中的文字、人物或地标审查。

本轮没有可用的本地 OCR 引擎，因此采用全量缩略图目视检查，并对高风险原图放大复核。结论分为三档：

- **直接身份或隐私线索**：`library-east.webp` 中可清楚读到学校英文标识并看到校徽，画面还有两名可辨认人物；`library-main.webp` 是真实校园建筑照片。`tangdao-guide.jpg`、`tangdao-guide-217.webp`、`tangdao-plan.webp` 含密集场馆、道路和方位标签，可直接暴露校园布局。`shore-mark.svg` 是带海岸意象的原站品牌图形。
- **间接地点或版权线索**：`campus-panorama.webp`、`bay.webp`、`bay-217.webp`、`activities.webp`、`scenes.webp` 和 `topics/0.webp` 至 `topics/11.webp` 是带海岸、山体、校园建筑、人物或活动场景的风格化图片。没有读到校名、校徽或门牌，但熟悉该校园的人仍可能从海岸轮廓和建筑布局联想地点。`guide.webp` 与 `guide-217.webp` 是动漫人物图，其第三方素材授权尚未证明。
- **中性或通用生成素材**：其余活动海报主要是抽象柱状图、麦克风、风车、球拍、跑道、摄影器材、湿地、星空等图形或通用配图；可见文案使用“知行校园”等中性名称。它们不构成学校身份证明，但仍属于需要核对再分发授权的原始素材。

### 匿名导出策略

`candidate206.py` 不复制任何原始位图或 SVG。它只保留两个自生成、无元数据的 160×90 单色 `placeholder.svg`，并把 `/assets/...`、相对 `assets/...`、`../images/...` 和裸媒体文件名统一改成占位图。`EventCover.vue` 的动态主题图 glob、Vite 中专门改写的原图插件以及三维场景纹理引用也被移除或改成占位路径。通用安卓书本图标 `campus.xml` 是源码形式的简单矢量图，不含学校文字、徽记或人物，因此继续保留。

生成器会再次核对全部原始媒体，遇到以下任一情况即失败：候选文件包含原始媒体的 SHA-256 字节、文本中出现非纯数字的原始媒体文件名或完整相对路径、候选媒体后缀不是两个白名单占位 SVG，或代码用模板拼接出新的 `.webp`、位图或 `.svg` 引用。回归测试还验证 `athletics.webp`、`tangdao-guide-217.webp`、`tangdao-texture.jpg`、`bay-217.webp`、`guide.webp` 和 `shore-mark.svg` 等引用都会被改写，并验证 `` `${name}.webp` `` 这类动态绕过会失败。

匿名候选仍为人工 `BLOCKED`。素材隔离只能证明该包没有复制已盘点的原图，不能证明代码风格、作品创意、公开提交历史、团队身份或第三方授权已经满足竞赛匿名与再分发要求。
