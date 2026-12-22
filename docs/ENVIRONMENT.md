# 环境配置记录

已提供 `tools/activate-campus.ps1`。它通过环境变量或仓库相对目录配置 MySQL 8.4、Tomcat、H2 和浏览器，不写死业务服务地址。

当前机器实测：Node 24.18、npm 11.16、Python 3.13、MySQL 8.4.11、Tomcat 10.1.34、Chrome、H2 可用。系统 Java 为 21.0.12，项目使用 release 17 兼容编译。第 296 批已在独立 JDK 17.0.10 上运行测试。执行 `& ./tools/activate-campus.ps1` 后核对 `java --version` 和 `javac -version`。可用 CAMPUS_JAVA_HOME 显式指定 JDK，路径无效即停止。

已通过：Maven 测试、前端 typecheck/build、MySQL 8.4.11 空库/旧库/中断迁移、临时 Tomcat 求助与跨设备行程、Android 离线一致性和 APK 签名检查。
