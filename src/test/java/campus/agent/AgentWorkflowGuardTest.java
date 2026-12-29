package campus.agent;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.web.AgentWorkflowController;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import org.junit.jupiter.api.Test;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class AgentWorkflowGuardTest {
    static final String LEAVE_RESPONSE = """
        {"status":"matched","needsProof":true,"proofReason":"请核对医院诊断证明。",
         "clauses":[{"clauseId":"B247-002","title":"甲校·学生请假管理办法","article":"二",
         "snippet":"学生因病请假，须经二级甲等以上医院诊断，并经学生所在学院审核同意，方可办理请假手续。"}]}
        """;

    private static ObjectNode leave(long start, long length) {
        return HttpSupport.json.createObjectNode().put("kind", "leave").put("course", "私人课程")
            .put("reason", "illness").put("exam", true).put("startsAt", start).put("endsAt", start + length);
    }

    private static final class GuardEndpoint implements AutoCloseable {
        final HttpServer server;
        final URI base;
        final List<JsonNode> requests = new CopyOnWriteArrayList<>();
        volatile String response = LEAVE_RESPONSE;
        volatile int status = 200;
        volatile long delayMs;

        GuardEndpoint(AgentWorkflowServiceContractTest.WorkflowDb db) throws Exception {
            server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            base = URI.create("http://127.0.0.1:" + server.getAddress().getPort());
            server.createContext("/internal/policy-guard", exchange -> {
                try (exchange) {
                    assertEquals("POST", exchange.getRequestMethod());
                    assertEquals("test-internal", exchange.getRequestHeaders().getFirst("X-Internal-Token"));
                    assertNull(exchange.getRequestHeaders().getFirst("Authorization"));
                    assertEquals(0, db.borrowed.get());
                    requests.add(HttpSupport.json.readTree(exchange.getRequestBody()));
                    if (delayMs > 0) try {
                        Thread.sleep(delayMs);
                    } catch (InterruptedException interrupted) {
                        Thread.currentThread().interrupt();
                        return;
                    }
                    byte[] body = response.getBytes(StandardCharsets.UTF_8);
                    exchange.sendResponseHeaders(status, body.length);
                    exchange.getResponseBody().write(body);
                }
            });
            server.start();
        }

        AgentWorkflowAiClient client(int timeoutMs, String token) {
            return new AgentWorkflowAiClient(base, "policy", HttpClient.newHttpClient(),
                Duration.ofMillis(timeoutMs), AgentWorkflowAiClient.LlmConfig.disabled(), token);
        }

        @Override public void close() { server.stop(0); }
    }

    @Test void authenticatedPublicGuardRunsBeforeJdbcAndSurvivesReloadOnlyAsEvidence() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb(); var guard = new GuardEndpoint(db)) {
            var service = new AgentWorkflowService(db.jdbcForTest(), guard.client(2000, "test-internal"));
            long start = Instant.now().getEpochSecond() + 3600;
            var draft = service.preview(db.student, leave(start, 3 * 86400L + 1), db.request);
            var expected = HttpSupport.json.readTree(LEAVE_RESPONSE);
            assertEquals(expected, HttpSupport.json.valueToTree(draft.get("policyGuard")));
            assertEquals(expected, HttpSupport.json.valueToTree(draft.get("result")).path("policyGuard"));
            assertEquals(HttpSupport.json.readTree("""
                {"kind":"leave","slots":{"reason":"illness","exam":true,"leaveDays":4}}
                """), guard.requests.get(0));
            assertEquals("draft", draft.get("state"));
            assertTrue(rows(db.observer, "SELECT * FROM assistant_todo").isEmpty());
            assertEquals(draft.get("policyGuard"), service.list(db.student).get(0).get("policyGuard"));
            var parsed = service.parse(db.student, "明天上午8点到10点高数课发烧请病假", db.request);
            assertEquals(expected, HttpSupport.json.valueToTree(parsed.get("workflow")).path("policyGuard"));
            assertEquals(expected, HttpSupport.json.valueToTree(parsed.get("policyGuard")));
            assertEquals(2, guard.requests.size());
            var confirmed = service.confirm(db.student, draft.get("id").toString(), 1, db.request);
            assertEquals(draft.get("policyGuard"), confirmed.get("policyGuard"));
            var card = HttpSupport.json.valueToTree(service.dailyBriefing(db.student)).path("cards").path(0);
            assertEquals("workflow", card.path("action").path("type").asText());
            assertEquals(draft.get("id"), card.path("action").path("target").asText());
            assertTrue(card.path("policyRef").asText().contains("B247-002"));
            assertTrue(card.path("reason").asText().contains("证明材料"));
            assertEquals(2, guard.requests.size(), "history, confirm and briefing must not call AI");
        }
    }

    @Test void rankBandsUseWorseRankAndNeverSendGradesOrPersonalFields() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb(); var guard = new GuardEndpoint(db)) {
            guard.response = """
                {"status":"no_match","clauses":[],"needsProof":false,"proofReason":""}
                """;
            var client = guard.client(2000, "test-internal");
            ObjectNode body = (ObjectNode) HttpSupport.json.readTree("""
                {"kind":"eligibility","grade":2,"courses":[{"score":96,"credits":3}],"requiredCredits":25,
                 "rankPercent":8.5,"comprehensiveRankPercent":10,"exceptionalEvidence":false,"basicConditions":true}
                """);
            var bands = List.of("top10", "top30", "other");
            for (double rank : List.of(10.0, 30.0, 30.01)) {
                body.put("comprehensiveRankPercent", rank);
                var validated = AgentWorkflowPolicy.plan(body, 1L, Map.of());
                assertEquals("no_match", client.policyGuard(validated).status());
            }
            assertEquals(3, guard.requests.size());
            for (int i = 0; i < bands.size(); i++) {
                assertEquals(HttpSupport.json.valueToTree(Map.of("kind", "eligibility", "slots",
                    Map.of("rankBand", bands.get(i), "exceptionalEvidence", false))), guard.requests.get(i));
            }
        }
    }

    @Test void policyGuardCachesOnlyDeterministicResultsWithNormalizedSlots() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb(); var guard = new GuardEndpoint(db)) {
            var client = guard.client(2000, "test-internal");
            var body = leave(db.start, 3600);
            var plan = AgentWorkflowPolicy.plan(body, Instant.now().getEpochSecond(), Map.of());
            assertEquals("matched", client.policyGuard(plan).status());
            assertEquals("matched", client.policyGuard(plan).status());
            var samePolicy = leave(db.start + 300, 7200).put("course", "另一门课程");
            assertEquals("matched", client.policyGuard(
                AgentWorkflowPolicy.plan(samePolicy, Instant.now().getEpochSecond(), Map.of())).status());
            assertEquals(1, guard.requests.size(), "exact dates and course names are not policy cache keys");

            guard.status = 503;
            var different = leave(db.start, 2 * 86400L);
            different.put("exam", false);
            var differentPlan = AgentWorkflowPolicy.plan(different, Instant.now().getEpochSecond(), Map.of());
            assertEquals("unavailable", client.policyGuard(differentPlan).status());
            assertEquals("unavailable", client.policyGuard(differentPlan).status());
            assertEquals(3, guard.requests.size(), "unavailable responses must never be cached");
            guard.status = 200;
            guard.response = "{\"status\":\"no_match\",\"clauses\":[]}";
            assertEquals("no_match", client.policyGuard(differentPlan).status());
            assertEquals("no_match", client.policyGuard(differentPlan).status());
            assertEquals(4, guard.requests.size(), "a recovered no_match result should be cached");
            assertEquals("matched", client.policyGuard(plan).status(), "duration and exam flag separate policies");
        }
    }

    @Test void denialMalformedEvidenceAndTimeoutNeverInventClausesOrPreventPreview() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb(); var guard = new GuardEndpoint(db)) {
            var client = guard.client(2000, "test-internal");
            var body = leave(db.start, 3600);
            var plan = AgentWorkflowPolicy.plan(body, Instant.now().getEpochSecond(), Map.of());
            var expected = AgentWorkflowAiClient.PolicyGuard.unavailable();
            assertEquals(expected, guard.client(2000, "").policyGuard(plan));
            assertTrue(guard.requests.isEmpty());
            guard.status = 403;
            assertEquals(expected, client.policyGuard(plan));
            guard.status = 200;
            for (String malformed : List.of("{}", "null", LEAVE_RESPONSE + "{}",
                    LEAVE_RESPONSE.replace("B247-002", ""), LEAVE_RESPONSE.replace("true", "\"true\""),
                    LEAVE_RESPONSE.replace("B247-002", "malformed id"), LEAVE_RESPONSE.replace("matched", "approved"))) {
                guard.response = malformed;
                assertEquals(expected, client.policyGuard(plan));
            }
            guard.response = LEAVE_RESPONSE;
            guard.delayMs = 750;
            var service = new AgentWorkflowService(db.jdbcForTest(), guard.client(150, "test-internal"));
            var draft = service.preview(db.student, body, db.request);
            assertEquals("draft", draft.get("state"));
            assertEquals(expected.asMap(), draft.get("policyGuard"));
            assertTrue(rows(db.observer, "SELECT * FROM assistant_todo").isEmpty());
        }
    }

    @Test void impersonationAndCallerSuppliedGuardRejectedBeforeNetworkOrWrite() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb(); var guard = new GuardEndpoint(db)) {
            var service = new AgentWorkflowService(db.jdbcForTest(), guard.client(2000, "test-internal"));
            var controller = new AgentWorkflowController(service);
            var delegated = new Identity.User(db.student.uid(), "student", "someone-else", "", "");
            assertThrows(SecurityException.class, () -> controller.preview(delegated, db.request));
            assertThrows(SecurityException.class, () -> controller.parse(delegated, db.request));
            assertThrows(SecurityException.class, () -> controller.parseImage(delegated, db.request));
            assertThrows(SecurityException.class, () -> controller.proofText(delegated, db.request));
            var body = leave(db.start, 3600);
            body.set("policyGuard", HttpSupport.json.readTree(LEAVE_RESPONSE));
            assertThrows(IllegalArgumentException.class, () -> service.preview(db.student, body, db.request));
            assertTrue(guard.requests.isEmpty());
            assertTrue(rows(db.observer, "SELECT * FROM agent_workflow").isEmpty());
        }
    }
}
