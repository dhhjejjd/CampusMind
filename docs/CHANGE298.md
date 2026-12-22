# 多设备保存计划

计划保存是带版本的全量替换。漏传 ids 的偏好请求曾被解释为清空列表。现拒绝缺失、纯空白和重复参数，明确的空字符串仍用于移除最后一项。用户锁与 revision 检查继续生效。合法的非空子集仍表示用户替换列表，接口不支持增量合并。

PlanReviewTest 七项通过，node ui/tests/handoff283.cjs 十二项通过。python -B lab/mobile257.py 覆盖 Android JVM 接续，未验证实体手机双端联调。
