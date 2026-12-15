# 第三批运行与恢复

## 本机模型及隐私

启动已安装的 Ollama，让其仅监听本机 127.0.0.1:11434，确保 ollama list 包含 qwen2.5:7b。使用模型已有的本机权重。JVM 属性 campus.localModel 可选择已有模型标签，campus.modelTimeoutSeconds 设置 5 至 120 秒的单次截止时间（默认 90）。Java 17 HttpClient 固定访问回环 /api/generate；浏览器不能选择外部 URL。Docker 中回环指向容器自身，本次 Linux 容器没有该模型服务。此时继续用规则建议或人工编辑。

登录社团账号，选择自有场次的筹备方案。模型只接收枚举主题和经确认的人数；请求不含活动原文、名单、票码、凭证或私密备注。模型建议经 JSON 结构及长度校验。采用会替换当前编辑器的议程与物资并追加任务，确认保存才写入主库。服务端重新验证身份与所有权。查询资料走独立的限权检索，未启用跨会话模型记忆。知识库是项目操作指南，未经学校审核的内容未列为校方正式规定。

ai_plan_runs 记录请求号、主体、场次、模型标识、终态、耗时及词元数；不在此表保存提示词或输出。每人每十分钟最多八次。下次发起生成时清理超过三十天的元数据；没有请求时依赖维护任务。本机模型没有外部按词元计费，未测电费或机器成本。关闭浏览器的意外断连与点击取消是不同场景，服务端有截止时间。

## 网关与图数据库

默认 Nginx 使用轮询。运行 python lab/balancer.py least-connections --out nginx.selected.conf 或选择 ip-hash。在下次受控部署前设置 CAMPUS_NGINX_CONFIG=./nginx.selected.conf。配置需由维护者检查后再加载。lab/balancer_test.py 使用独立的回环 Nginx，不修改常用入口。

通过指定数据库的维护账户执行 lab/graph-indexes.cypher，为 Activity.id 和 Student.id 建立查找索引，等待上线。初装部署脚本已接入该迁移。已有 MySQL 库执行 lab/ai-plan.sql，保留原有账号和历史卷。恢复上一版 WAR 时可以保留新增表与索引。容器升级先保留原镜像及 runtime/ROOT.war，再替换项目的两个应用服务。主库重启后执行 sh lab/wait-replica.sh，等待复制双线程及一笔已提交 GTID 均就绪，再运行历史目录与复制回归。

## 复测入口

已登录本机或实验机的操作者设置 CAMPUS_TEST_CREDENTIALS 指向私有演示账号 JSON。CAMPUS_URL 是应用网关，CAMPUS_WEB1_URL、CAMPUS_WEB2_URL 分别指向两个应用节点。lab/assistant_regression.py --report 结果.json 检查真正推理，仅在提供 Ollama 的环境执行。lab/help_test.py、lab/batch1_test.py、lab/identity_test.py 和 verify.py 延续既有入口。所有写测试仅对授权的隔离合成实验库运行。建议先完成模型与课程功能验收，再独立进行持续性能采样。
