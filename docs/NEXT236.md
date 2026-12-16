# 236 · 独立学校部署配置预检

使用 Python 3.10+ 和 PyYAML 6，在受控的工程副本根执行以下命令。只生成配置和新密钥，不启动服务、不修改现有数据库。示例编号 west 对应项目 cm236_west，槽位 1 的三个回环端口依次为 24003、24004、24005。

~~~sh
python -B lab/site236.py create west 1
python -B lab/site236.py check west 1
python -B -m unittest lab.test_site236 -v
~~~

文件保存在 .private/sites236/west，禁止上传。校名代号限 2 到 20 个小写英文字母或数字，以字母开头。槽位 0 到 999。同一工程内通过排他创建目录和槽位文件阻止重复配置，网络、命名卷、模型目录和凭据独立。生成中断保留占位，先人工核实。校验比较当前模板、槽位归属与密钥文件摘要，能发现误替换，不能防御拥有宿主机写权限的人。

如另有 Docker 环境，在工程根的干净终端中仅检查解析。不得继承其他部署的环境变量，特别是密钥和 Compose 项目名。勿输出完整解析结果。

~~~sh
docker compose --project-directory . --env-file .private/sites236/west/compose.env -f .private/sites236/west/compose.json -p cm236_west --profile ai --profile ops config --quiet
~~~

当前 lab/deploy.sh、lab/wait-replica.sh、lab/compose-mysql.sh 固定使用 zhixing_campus 与原私有目录，不可用于上述配置。只读课程初始化脚本和演示账号模板仍共用。本轮离线两组测试在临时目录通过，覆盖端口及资源名称不交叉、拒绝槽位冲突、环境文件误换和不安全挂载。尚未验证真实 Docker 启动、其他工程与宿主端口占用、不同学校账号与数据切换。后续须核对既有资源、接入独立初始化流程、实施双校读写与撤权测试，再安排上线。
