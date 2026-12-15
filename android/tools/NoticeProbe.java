package app.campusmind.mobile;

import org.json.JSONObject;
import org.json.JSONArray;

/** Host-side synthetic data. No network, Android framework, real user or notification provider. */
public final class NoticeProbe {
    static final String A = "00000000-0000-4000-9000-000000000001";
    static final String B = "00000000-0000-4000-9000-000000000002";
    static int checks;
    static JSONObject row(String id, long due) throws Exception {
        return new JSONObject().put("task_id", id).put("due_at", due);
    }
    static DueRounds.Snapshot load(long now, JSONObject... tasks) throws Exception {
        JSONArray entries = new JSONArray();
        for (JSONObject task : tasks) entries.put(task);
        return DueRounds.read(new JSONObject().put("now", now).put("tasks", entries));
    }
    static void check(boolean condition) {
        checks++;
        if (!condition) throw new AssertionError("Check failed: " + checks);
    }
    public static void main(String[] args) throws Exception {
        DueRounds first = new DueRounds();
        JSONObject task = row(A, 100), other = row(B, 100);
        check(!first.fresh(load(99, task)));
        DueRounds.Snapshot received = load(100, task, task);
        check(received.due.size()==1 && first.fresh(received));
        check(first.fresh(received)); // simulated publish failure, no acknowledgement
        first.accept(received);
        check(!first.fresh(load(101, task)));
        check(first.fresh(load(102, task, other)));
        first.accept(load(102, task, other));
        check(!first.fresh(load(103, other, task)));
        check(!first.fresh(load(104, other)));
        JSONObject changed = row(A, 704);
        first.accept(load(104, changed, other));
        check(!first.fresh(load(703, changed, other)));
        check(first.fresh(load(704, changed, other)));
        first.accept(load(704, changed, other));
        check(!first.fresh(load(705, changed, other)));
        DueRounds second = new DueRounds();
        check(second.fresh(load(705, changed, other)));
        first.clear();
        check(first.fresh(load(705, changed, other)));
        first.accept(load(705, changed, other));
        first.accept(load(706));
        check(!first.fresh(load(707)));
        boolean bad = false;
        try { load(708, row("bogus",100)); } catch (Exception expected) { bad = true; }
        check(bad);
        bad = false;
        try { DueRounds.read(new JSONObject().put("tasks",new JSONArray())); } catch (Exception expected) { bad = true; }
        check(bad);
        System.out.println("PASS DueRounds " + checks + " synthetic checks");
    }
}
