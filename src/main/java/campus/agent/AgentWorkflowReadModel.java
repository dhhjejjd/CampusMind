package campus.agent;

import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.JsonNode;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.LinkedHashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import static campus.infra.Jdbc.rows;

/** Projects stored plans and batches without mutating database state or fetching remote data. */
final class AgentWorkflowReadModel {
    private AgentWorkflowReadModel() {}

    static Map<String,Object> batchView(String id, String state, int revision, List<Map<String,Object>> items) {
        var result = new LinkedHashMap<String,Object>();
        boolean pending = items.stream().anyMatch(item -> "draft".equals(item.get("state")));
        if (!pending && items.stream().anyMatch(item -> "expired".equals(item.get("state")))) state = "expired";
        result.put("batchId", id);
        result.put("state", state);
        result.put("status", state);
        result.put("revision", revision);
        result.put("actions", items);
        result.put("parseMode", items.get(0).get("parseMode"));
        result.put("confirmationRequired", pending);
        return result;
    }

    static AgentWorkflowPolicy.Validated readPlan(Map<String,Object> row) throws java.io.IOException {
        return HttpSupport.json.readValue(row.get("payload").toString(), AgentWorkflowPolicy.Validated.class);
    }

    static Map<String,Object> view(Map<String,Object> row, long now) throws java.io.IOException {
        var plan = readPlan(row);
        String mode = Objects.toString(plan.result().get("sourceMode"), AgentWorkflowAiClient.FALLBACK);
        plan.result().put("sourceMode", mode);
        var out = new LinkedHashMap<String,Object>();
        for (String key : List.of("id", "kind", "state", "revision", "title", "venue", "expires"))
            out.put(key, row.get(key));
        if ("draft".equals(row.get("state")) && now >= number(row.get("expires"))) out.put("state", "expired");
        out.put("input", plan.input());
        out.put("result", plan.result());
        out.put("citations", plan.citations());
        out.put("trace", plan.trace());
        out.put("sourceMode", mode);
        out.put("policyGuard", plan.result().getOrDefault("policyGuard", AgentWorkflowAiClient.PolicyGuard.unavailable().asMap()));
        out.put("resourceKey", row.get("resource_key"));
        out.put("startsAt", row.get("starts_at"));
        out.put("endsAt", row.get("ends_at"));
        out.put("taskId", row.get("task_id"));
        if (plan.result().containsKey("parseMode")) out.put("parseMode", plan.result().get("parseMode"));
        if (row.get("batch_id") != null) {
            out.put("batchId", row.get("batch_id"));
            out.put("batchIndex", row.get("batch_index"));
        }
        out.put("createdAt", row.get("created_at"));
        out.put("updatedAt", row.get("updated_at"));
        out.put("confirmationRequired", true);
        return out;
    }

    /** Reuse the same booked-ticket and unexpired-offer rule at preview and at confirmation. */
    static Map<String,Object> scheduleConflict(Connection c, String uid, long start, long end, long now)
            throws SQLException {
        var matches = rows(c,
            "SELECT t.event_id,e.title,e.place,e.starts,e.ends FROM tickets t JOIN events e ON e.id=t.event_id " +
            "WHERE t.student=? AND t.state IN ('booked','in','offered') AND e.starts<? AND e.ends>? " +
            "AND (t.state<>'offered' OR t.expires>?) ORDER BY e.starts LIMIT 1", uid, end, start, now);
        return matches.isEmpty() ? null : matches.get(0);
    }

    static boolean venueConflict(Connection c, String venue, long start, long end, String exclude)
            throws SQLException {
        if (!rows(c, "SELECT id FROM events WHERE place=? AND phase='live' AND starts<? AND ends>? LIMIT 1",
                venue, end, start).isEmpty()) return true;
        return !rows(c, "SELECT id FROM agent_workflow WHERE kind='space' AND state='submitted' " +
            "AND venue=? AND id<>? AND starts_at<? AND ends_at>? LIMIT 1", venue, exclude, end, start).isEmpty();
    }

    static Map<String,Object> context(Connection c, String uid, JsonNode body, long now) throws SQLException {
        var result = new LinkedHashMap<String,Object>();
        if (body == null || !body.isObject() || !body.path("startsAt").isIntegralNumber()
                || !body.path("endsAt").isIntegralNumber()) return result;
        String kind = body.path("kind").asText();
        long start = body.path("startsAt").asLong(), end = body.path("endsAt").asLong();
        if ("leave".equals(kind)) {
            var conflict = scheduleConflict(c, uid, start, end, now);
            result.put("scheduleConflict", conflict != null);
            if (conflict != null) result.put("scheduleConflictItem", conflict);
        } else if ("space".equals(kind)) {
            var blocked = new LinkedHashSet<String>();
            for (var row : rows(c, "SELECT DISTINCT place FROM events WHERE phase='live' AND starts<? AND ends>?",
                    end, start)) blocked.add(Objects.toString(row.get("place")));
            for (var row : rows(c, "SELECT DISTINCT venue FROM agent_workflow WHERE kind='space' " +
                    "AND state='submitted' AND starts_at<? AND ends_at>?", end, start))
                blocked.add(Objects.toString(row.get("venue")));
            result.put("blockedVenues", blocked);
        }
        return result;
    }

    static long number(Object value) {
        return value instanceof Number n ? n.longValue() : 0;
    }

    static int integer(Object value) {
        return value instanceof Number n ? n.intValue() : 0;
    }
}
