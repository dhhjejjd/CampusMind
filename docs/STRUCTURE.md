# 源码分层与命名

当前源码按职责和运行边界组织。入口文件保留在各自根目录，其余生产代码不散落在 `campus/` 或 `ui/src/` 根下。此次整理只迁移位置、调整可见性和导入，不改变数据库、接口路径、业务规则或权限判断。

## Java 后端

`src/main/java/campus/` 根目录不再保存生产类。98 个类型位于六个职责包：

| 包 | 当前类型数 | 职责 |
| --- | ---: | --- |
| `controller` | 17 | HTTP 入口、参数绑定与响应状态 |
| `service` | 48 | 业务编排、规划、持久化边界和外部服务适配 |
| `agent` | 9 | 意图分类、工具契约、模型请求和审批约束 |
| `security` | 5 | 身份、令牌、设备证明与受控网关 |
| `config` | 6 | 应用启动、数据库、公共配置与构建信息 |
| `model` | 13 | 可共享的数据形状、动作策略和公开目录规则 |

`AiGateway` 与 `RoundCommand` 从较大的控制器文件中独立出来。测试继续以生产包为边界：控制器映射测试位于 `campus.controller`，领域策略测试位于 `campus.model`，安全与规划测试分别位于 `campus.security` 和 `campus.service`。Maven 编译 98 个生产类型，157 项测试通过，1 项需要外部图谱实例的测试按原设计跳过。

## Vue 前端

`ui/src/` 根目录只保留 `main.ts` 与 `App.vue`。其余文件按四个目录组织：

| 目录 | 内容 |
| --- | --- |
| `views/` | 路由页面：工作台、活动、筹备、知识库、对话、地图、大屏、运维、审计、个人中心和登录 |
| `components/` | 可复用交互、领域面板及 `components/services/` 下的服务工作台 |
| `services/` | 状态、路由、HTTP、意图、规划、日历、推荐和浏览器能力模块 |
| `assets/` | 样式、图片、活动主题素材与场馆配置 |

历史批次编号已从生产组件和逻辑文件名移除，例如 `Arrival230.vue` → `ArrivalView.vue`、`StudyCard261.vue` → `StudyCard.vue`、`today180.ts` → `today.ts`、`wishPriority233.ts` → `wishPriority.ts`。`bay-217.webp` 和 `guide-217.webp` 的 `217` 表示响应式图片宽度变体，不是迭代批次，因此保留。

## 门禁与复核

运行 `python -B lab/structure324.py` 检查目录边界、包声明、文件类型和批次命名。`npm run typecheck` 与 `npm run build` 验证所有迁移后的导入和资源路径；浏览器夹具仍直接挂载生产组件，不另存一份测试实现。

海岸意象图片的人工复核记录在 [匿名材料扫描与素材复核](../competition/blind-review/README.md)。图片和校区布局仍可能引发地点联想，匿名导出继续排除原图并替换为占位图，候选状态保持 `BLOCKED`。
