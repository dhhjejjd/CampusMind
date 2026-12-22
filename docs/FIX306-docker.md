# Docker 构建与缓存回归

第305批的远端失败原因为 Maven Central HTTP 429。Dockerfile 现在使用仓库内的 central205 镜像设置，并以有限间隔重试依赖解析。

第306批修正了回归测试范围。`Pragma` 和 `Vary: Authorization` 仅对个人计划接口断言，学习求助接口不被错误套用。重新打包 WAR 后，`lab/help192.py --api-only` 的账号隔离、复习本、计划接续、撤回和缓存回归通过。远端 Docker 构建结果仍以新 CI 为准。
