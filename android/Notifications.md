# 个人通知

## 0.6 新增行程变化

学生本人登录后，首页每 60 秒及返回前台时读取一次最新计划和票夹，计划页回到前台时重新读取。正在使用相机、处理私库、编辑对话时不启动首页轮询。用户手动启用本次登录的个人通知后，首页的完整核对结果可以触发行程提醒。相同风险去重，首次看到无风险安排时静默。新版本、改址、新增冲突或通勤不可达提示仅带通用文字。点击后重新读取，不会代为报名或确认。通勤数据缺失时只提示手动核对。

系统通知只在已获得权限的会话中发送。拒绝权限仍可查看首页、计划、票夹。关闭开关或退出后取消当前两种提醒。行程提示默认 15 分钟后过期，待办提示默认 30 分钟后过期。两者用不同通知编号和独立的一次性点击标识，普通锁屏设置为不显示。系统是否实际显示仍需真机验证。

## 使用范围

本次登录默认关闭。点按“本次登录开启个人通知”后，Android 13 及以上请求系统通知权限。Android 8.0 及以上使用独立的“个人待办”渠道。拒绝权限或关闭该渠道时仍可手动查看待办。再次启用前可点击开关下方的说明进入系统设置。系统允许通知后，仍需用户在本次登录主动打开开关。

开启后，应用在前台完成一次检查，间隔 30 秒再检查；从后台返回会立即重新请求。此前已经到期且尚未完成的待办会汇总提示。应用进入后台时暂停，离线、系统休眠或登录失效都可能延迟通知。没有后台常驻服务、外部推送、闹钟或锁屏准点送达保证。

## 数据与隐私

- 数据来自当前登录会话的 GET /compat/todo。服务端仅返回本人未完成事项。比较同一响应的 due_at 和 now，两者均为 Unix 秒。相等即到期。
- 去重只在当前内存会话有效。相同 task_id 和 due_at 的多条记录只提示一次，延期后的新到期时间可以再次触发。清空列表后删除已结束轮次。连续同步无新到期项时不会重复弹出。关闭再开启不会清除本次会话的去重状态。
- 通知只显示通用文本，隐藏待办正文、用户身份和数量。点击仅导航，不会自动处理业务。仅当前会话有效的点击可跳转。登录失效或进程重建后需重新登录。
- 暂停、关闭、退出或切换账户后，旧请求的结果即使返回也会被丢弃。关闭通知或退出时撤下已有提醒。系统通知渠道可能保留，应用不把通知开关、任务信息或令牌写入持久化存储。
- Android 通知服务接收请求与用户实际看到通知是不同环节。勿扰模式、设备策略等可能影响呈现。

## 可复现的纯逻辑检查

在 android 目录用 JDK 17 运行以下 PowerShell 命令。工具目录应含 Android API 34 的 android.jar 和主机测试用的 org.json 实现 json.jar。测试不会登录账号、访问网络或调用系统通知服务。

~~~powershell
$lib = $env:CAMPUS_ANDROID_TOOLS
$out = Join-Path $env:TEMP ("cm-notice-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $out | Out-Null
javac --release 17 -proc:none -encoding UTF-8 -cp "$lib/android.jar" -d $out src/Api.java src/PlanApi.java src/TicketAction.java src/Today.java src/TaskNotice.java tools/NoticeProbe.java
if ($LASTEXITCODE) { throw "compile failed" }
java -cp "$out;$lib/json.jar" app.campusmind.mobile.NoticeProbe
~~~

本次结果为 PASS DueRounds 15 synthetic checks。覆盖到期前一秒、边界、重复、顺序变化、延期、会话切换、空列表及非法时间输入等合成数据。测试只证明时序判断，未验证系统 API 真实送达。

## 真机验收清单（待验证）

1. Android 8 和 14 各一台。首次登录不弹权限请求，主动开启后分别检查通知渠道和权限弹窗。
2. 拒绝授权或关闭系统渠道，检查应用内可继续操作。恢复权限后再次手动开启。
3. 创建两个即将到期的个人待办，保持前台，核对各轮仅一次提示。点开通知，检查进入待办列表，锁屏不泄露正文。
4. 延期其中一项，确认新时间到达后才再次提示。将设备时钟分别拨快和拨慢，再核对服务端时间。
5. 切到后台跨过截止时间，返回后核对补发。中断网络后恢复，确认不使用本地时钟自行生成到期结果。
6. 请求尚在进行时登出并换号。确认旧通知消失，旧请求返回不会提示新账号，重启应用不恢复开关状态。

参考 [通知运行时权限](https://developer.android.com/develop/ui/views/notifications/notification-permission)、[通知渠道](https://developer.android.com/develop/ui/views/notifications/channels) 与 [PendingIntent](https://developer.android.com/reference/android/app/PendingIntent)。
