package campus.schedule;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import com.fasterxml.jackson.databind.JsonNode;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import org.springframework.stereotype.Service;
import static campus.infra.Jdbc.rows;

/**
 * Deterministic, read-only 48-hour proactive risk radar for an authenticated student.
 * Executes SELECT queries only; performs no DDL, writes, locks, or outbound network calls.
 */
@Service
public class AgentProactiveRiskRadar {
    static final long WINDOW_SECONDS = 48L * 3600L;
    static final long TIGHT_TRANSIT_SECONDS = 15L * 60L;
    static final long CRITICAL_TRANSIT_SECONDS = 5L * 60L;
    static final long EXPIRY_URGENT_SECONDS = 15L * 60L;
    static final long HANDOFF_SOON_SECONDS = 2L * 3600L;
    private static final int MAX_RISKS = 6;
    private static final String DEFAULT_ORIGIN = "北门";
    private static final String ALT_ORIGIN = "东门";
    private static final String ROUTE_PATTERN =
        "/map[?]view=3d(?:&avoid=1)?&from=(?:%[A-F0-9]{2})+&dest=(?:%[A-F0-9]{2})+";

    private static final String UPCOMING_TICKETS =
        "SELECT t.event_id,e.title,e.place,e.starts,e.ends FROM tickets t " +
        "JOIN events e ON e.id=t.event_id " +
        "WHERE t.student=? AND t.state IN ('booked','in','offered') " +
        "AND (t.state<>'offered' OR t.expires>?) AND e.starts<? AND e.ends>? " +
        "ORDER BY e.starts,t.event_id";

    private static final String RELEVANT_WORKFLOWS =
        "SELECT id,kind,state,title,payload,venue,starts_at,ends_at,expires,task_id,batch_id " +
        "FROM agent_workflow WHERE owner_uid=? AND (" +
        "(state='draft' AND expires>? AND expires<=?) OR " +
        "(state='submitted' AND ((starts_at<? AND ends_at>?) OR (kind IN ('leave','repair') AND starts_at=0 AND ends_at=0)))" +
        ") ORDER BY COALESCE(NULLIF(starts_at,0),expires),id";

    private static final String OPEN_TODOS =
        "SELECT task_id,title,due_at FROM assistant_todo " +
        "WHERE owner_uid=? AND stage='open' AND due_at>=? AND due_at<? " +
        "ORDER BY due_at,task_id";

    private record TimedItem(String key, String label, String venue, long startsAt, long endsAt,
                             String origin, String actionTarget, String evidenceRef, boolean workflowItem) {}

    private record TodoItem(String taskId, String title, long dueAt) {}

    private record RiskEntry(String id, String severity, String category, String title, String reason,
                             String evidenceRef, String actionType, String actionTarget) {
        Map<String, Object> asMap() {
            var map = new LinkedHashMap<String, Object>();
            map.put("id", id);
            map.put("severity", severity);
            map.put("category", category);
            map.put("title", title);
            map.put("reason", reason);
            map.put("evidenceRef", evidenceRef);
            map.put("actionType", actionType);
            map.put("actionTarget", actionTarget);
            return map;
        }
    }

    private final Jdbc jdbc;

    public AgentProactiveRiskRadar(Jdbc jdbc) {
        this.jdbc = jdbc;
    }

    public Map<String, Object> inspect(Identity.User user) throws Exception {
        return inspect(user, System.currentTimeMillis() / 1000L);
    }

    public Map<String, Object> inspect(Identity.User user, long at) throws Exception {
        requirePersonalStudent(user);
        long until = at + WINDOW_SECONDS;
        List<Map<String, Object>> ticketRows;
        List<Map<String, Object>> workflowRows;
        List<Map<String, Object>> todoRows;
        try (Connection c = jdbc.open("primary")) {
            ticketRows = rows(c, UPCOMING_TICKETS, user.uid(), at, until, at);
            workflowRows = rows(c, RELEVANT_WORKFLOWS, user.uid(), at, until, until, at);
            todoRows = rows(c, OPEN_TODOS, user.uid(), at, until);
        }
        return evaluate(ticketRows, workflowRows, todoRows, at, until);
    }

    private static Map<String, Object> evaluate(List<Map<String, Object>> ticketRows,
                                                List<Map<String, Object>> workflowRows,
                                                List<Map<String, Object>> todoRows,
                                                long at, long until) {
        var timed = new ArrayList<TimedItem>();
        var linkedTasks = new HashSet<String>();
        var risks = new ArrayList<RiskEntry>();

        for (var row : ticketRows) {
            String eventId = text(row.get("event_id"));
            String title = clip(text(row.get("title")), 40);
            String venue = text(row.get("place"));
            long starts = number(row.get("starts"));
            long ends = number(row.get("ends"));
            if (ends <= starts) continue;
            timed.add(new TimedItem(
                "event:" + eventId, title, venue, starts, ends, "",
                "prefill:" + prefillText("帮我协调时间冲突的请假或改约：" + title),
                "event:" + eventId + " · 已报名日程", false
            ));
        }

        for (var row : workflowRows) {
            String id = text(row.get("id"));
            String batchId = nullableText(row.get("batch_id"));
            String state = text(row.get("state"));
            String kind = text(row.get("kind"));
            String title = clip(text(row.get("title")), 40);
            String venue = text(row.get("venue"));
            String taskId = nullableText(row.get("task_id"));
            long starts = number(row.get("starts_at"));
            long ends = number(row.get("ends_at"));
            long expires = number(row.get("expires"));
            String target = workflowTarget(id, batchId);
            if ("submitted".equals(state) && taskId != null) linkedTasks.add(taskId);

            JsonNode result = parseResult(row.get("payload"));
            String origin = routeOrigin(result, venue);
            String evidence = firstPolicyRef(result);
            String fallbackRef = "workflow:" + id.substring(0, Math.min(8, id.length()));

            if ("draft".equals(state)) {
                addDraftPolicyRisks(risks, id, kind, title, expires, at, target, result, evidence, fallbackRef);
            } else if ("submitted".equals(state)) {
                JsonNode guard = result.path("policyGuard");
                if ("matched".equals(guard.path("status").asText()) && guard.path("needsProof").asBoolean()
                        && ("leave".equals(kind) || "repair".equals(kind))) {
                    String proofNote = nonBlank(guard.path("proofReason").asText(""), "请核对并提交所需证明材料。");
                    risks.add(new RiskEntry(
                        "proof-followup:" + id, "medium", "policy_redline",
                        "证明材料前置提醒：" + title, proofNote,
                        evidence != null ? evidence : fallbackRef,
                        "open_workflow", target
                    ));
                }
                if (ends > starts) {
                    timed.add(new TimedItem(
                        "workflow:" + id, title, venue, starts, ends, origin,
                        target, evidence != null ? evidence : fallbackRef, true
                    ));
                }
            }
        }

        timed.sort(Comparator.comparingLong(TimedItem::startsAt)
            .thenComparingLong(TimedItem::endsAt)
            .thenComparing(TimedItem::key));

        var transitCoveredKeys = new HashSet<String>();
        detectTimedRisks(risks, timed, transitCoveredKeys);

        var todos = new ArrayList<TodoItem>();
        for (var row : todoRows) {
            String taskId = text(row.get("task_id"));
            if (linkedTasks.contains(taskId)) continue;
            todos.add(new TodoItem(taskId, clip(text(row.get("title")), 40), number(row.get("due_at"))));
        }
        detectTodoCollisions(risks, timed, todos);
        addAccessibleHandoffs(risks, timed, transitCoveredKeys, at);

        var ordered = deduplicateAndLimit(risks);
        var out = new LinkedHashMap<String, Object>();
        out.put("risks", ordered.stream().map(RiskEntry::asMap).toList());
        out.put("riskWindow", Map.of("from", at, "to", until));
        return out;
    }

    private static void addDraftPolicyRisks(List<RiskEntry> risks, String id, String kind, String title,
                                            long expires, long at, String target, JsonNode result,
                                            String evidence, String fallbackRef) {
        boolean blocked = result.path("confirmationBlocked").asBoolean(false);
        JsonNode guard = result.path("policyGuard");
        boolean needsProof = "matched".equals(guard.path("status").asText()) && guard.path("needsProof").asBoolean();
        if (blocked) {
            risks.add(new RiskEntry(
                "blocked-draft:" + id, "high", "policy_redline",
                "高风险草稿存在冲突：" + title,
                "系统检测到该草稿与现有日程或规则冲突，确认前必须先调整时段或处理冲突项。",
                evidence != null ? evidence : fallbackRef, "open_workflow", target
            ));
            return;
        }
        if (needsProof) {
            String proofNote = nonBlank(guard.path("proofReason").asText(""), "该草稿命中校规前置材料要求，请先核验材料后再确认。");
            risks.add(new RiskEntry(
                "proof-draft:" + id, "high", "policy_redline",
                "规章红线与材料提醒：" + title, proofNote,
                evidence != null ? evidence : fallbackRef, "open_workflow", target
            ));
            return;
        }
        if (Set.of("leave", "space", "repair").contains(kind)) {
            long left = Math.max(0L, expires - at);
            String severity = left <= EXPIRY_URGENT_SECONDS ? "high" : "medium";
            long minutes = Math.max(1L, (left + 59L) / 60L);
            risks.add(new RiskEntry(
                "confirm-draft:" + id, severity, "policy_redline",
                "待二次确认草稿：" + title,
                "该事项仍处于零落库预览态，约 " + minutes + " 分钟后过期；请核对信息并手动确认。",
                evidence != null ? evidence : fallbackRef, "open_workflow", target
            ));
        }
    }

    private static void detectTimedRisks(List<RiskEntry> risks, List<TimedItem> timed, Set<String> transitCovered) {
        for (int i = 0; i < timed.size(); i++) {
            TimedItem a = timed.get(i);
            for (int j = i + 1; j < timed.size(); j++) {
                TimedItem b = timed.get(j);
                if (b.startsAt() >= a.endsAt() + TIGHT_TRANSIT_SECONDS + 1L) break;
                if (b.startsAt() < a.endsAt()) {
                    String actionTarget = a.workflowItem() ? a.actionTarget()
                        : b.workflowItem() ? b.actionTarget() : a.actionTarget();
                    risks.add(new RiskEntry(
                        "overlap:" + a.key() + ":" + b.key(), "high", "schedule_conflict",
                        "时间冲突：" + a.label() + " 与 " + b.label(),
                        "两项日程在未来 48 小时内存在时段重叠，请先核对请假或调整预约。",
                        a.evidenceRef() + " / " + b.evidenceRef(),
                        "open_workflow", actionTarget
                    ));
                    continue;
                }
                long gap = b.startsAt() - a.endsAt();
                if (gap <= TIGHT_TRANSIT_SECONDS && validRoutePair(a.venue(), b.venue())) {
                    long mins = Math.max(0L, (gap + 59L) / 60L);
                    String severity = gap <= CRITICAL_TRANSIT_SECONDS ? "high" : "medium";
                    risks.add(new RiskEntry(
                        "transit:" + a.key() + ":" + b.key(), severity, "schedule_conflict",
                        "跨楼栋紧邻切换：" + a.venue() + " → " + b.venue(),
                        "两项日程间隔仅约 " + mins + " 分钟且跨楼栋，建议提前打开 3D 无障碍步行路线核对耗时。",
                        a.evidenceRef() + " / " + b.evidenceRef(),
                        "open_3d_route", buildRoute(a.venue(), b.venue())
                    ));
                    transitCovered.add(b.key());
                }
            }
        }
    }

    private static void detectTodoCollisions(List<RiskEntry> risks, List<TimedItem> timed, List<TodoItem> todos) {
        for (TodoItem todo : todos) {
            for (TimedItem item : timed) {
                if (todo.dueAt() >= item.startsAt() && todo.dueAt() <= item.endsAt()) {
                    risks.add(new RiskEntry(
                        "todo-clash:" + todo.taskId() + ":" + item.key(), "medium", "schedule_conflict",
                        "待办截止撞车：" + todo.title(),
                        "提醒截止时间落在「" + item.label() + "」进行时段内，建议提前安排或改期。",
                        "todo:" + todo.taskId() + " / " + item.evidenceRef(),
                        "open_workflow", "prefill:" + prefillText("提醒我提前处理：" + todo.title())
                    ));
                    break;
                }
            }
        }
    }

    private static void addAccessibleHandoffs(List<RiskEntry> risks, List<TimedItem> timed,
                                              Set<String> transitCovered, long at) {
        for (TimedItem item : timed) {
            if (transitCovered.contains(item.key()) || !validVenue(item.venue())) continue;
            String origin = validRoutePair(item.origin(), item.venue()) ? item.origin()
                : (DEFAULT_ORIGIN.equals(item.venue()) ? ALT_ORIGIN : DEFAULT_ORIGIN);
            String severity = item.startsAt() - at <= HANDOFF_SOON_SECONDS ? "medium" : "info";
            risks.add(new RiskEntry(
                "handoff:" + item.key(), severity, "accessible_handoff",
                "无障碍步行交接：" + item.venue(),
                "即将前往「" + item.label() + "」，可一键在 3D 校园打开避阶步行参考路线。",
                item.evidenceRef(),
                "open_3d_route", buildRoute(origin, item.venue())
            ));
        }
    }

    private static List<RiskEntry> deduplicateAndLimit(List<RiskEntry> risks) {
        risks.sort(Comparator.comparingInt((RiskEntry r) -> severityRank(r.severity()))
            .thenComparing(RiskEntry::category)
            .thenComparing(RiskEntry::id));
        var seen = new HashSet<String>();
        var result = new ArrayList<RiskEntry>();
        for (RiskEntry entry : risks) {
            if (seen.add(entry.id())) result.add(entry);
            if (result.size() >= MAX_RISKS) break;
        }
        return result;
    }

    private static int severityRank(String severity) {
        return switch (severity) {
            case "high" -> 0;
            case "medium" -> 1;
            default -> 2;
        };
    }

    private static void requirePersonalStudent(Identity.User user) {
        if (user == null || !"student".equals(user.role()) || !"".equals(user.scope())
                || user.uid() == null || user.uid().isBlank() || !user.uid().equals(user.effective())) {
            throw new SecurityException();
        }
    }

    private static JsonNode parseResult(Object payload) {
        if (payload == null) return HttpSupport.json.createObjectNode();
        try {
            return HttpSupport.json.readTree(payload.toString()).path("result");
        } catch (Exception ignored) {
            return HttpSupport.json.createObjectNode();
        }
    }

    private static String firstPolicyRef(JsonNode result) {
        JsonNode guard = result.path("policyGuard");
        if (!"matched".equals(guard.path("status").asText()) || guard.path("clauses").isEmpty()) return null;
        JsonNode clause = guard.path("clauses").path(0);
        String ref = clause.path("clauseId").asText("") + " · "
            + clause.path("title").asText("") + " · " + clause.path("article").asText("");
        return ref.replace(" · ", "").isBlank() ? null : ref;
    }

    private static String routeOrigin(JsonNode result, String venue) {
        JsonNode selected = result.path("selected");
        String path = selected.path("mapPath").asText("");
        String from = selected.path("route").path("from").asText("");
        if (path.matches(ROUTE_PATTERN) && validRoutePair(from, venue)) return from;
        return "";
    }

    private static String workflowTarget(String id, String batchId) {
        return batchId != null ? "batch:" + batchId : "workflow:" + id;
    }

    private static boolean validVenue(String name) {
        return name != null && name.matches("[\\u3400-\\u9fff]{1,24}");
    }

    private static boolean validRoutePair(String from, String dest) {
        return validVenue(from) && validVenue(dest) && !from.equals(dest);
    }

    private static String buildRoute(String from, String dest) {
        return "/map?view=3d&avoid=1&from=" + encode(from) + "&dest=" + encode(dest);
    }

    private static String encode(String value) {
        return URLEncoder.encode(value, StandardCharsets.UTF_8).replace("+", "%20");
    }

    private static String prefillText(String raw) {
        return clip(raw.replaceAll("[\\r\\n]+", " ").strip(), 120);
    }

    private static String clip(String value, int max) {
        String s = value == null ? "" : value.strip();
        return s.length() <= max ? s : s.substring(0, max);
    }

    private static String nonBlank(String value, String fallback) {
        return value == null || value.isBlank() ? fallback : value.strip();
    }

    private static String text(Object value) {
        return Objects.toString(value, "");
    }

    private static String nullableText(Object value) {
        if (value == null) return null;
        String s = value.toString();
        return s.isBlank() ? null : s;
    }

    private static long number(Object value) {
        return value instanceof Number n ? n.longValue() : 0L;
    }
}
