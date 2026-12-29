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
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Future;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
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

    private static final long PREPARE_TIMEOUT_MS = 5_000L;
    private static final ThreadFactory AGENT_THREAD_FACTORY = runnable -> {
        var thread = new Thread(runnable, "campus-agent-prepare");
        thread.setDaemon(true);
        return thread;
    };
    /** Separate bounded pools avoid nested composite tasks waiting on their own I/O queue. */
    private static final ThreadPoolExecutor PREPARE_IO = new ThreadPoolExecutor(
        6, 6, 30, TimeUnit.SECONDS, new ArrayBlockingQueue<>(12), AGENT_THREAD_FACTORY,
        new ThreadPoolExecutor.CallerRunsPolicy());
    private static final ThreadPoolExecutor COMPOSITE_PREPARE = new ThreadPoolExecutor(
        3, 3, 30, TimeUnit.SECONDS, new ArrayBlockingQueue<>(6), AGENT_THREAD_FACTORY,
        new ThreadPoolExecutor.CallerRunsPolicy());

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
                var prepared = prepare(user, parsed.candidate(), request, localOnly);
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
        var prepared = prepareComposite(user, actions, request, localOnly);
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

    private record Prepared(JsonNode body, AgentWorkflowAiClient.Enrichment evidence,
                            AgentWorkflowAiClient.PolicyGuard policyGuard) {}

    private Prepared prepare(Identity.User user, JsonNode body, HttpServletRequest request, boolean localOnly) {
        var validated = AgentWorkflowPolicy.plan(body, now(), Map.of());
        Future<AgentWorkflowAiClient.Enrichment> evidenceTask = PREPARE_IO.submit(() ->
            localOnly || Set.of("todo", "repair").contains(validated.kind())
                ? new AgentWorkflowAiClient.Enrichment(AgentWorkflowAiClient.FALLBACK, List.of())
                : ai.enrich(user, body, validated, request));
        // Policy guard is independent of private-document enrichment and is always attached,
        // including OCR previews. The client returns an explicit unavailable/no_match status.
        Future<AgentWorkflowAiClient.PolicyGuard> guardTask = PREPARE_IO.submit(() -> ai.policyGuard(validated));
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(PREPARE_TIMEOUT_MS);
        var evidence = await(evidenceTask, new AgentWorkflowAiClient.Enrichment(
            AgentWorkflowAiClient.FALLBACK, List.of()), deadline);
        var guard = await(guardTask, AgentWorkflowAiClient.PolicyGuard.unavailable(), deadline);
        return new Prepared(body, evidence, guard);
    }

    private List<Prepared> prepareComposite(Identity.User user,
                                            List<AgentWorkflowAiClient.ParsedUtterance> actions,
                                            HttpServletRequest request, boolean localOnly) {
        var tasks = new ArrayList<Future<Prepared>>(actions.size());
        for (var action : actions) {
            tasks.add(COMPOSITE_PREPARE.submit(() -> prepare(user, action.candidate(), request, localOnly)));
        }
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(PREPARE_TIMEOUT_MS);
        var prepared = new ArrayList<Prepared>(actions.size());
        // Futures are collected in source order even though their network calls run concurrently.
        for (var task : tasks) {
            prepared.add(await(task, null, deadline));
        }
        return prepared;
    }

    private static <T> T await(Future<T> task, T fallback, long deadline) {
        long remaining = deadline - System.nanoTime();
        if (remaining <= 0) {
            task.cancel(true);
            if (fallback != null) return fallback;
            throw new Unavailable("工作流准备超时，请稍后重试");
        }
        try {
            return task.get(remaining, TimeUnit.NANOSECONDS);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            task.cancel(true);
            if (fallback != null) return fallback;
            throw new Unavailable("工作流准备被中断，请稍后重试");
        } catch (TimeoutException | ExecutionException failure) {
            task.cancel(true);
            if (fallback != null) return fallback;
            if (failure instanceof ExecutionException execution
                && execution.getCause() instanceof RuntimeException runtime) throw runtime;
            throw new Unavailable("工作流准备暂不可用，请稍后重试");
        }
    }

    public Map<String,Object> preview(Identity.User user, JsonNode body, HttpServletRequest request) throws Exception {
        var prepared = prepare(user, body, request, false);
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

    private static Map<String,Object> batchView(String id, String state, int revision, List<Map<String,Object>> items) {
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
        if ("leave".equals(kind) && scheduleConflict(c, user.uid(), starts, ends))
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

    /** No schema initialization, writes, locks or remote lookups on the briefing path. */
    public Map<String,Object> dailyBriefing(Identity.User user) throws Exception {
        return dailyBriefing(user, now());
    }

    Map<String,Object> dailyBriefing(Identity.User user, long at) throws Exception {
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
    private static long number(Object value){return value instanceof Number n?n.longValue():0;}
    private static int integer(Object value){return value instanceof Number n?n.intValue():0;}
}
