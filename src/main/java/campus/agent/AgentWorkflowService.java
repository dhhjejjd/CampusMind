package campus.agent;

import campus.access.Identity;
import campus.agent.AgentWorkflowPreparation.Prepared;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import campus.infra.RuntimeSettings;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.*;
import org.springframework.stereotype.Service;
import static campus.agent.AgentWorkflowReadModel.batchView;
import static campus.agent.AgentWorkflowReadModel.context;
import static campus.agent.AgentWorkflowReadModel.scheduleConflict;
import static campus.agent.AgentWorkflowReadModel.venueConflict;
import static campus.agent.AgentWorkflowReadModel.integer;
import static campus.agent.AgentWorkflowReadModel.number;
import static campus.agent.AgentWorkflowReadModel.readPlan;
import static campus.agent.AgentWorkflowReadModel.view;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;

@Service
public final class AgentWorkflowService {
    private final Jdbc jdbc;
    private final AgentWorkflowAiClient ai;
    private final AgentWorkflowPreparation preparation;

    public AgentWorkflowService(Jdbc jdbc, AgentWorkflowAiClient ai) {
        this.jdbc = jdbc;
        this.ai = ai;
        this.preparation = new AgentWorkflowPreparation(ai);
    }

    public static final class Conflict extends RuntimeException{
        public final int status;
        Conflict(int status,String message){super(message);this.status=status;}
    }
    public static final class Unavailable extends RuntimeException {
        public final int status=503;
        Unavailable(String message){super(message);}
    }

    /** Local schema is immutable after the first successful DDL pass. */
    private volatile boolean schemaReady;

    private void schema(Connection c) throws SQLException {
        if (!RuntimeSettings.LOCAL || schemaReady) return;
        synchronized (this) {
            if (!RuntimeSettings.LOCAL || schemaReady) return;
            ensureLocalSchema(c);
            schemaReady = true;
        }
    }

    static void ensureLocalSchema(Connection c) throws SQLException {
        change(c,"CREATE TABLE IF NOT EXISTS agent_workflow("+
            "id VARCHAR(36) PRIMARY KEY,owner_uid VARCHAR(64) NOT NULL,kind VARCHAR(16) NOT NULL,"+
            "state VARCHAR(16) NOT NULL,revision INT NOT NULL,title VARCHAR(160) NOT NULL,payload TEXT NOT NULL,"+
            "venue VARCHAR(120),resource_key VARCHAR(120),starts_at BIGINT NOT NULL DEFAULT 0,"+
            "ends_at BIGINT NOT NULL DEFAULT 0,expires BIGINT NOT NULL,task_id VARCHAR(36),"+
            "batch_id VARCHAR(36),batch_index INT NOT NULL DEFAULT 0,"+
            "created_at BIGINT NOT NULL,updated_at BIGINT NOT NULL)");
        change(c,"CREATE INDEX IF NOT EXISTS ix_agent_workflow_owner ON agent_workflow(owner_uid,state,updated_at)");
        change(c,"CREATE INDEX IF NOT EXISTS ix_agent_workflow_space ON agent_workflow(kind,state,venue,starts_at,ends_at)");
        change(c,"CREATE TABLE IF NOT EXISTS agent_workflow_batch("+
            "batch_id VARCHAR(36) PRIMARY KEY,owner_uid VARCHAR(64) NOT NULL,state VARCHAR(32) NOT NULL,"+
            "revision INT NOT NULL,expires BIGINT NOT NULL,created_at BIGINT NOT NULL,updated_at BIGINT NOT NULL)");
        change(c, "ALTER TABLE agent_workflow ADD COLUMN IF NOT EXISTS batch_id VARCHAR(36)");
        change(c, "ALTER TABLE agent_workflow ADD COLUMN IF NOT EXISTS batch_index INT NOT NULL DEFAULT 0");
        change(c, "CREATE INDEX IF NOT EXISTS ix_agent_workflow_batch ON agent_workflow(batch_id,batch_index)");
        if (!rows(c, "SELECT 1 FROM information_schema.columns WHERE lower(table_schema)='public' " +
                "AND lower(table_name)='agent_workflow_batch' AND lower(column_name)='state' " +
                "AND character_maximum_length < 32").isEmpty()) {
            change(c, "ALTER TABLE agent_workflow_batch ALTER COLUMN state VARCHAR(32) NOT NULL");
        }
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
        // Both model extraction and optional evidence retrieval finish before opening JDBC.
        return parsedPreview(user, ai.parseUtteranceBatch(user, utterance, now(), request), request, false);
    }

    /** Proof images are for visual verification only. Never parse, store or attach the transcript. */
    public Map<String,String> proofText(byte[] image, String mediaType) {
        return Map.of("recognizedText", ai.extractImageText(image, mediaType));
    }

    public Map<String,Object> parseImage(Identity.User user, byte[] image, String mediaType,
                                         HttpServletRequest request) throws Exception {
        String text = ai.extractImageText(image, mediaType);
        // Screenshots can contain private material. Neither LLM nor retrieval gets the transcript.
        var parsed = AgentWorkflowAiClient.parseLocal(text, now());
        var output = parsedPreview(user, parsed, request, true);
        output.put("recognizedText", text);
        output.put("recognizedBy", "ai-service-ocr");
        output.put("confirmationRequired", true);
        return output;
    }

    private static Map<String,Object> extraction(AgentWorkflowAiClient.ParsedUtterance parsed) {
        var output = new LinkedHashMap<String,Object>();
        output.put("parseMode", parsed.parseMode());
        output.put("status", parsed.status());
        output.put("extractedSlots", parsed.extractedSlots());
        output.put("missingFields", parsed.missingFields());
        output.put("confidence", parsed.confidence());
        if (parsed.kind() != null) output.put("kind", parsed.kind());
        if (!parsed.clarification().isBlank()) output.put("clarification", parsed.clarification());
        return output;
    }

    private Map<String,Object> parsedPreview(Identity.User user, AgentWorkflowAiClient.ParsedBatch batch,
                                             HttpServletRequest request, boolean localOnly) throws Exception {
        var actions = batch.actions();
        if (actions.isEmpty() || actions.size() > 3) throw new IllegalArgumentException("每次仅支持 1 至 3 个动作");
        if (actions.size() == 1) {
            var parsed = actions.get(0);
            var output = extraction(parsed);
            if (ready(parsed)) {
                var prepared = preparation.prepare(user, parsed.candidate(), request, localOnly);
                var workflow = transaction(c -> savePreview(c, user, prepared, request, now(), null, 0, batch.parseMode()));
                output.put("status", "draft");
                output.put("workflow", workflow);
                output.put("sourceMode", workflow.get("sourceMode"));
                output.put("policyGuard", workflow.get("policyGuard"));
            }
            return output;
        }
        if (!actions.stream().allMatch(AgentWorkflowService::ready)) {
            var output = new LinkedHashMap<String,Object>();
            output.put("parseMode", batch.parseMode());
            output.put("status", "needs_clarification");
            output.put("actions", actions.stream().map(AgentWorkflowService::extraction).toList());
            output.put("confirmationRequired", true);
            return output;
        }
        var prepared = preparation.prepareComposite(user, actions, request, localOnly);
        return transaction(c -> {
            long now = now();
            String batchId = UUID.randomUUID().toString();
            change(c, "INSERT INTO agent_workflow_batch(batch_id,owner_uid,state,revision,expires,created_at,updated_at) " +
                "VALUES(?,?,?,?,?,?,?)", batchId, user.uid(), "draft", 1, now + 1800, now, now);
            var items = new ArrayList<Map<String,Object>>();
            for (var action : prepared)
                items.add(savePreview(c, user, action, request, now, batchId, items.size(), batch.parseMode()));
            Identity.audit(c, request, user, "agent-workflow.batch-preview", batchId, "ok", items.size()+" 个复合动作草稿生成");
            return batchView(batchId, "draft", 1, items);
        });
    }

    private static boolean ready(AgentWorkflowAiClient.ParsedUtterance action) {
        return "ready".equals(action.status()) && action.candidate() != null && action.missingFields().isEmpty();
    }

    public Map<String,Object> preview(Identity.User user, JsonNode body, HttpServletRequest request) throws Exception {
        var prepared = preparation.prepare(user, body, request, false);
        return transaction(c -> savePreview(c, user, prepared, request, now(), null, 0, null));
    }

    private Map<String,Object> savePreview(Connection c, Identity.User user, Prepared prepared,
            HttpServletRequest request, long now, String batchId, int index, String parseMode) throws Exception {
        var body = prepared.body();
        var plan = AgentWorkflowPolicy.plan(body, now, context(c, user.uid(), body, now));
        var evidence = prepared.evidence();
        plan.result().put("sourceMode", evidence.sourceMode());
        plan.result().put("policyGuard", prepared.policyGuard().asMap());
        if (parseMode != null) plan.result().put("parseMode", parseMode);
        String id = insertDraft(c, user, plan, now, batchId, index);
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
    }

    public Map<String,Object> confirm(Identity.User user, String id, int expectedRevision,
                                      HttpServletRequest request) throws Exception {
        return transaction(c -> {
            scheduleLock(c);
            var row = owned(c, user.uid(), id);
            long now = now();
            if (!"draft".equals(row.get("state")) || integer(row.get("revision")) != expectedRevision)
                throw new Conflict(409, "草稿版本已变化或已经处理，请刷新后重试");
            if (row.get("batch_id") != null && !Objects.toString(row.get("batch_id"), "").isBlank())
                throw new Conflict(409, "复合工作流必须通过批量确认入口处理");
            confirmChild(c, user, row, now, request);
            return view(owned(c, user.uid(), id), now);
        });
    }

    /**
     * Confirm selected children under one database transaction. The batch row is locked before
     * checking its revision, so two concurrent clicks deterministically produce one success and
     * one 409. Any child conflict rolls back every child mutation and the batch state together.
     */
    public Map<String,Object> confirmBatch(Identity.User user, String batchId, int expectedRevision,
                                           Collection<String> selectedIds,
                                           HttpServletRequest request) throws Exception {
        Set<String> requested = selection(selectedIds);
        return transaction(c -> {
            scheduleLock(c);
            var batchRows = rows(c, "SELECT * FROM agent_workflow_batch WHERE batch_id=? AND owner_uid=? FOR UPDATE",
                batchId, user.uid());
            if (batchRows.isEmpty()) throw new Conflict(404, "复合工作流不存在");
            var batch = batchRows.get(0);
            long now = now();
            if (!Set.of("draft", "partially_submitted").contains(batch.get("state"))
                || integer(batch.get("revision")) != expectedRevision)
                throw new Conflict(409, "复合工作流版本已变化或已经处理，请刷新后重试");
            if (now >= number(batch.get("expires"))) throw new Conflict(409, "复合草稿已过期，请重新生成并核对");
            var children = rows(c, "SELECT * FROM agent_workflow WHERE owner_uid=? AND batch_id=? " +
                "ORDER BY batch_index,id FOR UPDATE", user.uid(), batchId);
            if (children.size() < 2 || children.size() > 3) throw new Conflict(409, "复合工作流子项不完整");
            var selected = children.stream()
                .filter(child -> requested == null ? "draft".equals(child.get("state")) : requested.contains(child.get("id")))
                .toList();
            if (selected.isEmpty() || (requested != null && selected.size() != requested.size()))
                throw new Conflict(409, "所选子动作不属于当前复合工作流");
            for (var child : selected) confirmChild(c, user, child, now, request);
            var result = updateBatch(c, user.uid(), batchId, expectedRevision, now);
            Identity.audit(c, request, user, "agent-workflow.batch-confirm", batchId, "ok",
                selected.size()+" 个子动作已原子确认");
            result.put("atomic", true);
            return result;
        });
    }

    private static Set<String> selection(Collection<String> ids) {
        if (ids == null) return null; // Omitted = confirm all remaining drafts at this revision.
        if (ids.isEmpty() || ids.size() > 3) throw new IllegalArgumentException("请勾选 1 至 3 个子动作");
        var requested = new HashSet<String>();
        for (String id : ids) {
            if (id == null || id.length() != 36 || !UUID.fromString(id).toString().equalsIgnoreCase(id)
                    || !requested.add(id.toLowerCase(Locale.ROOT)))
                throw new IllegalArgumentException("子动作标识无效或重复");
        }
        return requested;
    }

    public Map<String,Object> batch(Identity.User user, String batchId) throws Exception {
        try (var c = jdbc.open("primary")) {
            schema(c);
            // Read parent and children in one snapshot, even during concurrent confirmation.
            var items = rows(c, "SELECT w.*, b.state AS batch_state, b.revision AS batch_revision " +
                "FROM agent_workflow_batch b JOIN agent_workflow w ON w.batch_id=b.batch_id AND w.owner_uid=b.owner_uid " +
                "WHERE b.batch_id=? AND b.owner_uid=? ORDER BY w.batch_index,w.id", batchId, user.uid());
            if (items.isEmpty()) throw new Conflict(404, "复合工作流不存在");
            var parent = items.get(0);
            long now = now();
            var views = new ArrayList<Map<String,Object>>();
            for (var item : items) views.add(view(item, now));
            return batchView(batchId, parent.get("batch_state").toString(), integer(parent.get("batch_revision")), views);
        }
    }

    private static Map<String,Object> updateBatch(Connection c, String uid, String batchId, int expected, long now)
            throws Exception {
        var items = new ArrayList<Map<String,Object>>();
        for (var row : rows(c, "SELECT * FROM agent_workflow WHERE owner_uid=? AND batch_id=? ORDER BY batch_index,id",
                uid, batchId)) items.add(view(row, now));
        long withdrawn = items.stream().filter(item -> "withdrawn".equals(item.get("state"))).count();
        boolean pending = items.stream().anyMatch(item -> "draft".equals(item.get("state")));
        String state = pending ? "partially_submitted" : withdrawn == 0 ? "submitted" :
            withdrawn == items.size() ? "withdrawn" : "partially_withdrawn";
        updateExactlyOne(c, "UPDATE agent_workflow_batch SET state=?,revision=revision+1,updated_at=? " +
            "WHERE batch_id=? AND owner_uid=? AND revision=?", state, now, batchId, uid, expected);
        return batchView(batchId, state, expected + 1, items);
    }

    private void confirmChild(Connection c, Identity.User user, Map<String,Object> row, long now,
                              HttpServletRequest request) throws Exception {
        if (!"draft".equals(row.get("state"))) throw new Conflict(409, "所选动作已经处理，请刷新后重试");
        if (now >= number(row.get("expires"))) throw new Conflict(409, "草稿已过期，请重新生成并核对");
        var plan = readPlan(row);
        if (Boolean.TRUE.equals(plan.result().get("confirmationBlocked")))
            throw new Conflict(409, "预览发现未解决的冲突，不能确认");
        String kind = plan.kind();
        String venue = Objects.toString(row.get("venue"), "");
        // Use the saved input even for legacy drafts with zeroed SQL timestamps.
        long starts = plan.input().path("startsAt").asLong();
        long ends = plan.input().path("endsAt").asLong();
        if (("leave".equals(kind) || "space".equals(kind) || plan.input().has("startsAt") || plan.input().has("endsAt"))
                && (starts <= now || ends <= starts))
            throw new Conflict(409, "原定时段已失效，请重新选择");
        if ("space".equals(kind) && venueConflict(c, venue, starts, ends, row.get("id").toString()))
            throw new Conflict(409, "该地点时段已被占用，请重新生成候选");
        if ("leave".equals(kind) && scheduleConflict(c, user.uid(), starts, ends, now()) != null)
            throw new Conflict(409, "确认前出现新的票务行程冲突，请重新核对");
        String title = AgentWorkflowPolicy.reminderTitle(row.get("title").toString());
        change(c, "INSERT INTO assistant_todo(owner_uid,task_id,title,due_at,stage,revision) VALUES(?,?,?,?,?,1)",
            user.uid(), row.get("task_id"), title, starts > 0 ? starts : now + 3 * 86400L, "open");
        updateExactlyOne(c, "UPDATE agent_workflow SET state='submitted',revision=revision+1,updated_at=?," +
            "starts_at=?,ends_at=? WHERE id=? AND owner_uid=? AND revision=? AND state='draft'",
            now, starts, ends, row.get("id"), user.uid(), integer(row.get("revision")));
        Identity.audit(c, request, user, "agent-workflow.confirm", row.get("id").toString(), "ok",
            kind+" 已确认并创建个人提醒");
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
            if (row.get("batch_id") instanceof String batchId) {
                var batch = rows(c, "SELECT revision FROM agent_workflow_batch WHERE owner_uid=? AND batch_id=? FOR UPDATE",
                    user.uid(), batchId);
                if (batch.isEmpty()) throw new Conflict(409, "所属复合工作流不存在");
                updateBatch(c, user.uid(), batchId, integer(batch.get(0).get("revision")), now);
            }
            Identity.audit(c, request, user, "agent-workflow.undo", id, "ok", "撤回工作流并释放其个人提醒或本地预约");
            var result = view(owned(c, user.uid(), id), now);
            result.put("reminderReverted", reverted);
            return result;
        });
    }

    /** No schema initialization, writes, locks or remote lookups on the briefing path. */
    public Map<String,Object> dailyBriefing(Identity.User user) throws Exception {
        return dailyBriefing(user, now());
    }

    Map<String,Object> dailyBriefing(Identity.User user, long at) throws Exception {
        return AgentWorkflowDailyBriefing.read(jdbc, user, at);
    }

    /** An active workflow can be older than the history page. Batch children use the batch endpoint. */
    public Map<String,Object> item(Identity.User user, String id) throws Exception {
        try (var c = jdbc.open("primary")) {
            var found = rows(c, "SELECT * FROM agent_workflow WHERE owner_uid=? AND id=? AND batch_id IS NULL",
                user.uid(), id);
            if (found.isEmpty()) throw new Conflict(404, "工作流不存在");
            return view(found.get(0), now());
        }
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
    private static void updateExactlyOne(Connection c, String sql, Object... args) throws SQLException {
        try (var q = Jdbc.query(c, sql, args)) {
            if (q.executeUpdate() != 1) throw new Conflict(409, "工作流版本已变化，请刷新后重试");
        }
    }

    private static String insertDraft(Connection c, Identity.User user, AgentWorkflowPolicy.Validated plan,
                                      long now, String batchId, int batchIndex) throws Exception {
        String id = UUID.randomUUID().toString();
        String task = UUID.randomUUID().toString();
        long starts = plan.input().path("startsAt").asLong();
        long ends = plan.input().path("endsAt").asLong();
        String venue = "", resource = "";
        if (plan.result().get("selected") instanceof Map<?,?> selected) {
            venue = Objects.toString(selected.get("venue"), "");
            resource = Objects.toString(selected.get("resourceKey"), "");
        }
        change(c, "INSERT INTO agent_workflow(id,owner_uid,kind,state,revision,title,payload,venue,resource_key," +
            "starts_at,ends_at,expires,task_id,batch_id,batch_index,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            id, user.uid(), plan.kind(), "draft", 1, plan.title(), HttpSupport.json.writeValueAsString(plan),
            venue, resource, starts, ends, now + 1800, task, batchId, batchIndex, now, now);
        return id;
    }

    private static long now(){return System.currentTimeMillis()/1000;}
}
