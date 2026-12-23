# 321 · 集成测试 Maven 限流重试

GitHub Actions 运行 `51274076371` 的 `checks` 全部通过，但 `integration` 在启动 JUnit 前失败。日志显示 Maven Central 对 POM 与元数据请求连续返回 HTTP 429，依赖未能解析；业务测试尚未执行。

此前只有 `checks` 的打包步骤使用有界重试，`integration` 的 `mvn -B -Pstack-it verify` 仍会一次限流即失败。现在两个步骤都调用 `lab/run_maven_ci.sh`。脚本启用 `pipefail`，最多按 0、15、45 秒间隔重试三次，只对 HTTP 429 或 5xx 进入重试，随后切换到仓库已有的 Maven Central 镜像设置。真实编译或测试失败不会触发镜像回退。

`lab/ci_maven_retry321.py` 在常规 CI 中检查两个入口都使用该脚本、脚本保留有界重试和镜像回退，并确认工作流不再直接运行没有重试的集成 Maven 命令。本次本地验证覆盖脚本语法、静态门禁和纠错索引；云端业务结果以重新运行后的 Actions 为准。
