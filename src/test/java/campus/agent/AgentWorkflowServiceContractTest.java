package campus.agent;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import com.baomidou.dynamic.datasource.DynamicRoutingDataSource;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.sun.net.httpserver.HttpServer;
import jakarta.servlet.http.HttpServletRequest;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.SQLException;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.function.Executable;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class AgentWorkflowServiceContractTest {
    private enum Step { PREVIEW, CONFIRM, UNDO }
    private enum Fault { AUDIT, ZERO_ROWS, ERROR }

    @ParameterizedTest
    @CsvSource({"PREVIEW,AUDIT", "CONFIRM,AUDIT", "UNDO,AUDIT",
        "CONFIRM,ZERO_ROWS", "UNDO,ZERO_ROWS",
        "PREVIEW,ERROR", "CONFIRM,ERROR", "UNDO,ERROR"})
    void failureRollsBackWorkflowReminderAndAudit(Step step, Fault fault) throws Exception {
        try (var db = new WorkflowDb()) {
            var draft = step == Step.PREVIEW ? null : db.preview("找空闲教室");
            if (step == Step.UNDO) db.confirm(draft);
            var before = db.snapshot();
            db.fault = fault;
            Executable action = switch (step) {
                case PREVIEW -> () -> db.preview("找空闲教室");
                case CONFIRM -> () -> db.confirm(draft);
                case UNDO -> () -> db.undo(draft);
            };
            switch (fault) {
                case AUDIT -> {
                    var failure = assertThrows(SQLException.class, action);
                    assertSame(db.auditFailure, failure);
                    assertArrayEquals(new Throwable[]{db.rollbackFailure}, failure.getSuppressed());
                }
                case ZERO_ROWS -> assertEquals(409, assertThrows(AgentWorkflowService.Conflict.class, action).status);
                case ERROR -> assertSame(db.auditError, assertThrows(AssertionError.class, action));
            }
            db.assertTransaction("rollback");
            assertEquals(before, db.snapshot());
        }
    }

    @Test void occupiedSlotRejectsSecondDraftUntilUndoAndKeepsOriginalDueTime() throws Exception {
        try (var db = new WorkflowDb()) {
            var first = db.preview("找空闲教室");
            var other = db.preview("找另一间教室");
            assertEquals(first.get("venue"), other.get("venue"));
            assertNotEquals(first.get("id"), other.get("id"));
            assertEquals(db.start, first.get("startsAt"));
            assertEquals(db.end, first.get("endsAt"));
            assertEquals(Map.of("starts_at", db.start, "ends_at", db.end), db.slot(first));
            assertTrue(rows(db.observer, "SELECT * FROM assistant_todo").isEmpty());
            var saved = db.confirm(first);
            assertEquals("submitted", saved.get("state"));
            assertEquals(2, saved.get("revision"));
            assertEquals(db.start, saved.get("startsAt"));
            assertEquals(db.end, saved.get("endsAt"));
            assertEquals(Map.of("starts_at", db.start, "ends_at", db.end), db.slot(first));
            var todo = db.onlyTodo();
            assertEquals(first.get("taskId"), todo.get("task_id"));
            assertEquals(db.start, todo.get("due_at"));
            assertEquals("open", todo.get("stage"));
            assertEquals(1, todo.get("revision"));

            var before = db.snapshot();
            assertEquals(409, assertThrows(AgentWorkflowService.Conflict.class, () -> db.confirm(other)).status);
            db.assertTransaction("rollback");
            assertEquals(before, db.snapshot());

            var undone = db.undo(first);
            assertEquals("withdrawn", undone.get("state"));
            assertEquals(3, undone.get("revision"));
            assertEquals(true, undone.get("reminderReverted"));
            assertEquals("cancel", db.onlyTodo().get("stage"));
            assertEquals(2, db.onlyTodo().get("revision"));
            assertEquals("submitted", db.confirm(other).get("state"));
            assertEquals(List.of(Map.of("task_id", other.get("taskId"))),
                rows(db.observer, "SELECT task_id FROM assistant_todo WHERE stage='open'"));
        }
    }

    @Test void confirmationRestoresZeroedLegacyTimesFromTheSavedInput() throws Exception {
        try (var db = new WorkflowDb()) {
            var draft = db.preview("找空闲教室");
            change(db.observer, "UPDATE agent_workflow SET starts_at=0,ends_at=0 WHERE id=?", draft.get("id"));
            assertEquals(Map.of("starts_at", 0L, "ends_at", 0L), db.slot(draft));
            db.confirm(draft);
            assertEquals(Map.of("starts_at", db.start, "ends_at", db.end), db.slot(draft));
            assertEquals(db.start, db.onlyTodo().get("due_at"));
        }
    }

    @Test void emojiAtTheTitleBoundaryIsKeptWholeInBothColumns() throws Exception {
        try (var db = new WorkflowDb()) {
            String head = "课".repeat(143) + "📚";
            String query = head + "📚" + "室".repeat(53);
            assertEquals(200, query.length());
            var draft = db.preview(query);
            assertEquals("空闲教室与路线：" + head, draft.get("title"));
            var saved = db.confirm(draft);
            assertEquals(query, ((ObjectNode) saved.get("input")).path("query").asText());
            assertEquals("核对并跟进：" + draft.get("title"), db.onlyTodo().get("title"));
        }
    }

    @Test void confirmAlsoBoundsExistingDraftWhoseTitleAlreadyFillsTheColumn() throws Exception {
        try (var db = new WorkflowDb()) {
            var draft = db.preview("教室");
            String head = "课".repeat(151) + "📚";
            String legacy = head + "📚" + "室".repeat(5);
            assertEquals(160, legacy.length());
            change(db.observer, "UPDATE agent_workflow SET title=? WHERE id=?", legacy, draft.get("id"));
            assertEquals(legacy, db.confirm(draft).get("title"));
            assertEquals("核对并跟进：" + head, db.onlyTodo().get("title"));
        }
    }

    @Test void unconfiguredSourceModeSurvivesPreviewConfirmationAndReload() throws Exception {
        try (var db = new WorkflowDb()) {
            var draft = db.preview("办事窗口");
            var submitted = db.confirm(draft);
            var reloaded = db.service.list(db.student).get(0);
            for (var view : List.of(draft, submitted, reloaded)) {
                assertEquals("deterministic-fallback", view.get("sourceMode"));
                var result = (Map<?, ?>) view.get("result");
                assertEquals(view.get("sourceMode"), result.get("sourceMode"));
                assertFalse(result.containsKey("liveAiCitations"));
                var citations = (List<?>) view.get("citations");
                assertEquals("demo-window-directory", ((Map<?, ?>) citations.get(0)).get("clauseId"));
            }
        }
    }

    @Test void livePreviewShowsDistinctSourcesButStoresOnlyTheModeAndLocalPlan() throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var borrowedAtRetrieval = new AtomicInteger(-1);
        try (var db = new WorkflowDb(URI.create("http://127.0.0.1:" + server.getAddress().getPort()))) {
            var source = Map.of("ref", 1, "version", 1, "document", UUID.randomUUID().toString(),
                "chunk", UUID.randomUUID().toString(), "text", "private-excerpt");
            var reply = HttpSupport.json.writeValueAsBytes(Map.of("sources", List.of(source, source),
                "answer", "raw-answer"));
            server.createContext("/", exchange -> {
                try (exchange) {
                    exchange.getRequestBody().readAllBytes();
                    borrowedAtRetrieval.set(db.borrowed.get());
                    exchange.getResponseHeaders().set("Content-Type", "application/json");
                    exchange.sendResponseHeaders(200, reply.length);
                    exchange.getResponseBody().write(reply);
                }
            });
            server.start();
            var draft = db.preview("办事窗口");
            assertEquals(0, borrowedAtRetrieval.get());
            assertEquals("live-ai", draft.get("sourceMode"));
            var citations = (List<?>) draft.get("citations");
            assertEquals(2, citations.size());
            assertEquals("demo-window-directory", ((Map<?, ?>) citations.get(0)).get("clauseId"));
            assertEquals("private-excerpt", ((Map<?, ?>) citations.get(1)).get("text"));
            assertEquals(List.of(citations.get(1)), ((Map<?, ?>) draft.get("result")).get("liveAiCitations"));
            assertFalse(draft.toString().contains("raw-answer"));
            var afterPreview = db.snapshot();
            var submitted = db.confirm(draft);
            for (var view : List.of(submitted, db.service.list(db.student).get(0))) {
                assertEquals("live-ai", view.get("sourceMode"));
                assertEquals(List.of(citations.get(0)), view.get("citations"));
                assertFalse(((Map<?, ?>) view.get("result")).containsKey("liveAiCitations"));
            }
            String persisted = List.of(afterPreview, db.snapshot()).toString();
            for (String marker : List.of("private-excerpt", "raw-answer", "test-request-token",
                    source.get("chunk").toString(), source.get("document").toString()))
                assertFalse(persisted.contains(marker), marker);
        } finally {
            server.stop(0);
        }
    }

    @Test void parseBorrowsNoJdbcConnectionDuringLlmOrRetrieval() throws Exception {
        var llm = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var retrieval = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var borrowedAtLlm = new AtomicInteger(-1);
        var borrowedAtRetrieval = new AtomicInteger(-1);
        try (var db = new WorkflowDb(URI.create("http://127.0.0.1:" + retrieval.getAddress().getPort()))) {
            var slots = Map.of("kind", "leave", "slots", Map.of(
                "course", "高等数学", "startsAt", db.start, "endsAt", db.end,
                "reason", "illness", "exam", false), "missingFields", List.of(), "confidence", 0.93);
            var reply = HttpSupport.json.writeValueAsBytes(Map.of("choices", List.of(
                Map.of("message", Map.of("content", HttpSupport.json.writeValueAsString(slots))))));
            llm.createContext("/", exchange -> {
                try (exchange) {
                    exchange.getRequestBody().readAllBytes();
                    borrowedAtLlm.set(db.borrowed.get());
                    exchange.getResponseHeaders().set("Content-Type", "application/json");
                    exchange.sendResponseHeaders(200, reply.length);
                    exchange.getResponseBody().write(reply);
                }
            });
            var source = Map.of("ref", 1, "version", 1, "document", UUID.randomUUID().toString(),
                "chunk", UUID.randomUUID().toString(), "text", "请假应事先申请。");
            var retrievalReply = HttpSupport.json.writeValueAsBytes(Map.of("sources", List.of(source)));
            retrieval.createContext("/", exchange -> {
                try (exchange) {
                    exchange.getRequestBody().readAllBytes();
                    borrowedAtRetrieval.set(db.borrowed.get());
                    exchange.getResponseHeaders().set("Content-Type", "application/json");
                    exchange.sendResponseHeaders(200, retrievalReply.length);
                    exchange.getResponseBody().write(retrievalReply);
                }
            });
            llm.start();
            retrieval.start();
            var llmConfig = AgentWorkflowAiClient.LlmConfig.direct(
                URI.create("http://127.0.0.1:" + llm.getAddress().getPort() + "/chat/completions"),
                "test-key", "test-model", "chat", Duration.ofSeconds(2));
            var service = new AgentWorkflowService(db.jdbcForTest(),
                new AgentWorkflowAiClient(URI.create("http://127.0.0.1:" + retrieval.getAddress().getPort()),
                    "policy", HttpClient.newHttpClient(), Duration.ofSeconds(2), llmConfig));
            var parsed = service.parse(db.student, "明天下午两点到四点高数课发烧请病假", db.request);
            assertEquals(0, borrowedAtLlm.get(), "LLM must run before borrowing a JDBC connection");
            assertEquals(0, borrowedAtRetrieval.get(), "retrieval must run before borrowing a JDBC connection");
            assertEquals("live-llm", parsed.get("parseMode"));
            assertEquals("draft", parsed.get("status"));
            assertEquals("live-ai", parsed.get("sourceMode"));
            assertNotNull(parsed.get("workflow"));
            db.assertTransaction("commit");
        } finally {
            llm.stop(0);
            retrieval.stop(0);
        }
    }

    /** A separate observer sees only committed state. All service connections go through Jdbc. */
    static final class WorkflowDb implements AutoCloseable {
        final long start = Instant.now().getEpochSecond() + 7 * 86400L, end = start + 3600;
        final Identity.User student = new Identity.User("workflow-test", "student", "workflow-test", "", "");
        final HttpServletRequest request = (HttpServletRequest) Proxy.newProxyInstance(
            HttpServletRequest.class.getClassLoader(), new Class<?>[]{HttpServletRequest.class},
            (proxy, method, args) -> switch (method.getName()) {
                case "getAttribute" -> "trace".equals(args[0]) ? "test" : null;
                case "getHeader" -> "Authorization".equals(args[0]) ? "Bearer test-request-token" : null;
                default -> null;
            });
        final Connection observer;
        final AgentWorkflowService service;
        private final DynamicRoutingDataSource pools = new DynamicRoutingDataSource(List.of());
        private final List<List<String>> transactions = java.util.Collections.synchronizedList(new ArrayList<>());
        private final SQLException auditFailure = new SQLException("audit failed");
        private final SQLException rollbackFailure = new SQLException("rollback acknowledgement failed");
        private final AssertionError auditError = new AssertionError("unexpected audit error");
        private Fault fault;
        final AtomicInteger borrowed = new AtomicInteger();

        WorkflowDb() throws SQLException { this(null); }

        WorkflowDb(URI endpoint) throws SQLException {
            String url = "jdbc:h2:mem:" + UUID.randomUUID() + ";MODE=MySQL;DATABASE_TO_LOWER=TRUE";
            observer = DriverManager.getConnection(url);
            change(observer, "RUNSCRIPT FROM 'local-schema.sql'");
            change(observer, "RUNSCRIPT FROM 'lab/20261129-identity.sql'");
            pools.addDataSource("primary", new DriverManagerDataSource(url) {
                @Override public Connection getConnection() throws SQLException {
                    return track(super.getConnection());
                }
            });
            service = new AgentWorkflowService(new Jdbc(pools), new AgentWorkflowAiClient(endpoint, "policy", Duration.ofSeconds(4), AgentWorkflowAiClient.LlmConfig.disabled()));
        }

        Jdbc jdbcForTest() {
            return new Jdbc(pools);
        }

        Map<String, Object> preview(String query) throws Exception {
            var body = HttpSupport.json.createObjectNode().put("kind", "space").put("query", query)
                .put("startsAt", start).put("endsAt", end);
            var result = service.preview(student, body, request);
            assertTransaction("commit");
            return result;
        }

        Map<String, Object> confirm(Map<String, Object> draft) throws Exception {
            var result = service.confirm(student, draft.get("id").toString(), 1, request);
            assertTransaction("commit");
            return result;
        }

        Map<String, Object> undo(Map<String, Object> draft) throws Exception {
            var result = service.undo(student, draft.get("id").toString(), 2, request);
            assertTransaction("commit");
            return result;
        }

        private void assertTransaction(String outcome) {
            assertEquals(0, borrowed.get());
            assertEquals(List.of(List.of("auto=false", outcome, "auto=true", "close:auto=true")), transactions);
            transactions.clear();
        }

        Map<String, Object> onlyTodo() throws SQLException {
            var todos = rows(observer, "SELECT * FROM assistant_todo");
            assertEquals(1, todos.size());
            return todos.get(0);
        }

        private Map<String, Object> slot(Map<String, Object> draft) throws SQLException {
            return rows(observer, "SELECT starts_at,ends_at FROM agent_workflow WHERE id=?", draft.get("id")).get(0);
        }

        private List<List<Map<String, Object>>> snapshot() throws SQLException {
            return List.of(rows(observer, "SELECT * FROM agent_workflow ORDER BY id"),
                rows(observer, "SELECT * FROM assistant_todo ORDER BY task_id"),
                rows(observer, "SELECT * FROM auth_audit ORDER BY seq"));
        }

        private Connection track(Connection raw) {
            borrowed.incrementAndGet();
            List<String> events = new ArrayList<>();
            return (Connection) Proxy.newProxyInstance(Connection.class.getClassLoader(), new Class<?>[]{Connection.class},
                (proxy, method, args) -> {
                    switch (method.getName()) {
                        case "prepareStatement" -> {
                            String sql = ((String) args[0]).stripLeading();
                            if (fault != null && (sql.startsWith("INSERT INTO auth_audit") || sql.startsWith("UPDATE agent_workflow")))
                                return inject((PreparedStatement) invoke(raw, method, args), sql);
                        }
                        case "setAutoCommit" -> {
                            if (events.isEmpty()) transactions.add(events);
                            events.add("auto=" + args[0]);
                        }
                        case "commit" -> events.add("commit");
                        case "rollback" -> {
                            events.add("rollback");
                            raw.rollback();
                            // Simulate a lost acknowledgement after the database actually rolled back.
                            if (fault == Fault.AUDIT) throw rollbackFailure;
                            return null;
                        }
                        case "close" -> {
                            events.add("close:auto=" + raw.getAutoCommit());
                            borrowed.decrementAndGet();
                        }
                    }
                    return invoke(raw, method, args);
                });
        }

        private PreparedStatement inject(PreparedStatement raw, String sql) {
            return (PreparedStatement) Proxy.newProxyInstance(PreparedStatement.class.getClassLoader(),
                new Class<?>[]{PreparedStatement.class}, (proxy, method, args) -> {
                    if (method.getName().equals("executeUpdate")) {
                        if (fault == Fault.ZERO_ROWS && sql.startsWith("UPDATE agent_workflow")) return 0;
                        if (fault != Fault.ZERO_ROWS && sql.startsWith("INSERT INTO auth_audit")) {
                            raw.executeUpdate();
                            if (fault == Fault.AUDIT) throw auditFailure;
                            throw auditError;
                        }
                    }
                    return invoke(raw, method, args);
                });
        }

        private static Object invoke(Object target, Method method, Object[] args) throws Throwable {
            try { return method.invoke(target, args); }
            catch (InvocationTargetException failure) { throw failure.getCause(); }
        }

        @Override public void close() throws SQLException {
            try (observer) {
                pools.destroy();
                assertEquals(0, borrowed.get());
            }
        }
    }
}
