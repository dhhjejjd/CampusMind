# 盲审导出跨端路由

## 现象

匿名源码导出会删除 `src/main/webapp/*.jsp`，但 Android、Vue 和遗留静态脚本仍请求这些 JSP 转发壳。导出源码可以编译，Android 聊天、待办、互助与学习入口却会得到 404；Web 端的私有计划、提醒和多个兼容工作台也有同类断链。

## 根因

开发部署依靠单行 JSP 转发到 `CampusController` 的 `/compat/*` 路由，但导出器只排除了 JSP 文件，没有迁移客户端请求路径。`alerts`、`preference`、`release` 与 `todo` 也只有 JSP 入口，没有可由导出包直接调用的 Spring 映射。

## 修复

- Android 生产代码、JVM 测试和探针统一改用 `/compat/student-chat`、`/compat/todo`、`/compat/study-help`、`/compat/demand`、`/compat/peer-study` 与 `/compat/study-lab`。
- `CampusController` 增加 `/compat/alerts`、`/compat/preference`、`/compat/release` 与 `/compat/todo`。发布信息接口同时自行设置私有缓存和 JSON 内容类型。
- `export_submission.py` 对导出包中的 `ui/`、`android/` 和 `src/main/webapp/` 客户端引用统一把旧 JSP 路径改写为对应 `/compat/*` 路由。
- 导出前扫描客户端代码，禁止残留 JSP 路径；Android 的每个 `/api/*`、`/compat/*` 字面量以及所有客户端的 `/compat/*` 引用都必须匹配导出源码中的 Spring 映射，否则拒绝生成包。

## 验证

- `python -B -m unittest competition.test_export_submission -v`：8 项通过，包含未解析 JSP 路径和缺失后端映射两类负例。
- `python -B competition/export_submission.py --out outputs/review-fix353`：生成 447 个文件，客户端 JSP 引用为 0。
- 在该导出目录执行 `npm ci --ignore-scripts --no-audit --no-fund`、`npm run build` 与 `mvn -B -DskipTests package`：前端类型检查、生产构建、Java 编译、测试编译和 WAR 打包通过。
- 在隔离的 H2/Tomcat 实例上使用真实学生与管理员会话验证：待办、提醒、偏好、学生聊天、学习求助、互助列表与学习实验室按实际方法返回预期结果；互助需求 POST 正确进入业务鉴权，发布信息对学生返回 403、对管理员返回带 `private,no-store` 的 JSON。

## 边界

这证明导出的 Web 源码可构建、客户端静态路由均存在后端映射，且对应控制器在隔离服务上按真实方法和身份可用。未在 Android 真机或独立模拟器上安装该导出包，也未把导出包的空账号环境当作完整生产部署；真实设备交互仍需单独验收。
