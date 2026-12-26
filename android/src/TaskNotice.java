package app.campusmind.mobile;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.util.HashSet;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.Executor;
import java.util.concurrent.RejectedExecutionException;
import org.json.JSONArray;
import org.json.JSONObject;

/** One in-memory reminder session. State changes and notification publication run on the UI thread. */
final class TaskNotice {
    private static final String CHANNEL = "personal_due_v1";
    private static final String ACTION = "app.campusmind.mobile.OPEN_TODO";
    private static final String PERMISSION = "android.permission.POST_NOTIFICATIONS";
    private static final int REQUEST = 17402, NOTIFICATION = 17403;
    private final Activity activity;
    private final Executor executor;
    private final NotificationManager manager;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable poll = this::sync;
    private final DueRounds rounds = new DueRounds();
    private Api api;
    private boolean foreground, enabled, awaiting;
    private volatile long generation;
    private static final int PLAN_ID = 18003;
    private static final String PLAN_ACTION = "app.campusmind.mobile.REVIEW_PLAN";
    private final Today.Rounds reviewed = new Today.Rounds();
    private String tap, planTap;
    private Button toggle;
    private TextView status;
    private String detail = "";

    TaskNotice(Activity a, Executor executor) {
        activity = a;
        this.executor = executor;
        manager = a.getSystemService(NotificationManager.class);
        cancel();
        cancelPlan();
    }

    void bind(Api api) {
        reset();
        this.api = api;
    }

    void reset() {
        stop("");
        api = null;
        toggle = null;
        status = null;
        rounds.clear();
        reviewed.reset();
    }

    private void cancel() {
        tap = null;
        if (manager != null) manager.cancel(NOTIFICATION);
    }

    private void stop(String explanation) {
        enabled = awaiting = false;
        generation++;
        handler.removeCallbacks(poll);
        cancel();
        cancelPlan();
        detail = explanation;
        render();
    }

    void pause() {
        foreground = false;
        generation++;
        handler.removeCallbacks(poll);
    }

    void resume() {
        foreground = true;
        sync();
    }

    private boolean allowed() {
        if (manager == null || !manager.areNotificationsEnabled()) return false;
        if (Build.VERSION.SDK_INT >= 33 && activity.checkSelfPermission(PERMISSION) != PackageManager.PERMISSION_GRANTED)
            return false;
        NotificationChannel channel = manager.getNotificationChannel(CHANNEL);
        return channel != null && channel.getImportance() != NotificationManager.IMPORTANCE_NONE;
    }

    void controls(LinearLayout parent) {
        toggle = new Button(activity);
        toggle.setMinHeight((int)(52 * activity.getResources().getDisplayMetrics().density));
        status = new TextView(activity);
        status.setTextSize(14);
        status.setMinHeight((int)(48 * activity.getResources().getDisplayMetrics().density));
        status.setFocusable(true);
        toggle.setOnClickListener(v -> {
            if (enabled) { stop(""); return; }
            if (api == null || awaiting || manager == null) return;
            if (Build.VERSION.SDK_INT >= 33 && activity.checkSelfPermission(PERMISSION) != PackageManager.PERMISSION_GRANTED) {
                awaiting = true;
                render();
                activity.requestPermissions(new String[] {PERMISSION}, REQUEST);
            } else enable();
        });
        status.setOnClickListener(v -> {
            try {
                activity.startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(Settings.EXTRA_APP_PACKAGE, activity.getPackageName()));
            } catch (Exception unavailable) {
                Toast.makeText(activity, "请从系统设置查看通知权限", Toast.LENGTH_SHORT).show();
            }
        });
        parent.addView(toggle);
        parent.addView(status);
        render();
    }

    private void render() {
        if (toggle == null) return;
        toggle.setEnabled(api != null && !awaiting && manager != null);
        toggle.setText(enabled ? "关闭个人通知" : awaiting ? "等待通知权限" : "本次登录开启个人通知");
        status.setText((detail.isEmpty() ? "" : detail + "\n")
            + "前台每 30 秒查待办。学生首页每分钟及返回时查行程。通知隐藏内容。点此查看系统通知设置。");
    }

    void permission(int request) {
        if (request != REQUEST || !awaiting || api == null) return;
        awaiting = false;
        if (Build.VERSION.SDK_INT >= 33 && activity.checkSelfPermission(PERMISSION) == PackageManager.PERMISSION_GRANTED) enable();
        else stop("未获通知权限，仍可在应用内查看待办与计划。");
    }

    private void enable() {
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, "个人待办", NotificationManager.IMPORTANCE_DEFAULT));
        if (!allowed()) { stop("应用或待办通知渠道已关闭。"); return; }
        enabled = true;
        detail = "";
        render();
        sync();
    }

    void sync() {
        if (!foreground || !enabled || api == null) return;
        if (!allowed()) { stop("系统通知不可用，请检查权限。"); return; }
        handler.removeCallbacks(poll);
        final long attempt = ++generation;
        final Api current = api;
        try {
            executor.execute(() -> {
                if (attempt != generation) return;
                try {
                    DueRounds.Snapshot snapshot = DueRounds.read(current.get("/compat/todo"));
                    handler.post(() -> {
                        if (attempt != generation || current != api) return;
                        if (!allowed()) { stop("系统通知不可用，请检查权限。"); return; }
                        try {
                            if (snapshot.due.isEmpty()) cancel();
                            else if (rounds.fresh(snapshot)) publish();
                            rounds.accept(snapshot);
                            detail = "";
                            render();
                            handler.postDelayed(poll, 30_000L);
                        } catch (RuntimeException failure) {
                            stop("无法发送待办通知。");
                        }
                    });
                } catch (Exception failure) {
                    final boolean auth = failure instanceof SecurityException;
                    handler.post(() -> {
                        if (attempt != generation || current != api) return;
                        if (auth) { stop("登录或访问权限已变化，请重新登录。"); return; }
                        detail = "本次同步未完成，稍后自动重试。";
                        render();
                        handler.postDelayed(poll, 30_000L);
                    });
                }
            });
        } catch (RejectedExecutionException closed) {
            stop("待办检查已停止。");
        }
    }

    private void cancelPlan() {
        planTap = null;
        if (manager != null) manager.cancel(PLAN_ID);
    }

    void plan(Today view) {
        if (!foreground || !enabled || api == null) return;
        try {
            if (!allowed()) { stop("通知权限已关闭，仍可在应用内核对计划。"); return; }
            if (!view.snapshot.reviewComplete) return;
            if (reviewed.changed(view)) {
                planTap = UUID.randomUUID().toString();
                Intent intent = new Intent(activity, activity.getClass()).setAction(PLAN_ACTION)
                    .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP)
                    .putExtra("tap", planTap);
                PendingIntent pi = PendingIntent.getActivity(activity, PLAN_ID, intent,
                    PendingIntent.FLAG_CANCEL_CURRENT | PendingIntent.FLAG_ONE_SHOT | PendingIntent.FLAG_IMMUTABLE);
                manager.notify(PLAN_ID, new Notification.Builder(activity, CHANNEL)
                    .setSmallIcon(android.R.drawable.ic_popup_reminder)
                    .setContentTitle("CampusMind")
                    .setContentText("个人安排有更新，点按核对。")
                    .setVisibility(Notification.VISIBILITY_SECRET)
                    .setTimeoutAfter(15 * 60_000L).setAutoCancel(true).setContentIntent(pi).build());
            }
            reviewed.accept(view);
        } catch (RuntimeException unavailable) {
            stop("无法显示通知，可在首页核对计划。");
        }
    }

    boolean acceptPlan(Intent intent) {
        if (api == null || !enabled || planTap == null || intent == null
                || !PLAN_ACTION.equals(intent.getAction()) || !planTap.equals(intent.getStringExtra("tap"))) return false;
        cancelPlan();
        return true;
    }

    private void publish() {
        tap = UUID.randomUUID().toString();
        Intent intent = new Intent(activity, activity.getClass()).setAction(ACTION)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP)
            .putExtra("tap", tap);
        PendingIntent pi = PendingIntent.getActivity(activity, NOTIFICATION, intent,
            PendingIntent.FLAG_CANCEL_CURRENT | PendingIntent.FLAG_ONE_SHOT | PendingIntent.FLAG_IMMUTABLE);
        Notification summary = new Notification.Builder(activity, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_popup_reminder)
            .setContentTitle("CampusMind")
            .setContentText("有待办已到提醒时间，点按查看。")
            .setVisibility(Notification.VISIBILITY_SECRET)
            .setTimeoutAfter(30 * 60_000L)
            .setAutoCancel(true).setContentIntent(pi).build();
        manager.notify(NOTIFICATION, summary);
    }

    boolean accept(Intent intent) {
        if (api == null || !enabled || tap == null || intent == null || !ACTION.equals(intent.getAction())
                || !tap.equals(intent.getStringExtra("tap"))) return false;
        cancel();
        return true;
    }
}

/** Device clocks are deliberately absent. Keep just the last successfully observed active rounds. */
final class DueRounds {
    static final class Snapshot {
        final Set<String> due = new HashSet<>();
    }
    private final Set<String> sent = new HashSet<>();

    static Snapshot read(JSONObject response) throws Exception {
        long now = response.getLong("now");
        if (now <= 0) throw new IllegalArgumentException();
        JSONArray tasks = response.getJSONArray("tasks");
        Snapshot snapshot = new Snapshot();
        for (int i = 0; i < tasks.length(); i++) {
            JSONObject task = tasks.getJSONObject(i);
            long deadline = task.getLong("due_at");
            String id = UUID.fromString(task.getString("task_id")).toString();
            if (deadline <= 0) throw new IllegalArgumentException();
            if (deadline <= now) snapshot.due.add(id + "/" + deadline);
        }
        return snapshot;
    }

    boolean fresh(Snapshot result) { return !sent.containsAll(result.due); }
    void accept(Snapshot result) { sent.clear(); sent.addAll(result.due); }
    void clear() { sent.clear(); }
}
