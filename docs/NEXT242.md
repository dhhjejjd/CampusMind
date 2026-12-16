# 242 · 版本一致性

CI 在网页验收后归档 web-identity.json 与 WAR；受控模型任务和正式镜像发布仍需各自的触发条件。生成镜像后单独记录每个推送摘要，切勿将普通推送视为已通过设备或模型验收。

赛前在可信目录放入 ROOT.war、CampusMind.apk、identity.json 和 receipts.json。identity 对象包含 commit（40 位）、war、apk、web、frontend、ai、prompt（文件或镜像内容 SHA-256 小写十六进制，镜像去掉 sha256 前缀）及 model（固定版本名）。按实际部署版本采集。每份受控回执以 checks、integration、emulator、device、models 之一为键，含 identity 完整快照、result 为 passed 和 report_sha256。报告命名为键加 .report，严禁放凭据、原图和学生数据。

运行 python lab/evidence242.py --verify 受控目录。缺项、跳过、提交不符、文件内容不符均停止。此检查只验证材料一致性，不签发资格，也不能证明手填回执真实。仍须核对报告来源、实际部署摘要和授权。
