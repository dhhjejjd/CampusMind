# CampusMind Next · 182　离线复现与现场复核

[协作手册](HANDOVER.md)

182-cloud 和 Android 0.6 在同一台电脑的独立目录构建。离线演示解压重建、逐字节比对与观察回放通过。

## 从标签复现

从空目录检出 batch-182。主工程使用 JDK 17 兼容编译、Maven、Node 22 或 24、Python 3.11 以上。准备现有开发环境中的 Tomcat 10.1.34、H2 2.2.224、移动端构建工具、独立资料库 Python、psutil、Edge 或通过 CAMPUS_BROWSER 指定 Chromium。CM_TOMCAT、CM_H2、CM_LIBRARY_PYTHON、CAMPUS_ANDROID_TOOLS 使用绝对路径。Android 工具和签名按 [移动说明](../android/README.md) 在私有环境准备。不要复用线上数据。

~~~powershell
npm ci
npm run build
mvn -B clean package
python android/build.py
python android/tools/device_build.py
python -B android/tools/check174.py --apk-only
$env:CM_VENUE_LIVE='1'
$env:CM_TEST_178='1'
$env:CM_TEST_179='1'
python -B lab/venue_http181.py --isolated
python -B lab/check176.py
python -B android/tools/lab174.py --rotations
node competition/planner/build.mjs
python -B competition/bundle182.py
python -B competition/rebuild182.py
python -B competition/replay182/test_audit.py -v
~~~

## 已复核

- 以暂存索引导出 D 盘新目录，缓存依赖离线安装。核对 676 个源码、资源和脚本输入的 Git 对象，工作副本部分为 CRLF。Maven 25 项通过，1 项 VenueGraphTest 跳过。真实服务联调均为一次性 H2。临时双实例、Web 登录、Android JVM 客户端、隐私资料、签到三轮、重复请求、改址申请与回执通过。场馆页小知改由页头打开，避免窄屏浮窗遮挡地图和对比数字。390 与 1366 宽均已复查。远程 CI 配置增加了回归命令，本批未执行托管工作流。
- 离线包采用最小构建依赖。首次重建缺少 TypeScript，生成页面的运行时类型字段相差 13 字节，已将其纳入锁文件。空目录重新安装后，独立 HTML 与包内原件逐字节一致，1366、390、320 三种宽度和四种观察顺序通过。离线评测用合成数据，6 项 Python 回放测试覆盖错误、缺轮、撤回和样本分离。详见[试验记录约定](../competition/replay182/README.md)。
- 输出目录 outputs/contest182 中，仅 CampusMind.zip 是匿名演示候选。包含离线页、观察页和可运行的精简源码。机器通用规则及本地已知身份、学校、校区词表未命中。一次中间版本的文件校验摘要含类似电话的数字串，经核对属于哈希；保留扫描规则并复核最终包。严禁将 internal、全量工程、真实地图、测试报告或个人记录一并外发。
- 构建物的校验清单由 competition/release182.py 在干净的 batch-182 标签下生成。先将本次移动检查输出的 PASS 行和二维码自检行保存到 android/check180.log，再用 python android/tools/pack180.py outputs/contest182/internal 整理移动包。构建时间及测试签名会改变包指纹，每次复现另行留档。

[现场复核单](FIELD182.md)涵盖跨设备、改址和签到演示、真人试点、步行核对与匿名审读。未组织真人、未上传比赛系统。

真机、异机、实地步行、真人研究及资格审核待核。仅离线演示包可进入匿名人工审读。
