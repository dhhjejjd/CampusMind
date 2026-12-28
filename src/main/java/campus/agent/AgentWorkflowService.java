package campus.agent;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import campus.infra.RuntimeSettings;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.*;
import org.springframework.stereotype.Service;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;

@Service
public final class AgentWorkflowService {
    private final Jdbc jdbc;
    private final AgentWorkflowAiClient ai;
    public AgentWorkflowService(Jdbc jdbc,AgentWorkflowAiClient ai){this.jdbc=jdbc;this.ai=ai;}

    public static final class Conflict extends RuntimeException{
        public final int status;
        Conflict(int status,String message){super(message);this.status=status;}
    }

    private void schema(Connection c)throws SQLException{
        if(!RuntimeSettings.LOCAL)return;
        change(c,"CREATE TABLE IF NOT EXISTS agent_workflow("+
            "id VARCHAR(36) PRIMARY KEY,owner_uid VARCHAR(64) NOT NULL,kind VARCHAR(16) NOT NULL,"+
            "state VARCHAR(16) NOT NULL,revision INT NOT NULL,title VARCHAR(160) NOT NULL,payload TEXT NOT NULL,"+
            "venue VARCHAR(120),resource_key VARCHAR(120),starts_at BIGINT NOT NULL DEFAULT 0,"+
            "ends_at BIGINT NOT NULL DEFAULT 0,expires BIGINT NOT NULL,task_id VARCHAR(36),"+
            "created_at BIGINT NOT NULL,updated_at BIGINT NOT NULL)");
        change(c,"CREATE INDEX IF NOT EXISTS ix_agent_workflow_owner ON agent_workflow(owner_uid,state,updated_at)");
        change(c,"CREATE INDEX IF NOT EXISTS ix_agent_workflow_space ON agent_workflow(kind,state,venue,starts_at,ends_at)");
    }

    @FunctionalInterface
    private interface Write {
        Map<String,Object> run(Connection c) throws Exception;
    }

    private Map<String,Object> transaction(Write work) throws Exception {
        try (var c = jdbc.open("primary")) {
            schema(c); // Local DDL may implicitly commit. Keep it outside the transaction.
            try {
                c.setAutoCommit(false);
                var result = work.run(c);
                c.commit();
                return result;
            } catch (Throwable failure) {
                try { c.rollback(); }
                catch (Throwable suppressed) { failure.addSuppressed(suppressed); }
                throw failure;
            } finally {
                try { c.setAutoCommit(true); }
                catch (Throwable ignored) { /* try-with-resources still returns the connection */ }
            }
        }
    }

    public Map<String,Object> parse(Identity.User user, String utterance, HttpServletRequest request) throws Exception {
        // The model call deliberately happens before preview so no JDBC connection is held.
        var parsed = ai.parseUtterance(user, utterance, now(), request);
        var output = new LinkedHashMap<String,Object>();
        output.put("parseMode", parsed.parseMode());
        output.put("status", parsed.status());
        output.put("extractedSlots", parsed.extractedSlots());
        output.put("missingFields", parsed.missingFields());
        output.put("confidence", parsed.confidence());
        if (parsed.kind() != null) output.put("kind", parsed.kind());
        if (!parsed.clarification().isBlank()) output.put("clarification", parsed.clarification());
        if ("ready".equals(parsed.status()) && parsed.candidate() != null) {
            var workflow = preview(user, parsed.candidate(), request);
            output.put("status", "draft");
            output.put("workflow", workflow);
            output.put("sourceMode", workflow.get("sourceMode"));
        }
        return output;
    }

    public Map<String,Object> preview(Identity.User user, JsonNode body, HttpServletRequest request) throws Exception {
        // Reject malformed requests before retrieval. No connection is borrowed while the network is in use.
        var validated = AgentWorkflowPolicy.plan(body, now(), Map.of());
        var evidence = ai.enrich(user, body, validated, request);
        return transaction(c -> {
            long now = now();
            var plan = "eligibility".equals(validated.kind()) ? validated :
                AgentWorkflowPolicy.plan(body, now, context(c, user.uid(), body, now));
            plan.result().put("sourceMode", evidence.sourceMode());
            String id = UUID.randomUUID().toString();
            String task = UUID.randomUUID().toString();
            long starts = plan.input().path("startsAt").asLong();
            long ends = plan.input().path("endsAt").asLong();
            String venue = "", resource = "";
            if (plan.result().get("selected") instanceof Map<?,?> selected) {
                venue = Objects.toString(selected.get("venue"), "");
                resource = Objects.toString(selected.get("resourceKey"), "");
            }
            // Only the mode and fixed decision inputs belong in the persisted workflow.
            change(c, "INSERT INTO agent_workflow(id,owner_uid,kind,state,revision,title,payload,venue,resource_key,"+
                    "starts_at,ends_at,expires,task_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                id, user.uid(), plan.kind(), "draft", 1, plan.title(), HttpSupport.json.writeValueAsString(plan),
                venue, resource, starts, ends, now+1800, task, now, now);
            Identity.audit(c, request, user, "agent-workflow.preview", id, "ok", plan.kind()+" 草稿生成");
            var result = view(owned(c, user.uid(), id), now);
            if (!evidence.citations().isEmpty()) {
                // Private excerpts are ephemeral. Deleting the source must not leave a copy in history.
                var citations = new ArrayList<>(plan.citations());
                citations.addAll(evidence.citations());
                result.put("citations", citations);
                plan.result().put("liveAiCitations", evidence.citations());
                result.put("result", plan.result());
            }
            return result;
        });
    }

    public Map<String,Object> confirm(Identity.User user, String id, int expectedRevision,
                                      HttpServletRequest request) throws Exception {
        return transaction(c -> {
            scheduleLock(c);
            var row = owned(c, user.uid(), id);
            long now = now();
            if (!"draft".equals(row.get("state")) || integer(row.get("revision")) != expectedRevision)
                throw new Conflict(409, "草稿版本已变化或已经处理，请刷新后重试");
            if (now >= number(row.get("expires"))) throw new Conflict(409, "草稿已过期，请重新生成并核对");
            var plan = readPlan(row);
            if (Boolean.TRUE.equals(plan.result().get("confirmationBlocked")))
                throw new Conflict(409, "预览发现未解决的冲突，不能确认");
            String kind = plan.kind();
            String venue = Objects.toString(row.get("venue"), "");
            // Rehydrate pre-fix drafts whose SQL timestamps were zero despite a valid JSON window.
            long starts = plan.input().path("startsAt").asLong();
            long ends = plan.input().path("endsAt").asLong();
            if (!"eligibility".equals(kind) && (starts <= now || ends <= starts))
                throw new Conflict(409, "原定时段已失效，请重新选择");
            if ("space".equals(kind) && venueConflict(c, venue, starts, ends, id))
                throw new Conflict(409, "该地点时段已被占用，请重新生成候选");
            if ("leave".equals(kind) && scheduleConflict(c, user.uid(), starts, ends))
                throw new Conflict(409, "确认前出现新的票务行程冲突，请重新核对");
            String title = AgentWorkflowPolicy.reminderTitle(row.get("title").toString());
            change(c, "INSERT INTO assistant_todo(owner_uid,task_id,title,due_at,stage,revision) VALUES(?,?,?,?,?,1)",
                user.uid(), row.get("task_id"), title, starts > 0 ? starts : now+3*86400L, "open");
            updateExactlyOne(c, "UPDATE agent_workflow SET state='submitted',revision=revision+1,updated_at=?,"+
                "starts_at=?,ends_at=? WHERE id=? AND owner_uid=? AND revision=? AND state='draft'",
                now, starts, ends, id, user.uid(), expectedRevision);
            Identity.audit(c, request, user, "agent-workflow.confirm", id, "ok", kind+" 已确认并创建个人提醒");
            return view(owned(c, user.uid(), id), now);
        });
    }

    public Map<String,Object> undo(Identity.User user, String id, int expectedRevision,
                                   HttpServletRequest request) throws Exception {
        return transaction(c -> {
            scheduleLock(c);
            var row = owned(c, user.uid(), id);
            long now = now();
            if (!"submitted".equals(row.get("state")) || integer(row.get("revision")) != expectedRevision)
                throw new Conflict(409, "只有当前版本已确认的工作流可以撤回");
            boolean reverted;
            try (var q = Jdbc.query(c, "UPDATE assistant_todo SET stage='cancel',revision=revision+1 "+
                    "WHERE owner_uid=? AND task_id=? AND stage='open'", user.uid(), row.get("task_id"))) {
                reverted = q.executeUpdate() == 1;
            }
            updateExactlyOne(c, "UPDATE agent_workflow SET state='withdrawn',revision=revision+1,updated_at=? "+
                "WHERE id=? AND owner_uid=? AND revision=? AND state='submitted'", now, id, user.uid(), expectedRevision);
            Identity.audit(c, request, user, "agent-workflow.undo", id, "ok", "撤回工作流并释放其个人提醒或本地预约");
            var result = view(owned(c, user.uid(), id), now);
            result.put("reminderReverted", reverted);
            return result;
        });
    }

    public List<Map<String,Object>> list(Identity.User user) throws Exception {
        long now = now();
        try (var c = jdbc.open("primary")) {
            schema(c);
            var result = new ArrayList<Map<String,Object>>();
            for (var row : rows(c, "SELECT * FROM agent_workflow WHERE owner_uid=? ORDER BY updated_at DESC,id LIMIT 30",
                                 user.uid())) {
                result.add(view(row, now));
            }
            return result;
        }
    }

    private Map<String,Object> owned(Connection c,String uid,String id)throws SQLException{
        var found=rows(c,"SELECT * FROM agent_workflow WHERE id=? AND owner_uid=? FOR UPDATE",id,uid);
        if(found.isEmpty())throw new Conflict(404,"工作流不存在");
        return found.get(0);
    }
    private boolean scheduleConflict(Connection c,String uid,long start,long end)throws SQLException{
        return !rows(c,"SELECT t.event_id,e.title,e.place,e.starts,e.ends FROM tickets t JOIN events e ON e.id=t.event_id "+
            "WHERE t.student=? AND t.state IN ('booked','in','offered') AND e.starts<? AND e.ends>? "+
            "AND (t.state<>'offered' OR t.expires>?) ORDER BY e.starts LIMIT 1",uid,end,start,now()).isEmpty();
    }
    private boolean venueConflict(Connection c,String venue,long start,long end,String exclude)throws SQLException{
        if(rows(c,"SELECT id FROM events WHERE place=? AND phase='live' AND starts<? AND ends>? LIMIT 1",venue,end,start).size()>0)return true;
        return !rows(c,"SELECT id FROM agent_workflow WHERE kind='space' AND state='submitted' AND venue=? AND id<>? AND starts_at<? AND ends_at>? LIMIT 1",
            venue,exclude,end,start).isEmpty();
    }
    private Map<String,Object> context(Connection c,String uid,JsonNode body,long now)throws SQLException{
        var result=new LinkedHashMap<String,Object>();
        if(body==null||!body.isObject())return result;
        String kind=body.path("kind").asText();
        if("leave".equals(kind)&&body.path("startsAt").isIntegralNumber()&&body.path("endsAt").isIntegralNumber()){
            long start=body.path("startsAt").asLong(),end=body.path("endsAt").asLong();
            var conflicts=rows(c,"SELECT t.event_id,e.title,e.place,e.starts,e.ends FROM tickets t JOIN events e ON e.id=t.event_id "+
                "WHERE t.student=? AND t.state IN ('booked','in','offered') AND e.starts<? AND e.ends>? "+
                "AND (t.state<>'offered' OR t.expires>?) ORDER BY e.starts LIMIT 1",uid,end,start,now);
            result.put("scheduleConflict",!conflicts.isEmpty());
            if(!conflicts.isEmpty())result.put("scheduleConflictItem",conflicts.get(0));
        }
        if("space".equals(kind)&&body.path("startsAt").isIntegralNumber()&&body.path("endsAt").isIntegralNumber()){
            long start=body.path("startsAt").asLong(),end=body.path("endsAt").asLong();
            var blocked=new LinkedHashSet<String>();
            for(var row:rows(c,"SELECT DISTINCT place FROM events WHERE phase='live' AND starts<? AND ends>?",end,start))blocked.add(Objects.toString(row.get("place")));
            for(var row:rows(c,"SELECT DISTINCT venue FROM agent_workflow WHERE kind='space' AND state='submitted' AND starts_at<? AND ends_at>?",end,start))blocked.add(Objects.toString(row.get("venue")));
            result.put("blockedVenues",blocked);
        }
        return result;
    }
    private static void updateExactlyOne(Connection c, String sql, Object... args) throws SQLException {
        try (var q = Jdbc.query(c, sql, args)) {
            if (q.executeUpdate() != 1) throw new Conflict(409, "工作流版本已变化，请刷新后重试");
        }
    }

    private static AgentWorkflowPolicy.Validated readPlan(Map<String,Object> row) throws java.io.IOException {
        return HttpSupport.json.readValue(row.get("payload").toString(), AgentWorkflowPolicy.Validated.class);
    }

    private static Map<String,Object> view(Map<String,Object> row, long now) throws java.io.IOException {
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
        out.put("resourceKey", row.get("resource_key"));
        out.put("startsAt", row.get("starts_at"));
        out.put("endsAt", row.get("ends_at"));
        out.put("taskId", row.get("task_id"));
        out.put("createdAt", row.get("created_at"));
        out.put("updatedAt", row.get("updated_at"));
        out.put("confirmationRequired", true);
        return out;
    }

    private static long now(){return System.currentTimeMillis()/1000;}
    private static long number(Object value){return value instanceof Number n?n.longValue():0;}
    private static int integer(Object value){return value instanceof Number n?n.intValue():0;}
}
