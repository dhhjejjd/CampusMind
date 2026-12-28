package campus.agent;

import campus.infra.HttpSupport;
import campus.web.AgentWorkflowController;
import com.sun.net.httpserver.HttpServer;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import static campus.agent.AgentWorkflowControllerParseTest.imageRequest;
import static campus.infra.Jdbc.rows;
import static org.junit.jupiter.api.Assertions.*;

class AgentWorkflowImageClientTest {
    private static byte[] image(String format) throws Exception {
        var out = new ByteArrayOutputStream();
        assertTrue(ImageIO.write(new BufferedImage(16, 16, BufferedImage.TYPE_INT_RGB), format, out));
        return out.toByteArray();
    }

    private static URI endpoint(HttpServer server) {
        return URI.create("http://127.0.0.1:" + server.getAddress().getPort());
    }

    private static AgentWorkflowAiClient client(HttpServer server) {
        var llm = AgentWorkflowAiClient.LlmConfig.direct(endpoint(server).resolve("/chat/completions"),
            "test-key", "test-model", "chat", Duration.ofSeconds(2));
        return new AgentWorkflowAiClient(endpoint(server), "policy", HttpClient.newHttpClient(),
            Duration.ofSeconds(2), llm, "test-internal");
    }

    @Test void authenticatedImageUsesLocalParserWithoutCloudOrJdbcAndRequiresExplicitConfirmation() throws Exception {
        byte[] png = image("png");
        String transcript = "明天上午8点到10点高数课发烧请病假并报修南教楼空调";
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var otherCalls = new AtomicInteger();
        var guardCalls = new AtomicInteger();
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            server.createContext("/", exchange -> {
                try (exchange) {
                    otherCalls.incrementAndGet();
                    exchange.sendResponseHeaders(503, -1);
                }
            });
            server.createContext("/internal/policy-guard", exchange -> {
                try (exchange) {
                    assertEquals(0, db.borrowed.get());
                    assertEquals("test-internal", exchange.getRequestHeaders().getFirst("X-Internal-Token"));
                    assertNull(exchange.getRequestHeaders().getFirst("Authorization"));
                    assertEquals(HttpSupport.json.readTree("""
                        {"kind":"leave","slots":{"reason":"illness","exam":false,"leaveDays":1}}
                        """), HttpSupport.json.readTree(exchange.getRequestBody()));
                    byte[] reply = AgentWorkflowGuardTest.LEAVE_RESPONSE.getBytes(java.nio.charset.StandardCharsets.UTF_8);
                    guardCalls.incrementAndGet();
                    exchange.sendResponseHeaders(200, reply.length);
                    exchange.getResponseBody().write(reply);
                }
            });
            server.createContext("/internal/extract-text", exchange -> {
                try (exchange) {
                    assertEquals(0, db.borrowed.get());
                    assertEquals("test-internal", exchange.getRequestHeaders().getFirst("X-Internal-Token"));
                    assertNull(exchange.getRequestHeaders().getFirst("Authorization"));
                    assertEquals("image/png", exchange.getRequestHeaders().getFirst("Content-Type"));
                    assertArrayEquals(png, exchange.getRequestBody().readAllBytes());
                    byte[] reply = HttpSupport.json.writeValueAsBytes(Map.of("text", transcript));
                    exchange.sendResponseHeaders(200, reply.length);
                    exchange.getResponseBody().write(reply);
                }
            });
            server.start();
            var service = new AgentWorkflowService(db.jdbcForTest(), client(server));
            var controller = new AgentWorkflowController(service);
            var result = controller.parseImage(db.student, imageRequest(png, "image/png"));
            assertEquals(transcript, result.get("recognizedText"));
            assertEquals("deterministic-parser", result.get("parseMode"));
            assertEquals(2, ((List<?>) result.get("actions")).size());
            assertEquals("draft", result.get("state"));
            assertEquals(0, otherCalls.get());
            assertEquals(1, guardCalls.get());
            var actions = HttpSupport.json.valueToTree(result.get("actions"));
            assertEquals("matched", actions.path(0).path("policyGuard").path("status").asText());
            assertEquals("no_match", actions.path(1).path("policyGuard").path("status").asText());
            assertTrue(rows(db.observer, "SELECT * FROM assistant_todo").isEmpty());
            assertFalse(service.list(db.student).toString().contains(transcript));
            assertFalse(rows(db.observer, "SELECT * FROM auth_audit").toString().contains(transcript));
            assertEquals("submitted", service.confirmBatch(db.student, result.get("batchId").toString(),
                1, null, db.request).get("state"));
            assertEquals(2, rows(db.observer, "SELECT * FROM assistant_todo").size());
        } finally { server.stop(0); }
    }

    @Test void proofOcrIsTransientEvenWhenTextLooksLikeAnExecutableCommand() throws Exception {
        byte[] png = image("png");
        String text = "提醒我明天提交材料并报修宿舍空调";
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        var calls = new AtomicInteger();
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            server.createContext("/", exchange -> {
                try (exchange) {
                    calls.incrementAndGet();
                    assertEquals("/internal/extract-text", exchange.getRequestURI().getPath());
                    assertEquals(0, db.borrowed.get());
                    assertEquals("test-internal", exchange.getRequestHeaders().getFirst("X-Internal-Token"));
                    assertNull(exchange.getRequestHeaders().getFirst("Authorization"));
                    assertArrayEquals(png, exchange.getRequestBody().readAllBytes());
                    byte[] reply = HttpSupport.json.writeValueAsBytes(Map.of("text", text));
                    exchange.sendResponseHeaders(200, reply.length);
                    exchange.getResponseBody().write(reply);
                }
            });
            server.start();
            var controller = new AgentWorkflowController(new AgentWorkflowService(db.jdbcForTest(), client(server)));
            assertThrows(SecurityException.class, () -> controller.proofText(null, imageRequest(png, "image/png")));
            assertThrows(IllegalArgumentException.class, () -> controller.proofText(db.student, imageRequest(png, "text/plain")));
            assertThrows(IllegalArgumentException.class, () -> controller.proofText(db.student, imageRequest(png, "image/jpeg")));
            assertThrows(IllegalArgumentException.class, () -> controller.proofText(db.student,
                imageRequest(new byte[5 * 1024 * 1024 + 1], "image/png")));
            assertEquals(Map.of("recognizedText", text), controller.proofText(db.student, imageRequest(png, "image/png")));
            assertEquals(1, calls.get());
            for (String table : List.of("assistant_todo", "agent_workflow", "agent_workflow_batch", "auth_audit"))
                assertTrue(rows(db.observer, "SELECT * FROM " + table).isEmpty(), table);
        } finally { server.stop(0); }
    }

    @ParameterizedTest
    @ValueSource(ints = {400, 413, 422, 401, 503, 200})
    void badFilesAndUnavailableOcrAreDistinctAndNeverReturnFakeText(int status) throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/internal/extract-text", exchange -> {
            try (exchange) {
                exchange.getRequestBody().readAllBytes();
                exchange.sendResponseHeaders(status, -1);
            }
        });
        server.start();
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var service = new AgentWorkflowService(db.jdbcForTest(), client(server));
            var jpg = image("jpeg");
            assertThrows(IllegalArgumentException.class, () -> service.parseImage(db.student, jpg, "image/webp", db.request));
            var failure = assertThrows(RuntimeException.class,
                () -> service.parseImage(db.student, jpg, "image/jpeg", db.request));
            if (List.of(400, 413, 422).contains(status)) assertInstanceOf(IllegalArgumentException.class, failure);
            else assertInstanceOf(AgentWorkflowService.Unavailable.class, failure);
            assertTrue(service.list(db.student).isEmpty());
        } finally { server.stop(0); }
    }

    @Test void unconfiguredInternalTokenRejectsBeforeTransport() throws Exception {
        var client = new AgentWorkflowAiClient(URI.create("http://127.0.0.1:1"), "policy", HttpClient.newHttpClient(),
            Duration.ofSeconds(1), AgentWorkflowAiClient.LlmConfig.disabled(), "");
        assertThrows(AgentWorkflowService.Unavailable.class, () -> client.extractImageText(image("png"), "image/png"));
    }
}
