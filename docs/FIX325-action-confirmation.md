# Action Card 确认语义

## 现象

服务端 `AgentActionCards` 创建卡片时把卡片级 `requiresConfirmation` 固定写成 `true`，前端 `normalizedCards` 也拒绝任何非 `true` 的卡片。当前产品卡片碰巧都含有至少一个确认动作，因此界面暂时没有差异；若以后增加只读卡片，卡片级提示会错误地把查看动作描述成写入确认。

## 修复

- 服务端先构造动作列表，再由 `withActions` 统一推导卡片级 `requiresConfirmation`：只要任一动作需要确认就是 `true`，全部为只读动作时是 `false`。卡片字段不再单独接收一个可能漂移的常量。
- 前端新增 `requiresConfirmation(actions)`，`normalizedCards` 先核对每个动作是否与服务器白名单一致，再要求卡片级布尔值等于动作列表的推导结果。卡片级字段被篡改或动作确认标记被放宽时，整张卡片被拒绝。
- 现有推荐、换场、冲突与笔记卡片的动作集合不变，因此当前产品卡片的确认流程保持原样。

## 验证

`AgentActionCards319Test` 增加只读动作推导为 `false`、混合动作推导为 `true`、当前卡片与动作聚合一致的断言。`node ui/tests/actionCards325.cjs` 使用生产 TypeScript 校验器验证正常卡片通过，卡片级篡改和确认动作被放宽均返回空列表；纯只读与混合动作的聚合结果分别为 `false` 和 `true`。Java 聚焦测试、前端类型检查与完整构建随后共同复验。

## 边界

该不变量保证卡片提示和动作标记一致，不替代具体写接口自身的权限、时效、幂等与用户确认。测试使用合成消息和本地模块，不代表真实浏览器操作或生产请求量已经验证。
