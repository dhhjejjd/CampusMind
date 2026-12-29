# 双节点本机读请求复核

环境为 Windows、16 个逻辑 CPU、Python 3.13.10、Java 21.0.12.1、两套 Apache Tomcat 10.1.34、一个共享 H2 TCP 库和独立的资格检查 JVM。每轮使用全新临时目录及回环端口。10 个独立合成登录会话中 3 个具有学生身份。结果仅代表一次本机便携部署，未覆盖 Docker、生产网关、分布式限流、跨机网络、写事务、长期稳定性或真人用户。

从工程根目录构建 target/ROOT.war，准备 .runtime/apache-tomcat-10.1.34 和 .runtime/h2.jar，确保 Python 已安装 psutil，临时盘至少有 512 MiB 可用。执行以下命令。临时生成的登录凭据仅供本轮子进程使用，报告只输出计数和摘要。

~~~sh
python -B lab/test_dualnode_reads.py
python -B lab/dualnode_reads.py --historical
python -B lab/dualnode_reads.py
~~~

历史记录只留存 HTTP 200 汇总，缺少原始请求轨迹和 WAR 摘要。原始 705.7 RPS 来自 12 并发混合请求，1200 个 HTTP 200、约 1.701 秒、P95 38.95 毫秒。每个接口只命中一个节点。独立的身份查询探针没有返回 gzip 头，无法推断整个套件的压缩情况。两轮重测均验证 X-Node、HTTP 200、解码后 JSON 结构，并检查身份与个人计划归属。计时包含客户端建连、解压和校验，不能据此推断两版应用的性能升降。

|调度|大屏 16 并发，2400 次|混合 12 并发，1200 次|混合路由覆盖|
|---|---|---|---|
|历史索引回放|608.46 RPS，P95 63.38 ms|619.47 RPS，P95 40.68 ms|每个接口仅访问一个节点，身份、历史、状态分别使用 5 个账号，计划使用 3 个学生账号|
|均衡回放|614.14 RPS，P95 65.29 ms|577.98 RPS，P95 53.90 ms|各接口在每个节点执行 150 次，前三项覆盖全部 10 个账号，计划覆盖全部 3 个学生账号|

重测每轮均先验证 10 个身份可以在两个节点查询自身，匿名身份、历史、计划请求被拒绝，匿名大屏可读。另有 40 次大屏预热。两轮计时请求均 3600/3600 通过。大屏是允许匿名访问的公开接口，本次请求附带令牌。状态接口存在公开回退，校验器要求身份态才有的个人字段。大屏、历史与状态实际返回 gzip，身份和计划未压缩。吞吐量由通过校验的样本数除以整轮秒数计算。分位数对通过校验的请求取最近秩。仓库按 LF 存储代码，两份新回执的 runner_sha256 对应实跑 Windows CRLF 字节。历史原件摘要可用 original 对象以缩进 2 序列化，附末尾换行，再转为 CRLF 后复算。

## 真实 Docker/MySQL 集群压测

`run_docker_cluster_bench.py` 是与上面 H2 回环回执分开的真实容器压测入口。它要求 `compose.yaml` 的 Nginx、双 Web、MySQL 主从、Redis、RabbitMQ 和 FastAPI 服务实际运行，使用运行者在本机准备的至少两个学生账号，压测三个只读接口以及受控的“预览 → 确认 → 撤回”待办写路径。脚本通过 `SHOW REPLICA STATUS` 和 `docker stats` 采集主从状态、CPU 峰值与内存峰值，回执不保存账号、令牌、密码或本机路径。

```powershell
docker compose --env-file .private/compose.env --profile ai up -d --build
python -B competition/dualnode/run_docker_cluster_bench.py `
  --env-file .private/compose.env `
  --accounts-file .private/accounts.json `
  --out competition/dualnode/docker-cluster-receipt.json `
  --require-measured
python -B competition/dualnode/verify_docker_cluster_bench.py
```

如果 Docker 守护进程、MySQL 主从、FastAPI 或真实账号未就绪，运行器会生成 `status=pending_external`，不填入任何吞吐或延迟数字；离线验签器会拒绝把待实跑回执伪装成实测结果。该脚本不能把 `balanced.json` 的共享 H2 结果冒充 Docker 集群容量。
