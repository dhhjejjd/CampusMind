# 匿名发布检查（仅内部）

以项目根为当前目录，Python 3.13 标准库实测。不要把检查器、内部报告或词表发给评委。

~~~powershell
python -B competition/audit/test_check.py
python -B competition/audit/check.py target/ROOT.war --report competition/audit/war172.json
python -B competition/audit/check.py target/ROOT.war --skip-vendor --report competition/audit/war172-app.json
python -B competition/audit/check.py ui/src src/main/java init.sql --report competition/audit/source172.json
~~~

退出 1 表示规则命中，退出 2 表示仅有人工审查项或检查失败，退出 0 仅代表给定规则未命中。可加 --terms 与项目外的 UTF-8 纯文本词表路径，每行一项，补充学校别名、全部队员、导师、学号与缩写。此轮未提供完整内部词表，不能覆盖所有个人名称。报告只记录类别与相对位置哈希，不含匹配片段。限制为 8 万条目、6 层、单条 128 MiB、累计展开 1 GiB。不得覆盖输入路径。只在受控副本执行，清单外的文件不自动排除。

2026-12-15 检查 172-cloud。全量 WAR 在首版规则下扫描，后续优化匹配并提供排除第三方 JAR 的快速检查。源码报告来自扫描时工作树，独立于已构建 WAR。命中数按条目与规则计，不能相加推算泄露人数或真实秘密数。依赖许可证、样例标记、时间戳、压缩资源可误报。原版校区地名和学校名称已命中，禁止将原版直接当作匿名发行版。应保留授权与归属声明，不可为了匿名而删除依赖的法定声明。

复核构建入口、登录、地图、首页、工作面板、大屏、导航、截图及备用数据，尤其是 CampusMap.vue、Home.vue、Login.vue、Map.vue、RoleDesk.vue、Screen.vue 以及源配置、地图瓦片和图片文件名。检查所有图片 EXIF、背景校徽与水印、视频逐帧画面及音轨、PPT 母版和备注、打包后的编译代码与调试符号、文档作者、外链和二维码。工具检查 ZIP 类归档、GZIP、常见文本与原始字节特征，不执行 OCR、媒体解码、字节码反编译或完整元数据解析。编码异常、加密归档、跳过的依赖和不支持格式均须另行复核。
