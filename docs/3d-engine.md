# 3D 场景边界与地图资产说明

## 当前线上入口与控制器契约

`ui/src/CampusMap.vue` 统一通过动态导入加载 `ui/src/GeoScene.ts`，调用 `draw()` 获取 `SceneController`（`focus`、`setRoute`、`updateStats`、`tourRoute`、`dispose`）。切换场馆、更新实时占用统计或重算步行路线时仅做增量相机补间、标签纹理替换与 `TubeGeometry` 路线层重绘，不重建 WebGL 渲染器；组件卸载时 `dispose()` 统一释放场景网格、材质、纹理、`PMREMGenerator`、`DRACOLoader` 解码 Worker、事件监听及底部视角栏 DOM。

建筑与场馆层把场馆标识传播到可命中的网格、悬浮标签与光柱；在加载 1:1 全景模型后，直接单击主场景建筑或田径场网格也会按水平半径（105 m 内非地形/道路网格）映射至对应业务场馆。窗灯与路灯材质保存日间与夜间发光强度（`dayEmissiveIntensity` / `nightEmissiveIntensity`），响应 `zx-map-night` 事件同步切换天空盒、指数雾效与环境光强度。标签页隐藏、容器离开视口（`IntersectionObserver`）或发生 `webglcontextlost` 时自动停帧，恢复可见时按状态重启帧循环。

## 视觉比例与防穿帮约束

- **动态距离缩放**：场馆悬浮标签（`Sprite`）与占用状态光柱（`CylinderGeometry(2.4, 4.6, ...)`）在每次渲染时按相机距离动态钳位缩放尺寸、高度与透明度（`0.10..0.24`），保证近景街道漫游不遮挡建筑立面、远景鸟瞰清晰可读且不重叠。
- **视距钳位与雾效融合**：`OrbitControls` 限制 `minDistance = 12`、`maxDistance = 1450`、`maxPolarAngle = 1.50`，配合日夜一致的 `FogExp2`（Blender 场景 `0.00034`，回退场景 `0.00028`），防止拉远镜头露出远端矩形地形边界。
- **紧凑单行视角栏**：底部预置 6 个典型校园机位（全景鸟瞰、南门步行、图书馆广场、体育馆跑道、讲堂群大道、滨海海景）并支持 `WASD`/方向键漫游与双击飞往；视角栏强制单行不换行并在窄视口自动收起键鼠提示，避免遮挡下半屏视野。

## 统计口径

`ui/src/venueStats.ts` 只统计当前时间窗内的 `live` 活动。容量按场次相加，已占用量为 `booked + offered`，界面明确写作“报名与预留估算”。该数字不是现场人数或传感器结果。`ui/twin/network.mjs` 保留同一口径，并由 `lab/map327.mjs` 合成回归测试核对两者一致性。

## 兼容模块与匿名盲审边界

`ui/twin/engine.js`、`ui/twin/models.js` 和 `ui/twin/landscape.js` 保留给独立数字孪生面板，不是 `CampusMap` 的第二个线上入口。

浏览器请求使用中性路径 `/assets/campus-geo.json` 与 `/assets/campus-world-v3.glb`。盲审模式（`?profile=blind-review` 或 `competition-demo`）下，3D 悬浮标签、2D 导览标签、无障碍 `aria-label` 与场馆摘要统一经 `displayCopy()` 映射为“示范体育馆 / 示范学习中心”等中性名称，并按 `showSourceLinks: false` 隐藏外部地图来源链接。`campus-world-v3.glb` 的 glTF JSON 节点名、网格名与材质名均已通过盲审关键词扫描（零校名、校区名、山体名或城市名泄露）。

`ui/src/campus-cover.webp` 是替换旧海岸照片的示意封面，不含文字、校徽或账号；正式盲审提交仍需配合 `competition/blind-review/export.py --verify` 及人工视觉/元数据复核。

## 建模与 Draco 压缩边界

线上优先通过 `GLTFLoader` + `DRACOLoader`（复用本地 `/assets/twin-codecs/draco/` 解码器，无外网 CDN 依赖）异步加载 1:1 比例尺校园全景模型 `/assets/campus-world-v3.glb`：
- 该资产基于校园路网与建筑轮廓在 Blender 5.3 中程序化生成（含 30 种命名 PBR 材质映射、`RoomEnvironment` PMREM 环境反射、400 m 跑道、阶梯屋顶与实例化树木），经 Draco 网格压缩后体积由 **27.32 MB（28,646,004 B）降至 2.29 MB（2,400,888 B，缩减 91.6%）**。
- 当 `campus-world-v3.glb` 加载成功时自动隐藏程序化回退层并跳过冗余单体 `.glb` 解码；若全景模型缺省或加载失败，则平滑回退至程序化体块与 `lab/generate-campus-glb.mjs` 生成的 6 个单体场馆 `.glb` 资产。
- 上述三维资产均为基于路网轮廓的程序化构建模型，不含实景航拍贴图、激光扫描点云或测绘涉密高程数据。
