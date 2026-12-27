# 多跳检索对照（受控合成开发集）

measure.py 固定生成 36 条事实和 30 道题，按同一题交错送入普通 RAG 与规则图扩展两组上下文。run.jsonl 只保存脱敏模型回执和哈希，默认命令均为离线复算。

运行：
python -B competition/daily-ai/multihop/measure.py
python -B competition/daily-ai/multihop/verify_run.py

当前回执的完整配对结果是普通 RAG 12/30、图扩展 30/30。RAG 在 18 道二跳/三跳题上拒答，图扩展完整保留关系链。两组都正确拒答 6 道不可答题。图扩展相对 RAG 的 18 次胜出和 0 次失败来自受控模板语料，**这是算法链路的可复算示例，不是生产 Qdrant/Neo4j 或通用大模型能力证明**。模板实验刻意不替代自然语言文档抽取，`test_production_graph.py` 只对生产解析、实体归一和排序函数做离线契约检查。

每条回答要求按事实顺序逐行引用，引用编号必须对应同一组上下文，禁止倒序、替换引用、尾部补充断言或把拒答加上引用。复算器校验题目、检索选择、提示哈希、模型、状态、响应哈希、令牌用量、时间和固定回执 SHA。--live NEW_FILE 仅在显式设置 DEEPSEEK_API_KEY 时运行，绝不覆盖冻结回执，且不应在 CI 中调用。

采集时的 measure.py 哈希保留在回执元数据中。当前复算同时检查 ai-service/ 与 multihop/archive/ 中的采集版 knowledge.py、graph_rag.py、content.py 快照；当前源码漂移或暂时缺失时仍可用归档复核，若两处都不匹配则拒绝。快照只用于验证本次回执的采集环境，不能把旧回执改写成新实验。CI 的 `campus-delivery / checks` 会直接运行 `verify_run.py`，防止归档和回执再次失配。

采集请求字段使用 `deepseek-chat`，供应商回执的 `model` 字段为 `deepseek-flash`。这表示路由解析名，二者不能当成同一个请求字段，回执校验会分别记录并拒绝未知返回名。

