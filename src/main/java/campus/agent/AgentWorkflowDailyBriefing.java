package campus.agent;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import com.fasterxml.jackson.databind.JsonNode;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import static campus.agent.AgentWorkflowReadModel.integer;
import static campus.agent.AgentWorkflowReadModel.number;
import static campus.infra.Jdbc.rows;

/** The daily briefing is a read-only snapshot, with no schema changes or external requests. */
final class AgentWorkflowDailyBriefing {
    private AgentWorkflowDailyBriefing() {}

    /**
     * One SELECT keeps a confirming batch and its reminders in the same snapshot.
     * 10 = expiring group, 20 = leave, 30 = repair, 40 = other reminders.
     * Rank before LIMIT so a group can never crowd out the next distinct card.
     */
    private static final String DAILY_CARDS = """
        SELECT * FROM (
            SELECT items.*, ROW_NUMBER() OVER (
                PARTITION BY card_key ORDER BY priority, due_at,
                    CASE kind WHEN 'leave' THEN 1 WHEN 'eligibility' THEN 2 ELSE 3 END, workflow_id
            ) AS card_rank
            FROM (
                SELECT CONCAT('batch:',b.batch_id) AS card_key, b.batch_id AS item_id, 10 AS priority,
                       b.expires AS due_at, b.state AS stage, w.kind, w.title, w.payload, w.venue,
                       w.id AS workflow_id, w.batch_id
                FROM agent_workflow_batch b
                JOIN agent_workflow w ON w.owner_uid=b.owner_uid AND w.batch_id=b.batch_id
                WHERE b.owner_uid=? AND b.state IN ('draft','partially_submitted')
                  AND b.expires>? AND b.expires<=? AND w.state='draft' AND w.expires>?
                  AND (w.starts_at=0 OR w.starts_at>?)
                UNION ALL
                SELECT CASE WHEN w.batch_id IS NULL THEN CONCAT('todo:',t.task_id)
                            ELSE CONCAT('batch:',w.batch_id) END, t.task_id,
                       CASE w.kind WHEN 'leave' THEN 20 WHEN 'repair' THEN 30 ELSE 40 END,
                       t.due_at, t.stage, w.kind, t.title, w.payload, w.venue, w.id, w.batch_id
                FROM assistant_todo t
                LEFT JOIN agent_workflow w ON w.owner_uid=t.owner_uid AND w.task_id=t.task_id
                                          AND w.state='submitted'
                WHERE t.owner_uid=? AND t.stage='open' AND (
                    (t.due_at>=? AND t.due_at<?)
                    OR (w.kind IN ('leave','repair') AND w.starts_at<? AND w.ends_at>?)
                    OR (w.kind='repair' AND w.starts_at=0 AND w.ends_at=0)
                )
            ) items
        ) ranked WHERE card_rank=1
        ORDER BY priority, due_at, card_key LIMIT 3
        """;

    static Map<String,Object> read(Jdbc jdbc, Identity.User user, long at) throws Exception {
        if (user == null || !"student".equals(user.role()) || !"".equals(user.scope())
                || user.uid() == null || user.uid().isBlank() || !user.uid().equals(user.effective()))
            throw new SecurityException();
        long until = at + 86400L;
        var cards = new ArrayList<Map<String,Object>>();
        try (var c = jdbc.open("primary")) {
            for (var row : rows(c, DAILY_CARDS, user.uid(), at, until, at, at,
                    user.uid(), at, until, until, at)) {
                cards.add(briefingCard(row));
            }
        }
        return Map.of("status", cards.isEmpty() ? "empty" : "ready", "empty", cards.isEmpty(),
            "cards", cards, "window", Map.of("from", at, "to", until));
    }

    private static Map<String,Object> briefingCard(Map<String,Object> row) throws java.io.IOException {
        String kind = Objects.toString(row.get("kind"), "");
        boolean pending = !"open".equals(row.get("stage"));
        String reason;
        if (pending) {
            reason = "partially_submitted".equals(row.get("stage"))
                ? "这组事项已部分确认，请在草稿过期前核对剩余动作。"
                : "这组事项尚未确认，请在草稿过期前核对各项。";
        } else {
            reason = switch (kind) {
                case "leave" -> "请假或缓考仍有个人跟进提醒，请核对申请材料和审批进度。";
                case "repair" -> "报修跟进尚未完成，请核对现场情况和处理进度。";
                default -> "这项个人提醒将在未来 24 小时内到期。";
            };
        }
        JsonNode result = row.get("payload") == null ? HttpSupport.json.createObjectNode()
            : HttpSupport.json.readTree(row.get("payload").toString()).path("result");
        JsonNode guard = result.path("policyGuard");
        String policyRef = null;
        if ("matched".equals(guard.path("status").asText()) && !guard.path("clauses").isEmpty()) {
            var clause = guard.path("clauses").path(0);
            policyRef = clause.path("clauseId").asText() + " · " + clause.path("title").asText()
                + " · " + clause.path("article").asText();
            if (guard.path("needsProof").asBoolean()) reason += " 请核对所需证明材料。";
        }
        // Targets are read-only. Never feed a reminder title or OCR transcript to the parser.
        String action = "todo", target = row.get("item_id").toString(), label = "查看待办";
        if (row.get("batch_id") != null) {
            action = "batch";
            target = row.get("batch_id").toString();
            label = pending ? "核对这组事项" : "查看这组事项";
        } else if (row.get("workflow_id") != null) {
            action = "workflow";
            target = row.get("workflow_id").toString();
            label = "查看工作流";
        }
        if (!pending && "space".equals(kind)) {
            var selected = result.path("selected");
            String path = selected.path("mapPath").asText("");
            if (path.matches("/map[?]view=3d&from=(?:%[A-F0-9]{2})+&dest=(?:%[A-F0-9]{2})+")
                    && Objects.equals(row.get("venue"), selected.path("venue").asText())) {
                action = "map";
                target = path;
                label = "查看 3D 路线";
            }
        }
        var card = new LinkedHashMap<String,Object>();
        card.put("id", row.get("item_id"));
        card.put("priority", integer(row.get("priority")));
        card.put("dueAt", number(row.get("due_at")));
        card.put("title", row.get("title"));
        card.put("reason", reason);
        card.put("suggestedAction", label);
        card.put("action", Map.of("type", action, "target", target));
        card.put("policyRef", policyRef);
        return card;
    }
}
