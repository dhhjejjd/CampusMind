# 匿名候选模块完整性与真实构建

## 现象

独立复核指出，匿名源码候选包含 `ui/src/services/GeoScene.ts`，但白名单漏列了它新增导入的 `ui/src/services/assetGate.ts`。原仓库构建通过无法发现这个问题，因为候选归档缺少该模块，解包后会报模块解析失败。

## 修复

把 `assetGate.ts` 明确加入 `competition/candidate206.py` 的冻结源码白名单，不放开 GLB 或其他原始媒体。新增 `lab/candidate_build334.py`：先在内存中收集并校验匿名候选，再解包到仓库下的临时目录，在只有候选文件、没有原始媒体的环境中按交接说明执行 `npm ci --ignore-scripts --no-audit --no-fund --prefer-offline` 和 `npm run build`。构建命令同时运行前端类型检查和生产构建，临时目录完成后删除。

候选仍维持原有媒体隔离：GLB 字节、名称、路径与动态后缀不会进入归档，场景使用程序化回退。白名单完整性由真实构建验证，不依赖原仓库中存在同名模块。

## 验证与边界

- `python -B -m unittest competition.test_candidate206` 确认候选包含 `assetGate.ts`，且原始媒体字节、名称与路径仍被拒绝。
- `python -B lab/candidate_build334.py` 对实际导出的候选归档执行类型检查和生产构建。
- 匿名候选仍为人工 `BLOCKED`，自动构建通过不代表匿名放行；许可证、身份关联、团队授权与真实设备仍需人工核对。
