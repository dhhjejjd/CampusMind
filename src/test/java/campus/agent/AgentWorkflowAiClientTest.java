package campus.agent;

import campus.access.Identity;
import campus.agent.AgentWorkflowAiClient.Enrichment;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpServer;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.lang.reflect.Proxy;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;
import org.junit.jupiter.params.provider.ValueSource;
import static org.junit.jupiter.api.Assertions.*;

class AgentWorkflowAiClientTest {
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final Identity.User USER = new Identity.User("test-owner", "student", "test-owner", "", "test-session");
    private static final String AUTH = "Bearer mock-preview-a";
    private static final String SCOPE = "test-policy";
    private static final String RAW = "RAW_ANSWER_MUST_NOT_TRAVEL";
    private static final String TEXT = "请假应事先申请。";
    private static final long NOW = 1_800_000_000L;

    private record Call(String method, URI target, String authorization, JsonNode body) {}
    private final LinkedBlockingQueue<Call> calls = new LinkedBlockingQueue<>();
    private final ExecutorService handlers = Executors.newFixedThreadPool(2);
    private HttpServer server;

    private URI serve(HttpHandler handler) throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.setExecutor(handlers);
        server.createContext("/", exchange -> {
            try (exchange) {
                calls.add(new Call(exchange.getRequestMethod(), exchange.getRequestURI(),
                    exchange.getRequestHeaders().getFirst("Authorization"), JSON.readTree(exchange.getRequestBody())));
                handler.handle(exchange);
            }
        });
        server.start();
        return URI.create("http://127.0.0.1:" + server.getAddress().getPort());
    }

    @AfterEach void closeServer() {
        if (server != null) server.stop(0);
        handlers.shutdownNow();
    }

    private static void reply(HttpExchange exchange, int status, String payload) throws IOException {
        byte[] bytes = payload.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json");
        exchange.sendResponseHeaders(status, bytes.length);
        exchange.getResponseBody().write(bytes);
    }

    private AgentWorkflowAiClient client(int status, String payload) throws IOException {
        return new AgentWorkflowAiClient(serve(exchange -> reply(exchange, status, payload)), SCOPE);
    }

    private static HttpServletRequest request(String authorization) {
        return (HttpServletRequest) Proxy.newProxyInstance(HttpServletRequest.class.getClassLoader(),
            new Class<?>[]{HttpServletRequest.class}, (proxy, method, args) ->
                "getHeader".equals(method.getName()) && "Authorization".equalsIgnoreCase((String) args[0])
                    ? authorization : null);
    }

    private static ObjectNode leave() {
        return JSON.createObjectNode().put("kind", "leave").put("course", "PRIVATE_COURSE")
            .put("startsAt", NOW + 86400).put("endsAt", NOW + 90000).put("reason", "illness").put("exam", false);
    }

    private static ObjectNode source() {
        return JSON.createObjectNode().put("ref", 1).put("version", 1)
            .put("document", "422852c4-a8c7-4914-84a2-95e8a08645c1")
            .put("chunk", "1077f51a-8da9-470a-bd58-a9f5d326550c")
            .put("heading", "请假").put("location", "第一条").put("text", TEXT);
    }

    private static ObjectNode response(ObjectNode... sources) {
        var root = JSON.createObjectNode().put("answer", RAW);
        var rows = root.putArray("sources");
        for (var row : sources) rows.add(row);
        return root;
    }

    private static Enrichment preview(AgentWorkflowAiClient client, JsonNode body, String authorization) {
        return client.enrich(USER, body, AgentWorkflowPolicy.plan(body, NOW, Map.of()), request(authorization));
    }

    private static void assertFallback(Enrichment enrichment) {
        assertEquals("deterministic-fallback", enrichment.sourceMode());
        assertTrue(enrichment.citations().isEmpty());
    }

    private static void assertLive(Enrichment enrichment, String text) {
        assertEquals("live-ai", enrichment.sourceMode());
        assertEquals(1, enrichment.citations().size());
        assertEquals(text, enrichment.citations().get(0).get("text"));
        var result = JSON.valueToTree(enrichment).toString();
        for (String marker : List.of(RAW, "mock-preview-", USER.session(), "PRIVATE_COURSE")) {
            assertFalse(result.contains(marker), marker);
        }
    }

    @Test void retrievesOnlySourcesAndKeepsTheLocalPlanIntact() throws Exception {
        var client = client(200, response(source(), source(), source().put("ref", 2)).toString());
        var body = leave();
        var plan = AgentWorkflowPolicy.plan(body, NOW, Map.of());
        JsonNode before = JSON.valueToTree(plan);
        var enrichment = client.enrich(USER, body, plan, request(AUTH));
        assertLive(enrichment, TEXT);
        var row = enrichment.citations().get(0);
        assertEquals("live-ai", row.get("sourceMode"));
        assertEquals(source().get("document").asText(), row.get("document"));
        assertEquals(source().get("chunk").asText(), row.get("chunk"));
        assertEquals(1L, ((Number) row.get("version")).longValue());
        assertEquals("请假", row.get("heading"));
        assertEquals("第一条", row.get("article"));
        assertEquals(before, JSON.valueToTree(plan));
        assertEquals(1, calls.size());
        var call = calls.remove();
        assertEquals("POST", call.method());
        assertTrue(call.target().getPath().contains("/test-owner/"));
        assertTrue(call.target().getPath().endsWith("/scopes/test-policy/retrieve"));
        assertEquals(AUTH, call.authorization());
        var question = call.body().path("question").asText();
        assertTrue(question.contains("请假"));
        assertEquals(JSON.createObjectNode().put("question", question).put("mode", "hybrid"), call.body());
        for (String marker : List.of("PRIVATE_COURSE", "illness", USER.session(), AUTH, RAW)) {
            assertFalse(question.contains(marker), marker);
        }
    }

    @Test void spaceQueryRedactsCredentialLikeTextBeforeRetrieval() throws Exception {
        String marker = "x".repeat(48);
        var body = JSON.createObjectNode().put("kind", "space").put("query", "找空闲教室 " + marker)
            .put("startsAt", NOW + 86400).put("endsAt", NOW + 90000);
        var client = client(200, response(source()).toString());
        var result = preview(client, body, AUTH);
        assertLive(result, TEXT);
        assertFalse(calls.remove().body().toString().contains(marker));
        assertFalse(result.toString().contains(marker));
    }

    @Test void privateScoresAndRankingsDoNotChangeTheRetrievalOrEscapeWithTheAnswer() throws Exception {
        var client = client(200, response(source()).toString());
        var body = JSON.createObjectNode().put("kind", "eligibility").put("grade", 3).put("requiredCredits", 140)
            .put("rankPercent", 12.345).put("comprehensiveRankPercent", 23.456)
            .put("exceptionalEvidence", true).put("basicConditions", true);
        var course = body.putArray("courses").addObject().put("credits", 2).put("score", 87.625);
        var first = preview(client, body, AUTH);
        course.put("score", 63.875);
        body.put("rankPercent", 51.125).put("comprehensiveRankPercent", 67.375).put("grade", 1);
        var second = preview(client, body, AUTH);
        assertLive(first, TEXT);
        assertEquals(first, second);
        assertEquals(2, calls.size());
        var call = calls.remove();
        assertEquals(call, calls.remove());
        assertTrue(call.body().path("question").isTextual());
        assertEquals(2, call.body().size());
        for (String marker : List.of("87.625", "12.345", "23.456", "courses", "score", "rankPercent", RAW)) {
            assertFalse(call.toString().contains(marker), marker);
            assertFalse(first.toString().contains(marker), marker);
        }
    }

    @Test void unconfiguredAnonymousOrUnauthorizedCallsNeverContactTheService() throws Exception {
        var client = client(200, response(source()).toString());
        var body = leave();
        var plan = AgentWorkflowPolicy.plan(body, NOW, Map.of());
        assertFallback(preview(new AgentWorkflowAiClient(null, SCOPE), body, AUTH));
        assertFallback(client.enrich(null, body, plan, request(AUTH)));
        assertFallback(client.enrich(USER, body, plan, null));
        assertFallback(preview(client, body, null));
        for (String invalid : List.of("", "Basic mock", "Bearer ", "Bearer mock other", "Bearer " + "x".repeat(4096))) {
            assertFallback(preview(client, body, invalid));
        }
        assertTrue(calls.isEmpty());
    }

    @Test void disconnectAfterSuccessfulRetrievalDoesNotReuseSources() throws Exception {
        var base = serve(exchange -> {
            if (calls.size() == 1) reply(exchange, 200, response(source()).toString());
            // On the second request the server closes the socket without sending headers.
        });
        var client = new AgentWorkflowAiClient(base, SCOPE);
        assertLive(preview(client, leave(), AUTH), TEXT);
        assertFallback(preview(client, leave(), AUTH));
        assertTrue(calls.size() >= 2);
    }

    @ParameterizedTest @ValueSource(ints = {401, 403, 503})
    void errorStatusCannotPromoteAnOtherwiseValidSource(int status) throws Exception {
        assertFallback(preview(client(status, response(source()).toString()), leave(), AUTH));
        assertEquals(1, calls.size());
    }

    private static Stream<String> invalidResponses() {
        return Stream.of("", "{", "null", "{}", "{\"answer\":\"" + RAW + "\"}", "{\"sources\":{}}",
            response().toString(), response(source()).put("abstained", true).toString(),
            response(source()) + " {}", response(source()).put("answer", "x".repeat(100_000)).toString(),
            response(source(), source().put("chunk", "46242b82-d314-49ac-a786-400cc25756f4")).toString(),
            response(source(), source().put("version", -1)).toString(),
            response(source().without("version")).toString(), response(source().put("version", 0)).toString(),
            response(source().put("version", "1")).toString(), response(source().put("ref", "1")).toString(),
            response(source().put("ref", 0)).toString(), response(source().put("ref", 7)).toString(),
            response(source().put("ref", 1.5)).toString(), response(source().put("document", "invalid")).toString(),
            response(source().put("chunk", "invalid")).toString(), response(source().put("text", "  ")).toString(),
            response(source().put("text", 123)).toString());
    }

    @ParameterizedTest(name = "invalid response {index}") @MethodSource("invalidResponses")
    void abstentionAndMalformedRepliesFailClosed(String payload) throws Exception {
        assertFallback(preview(client(200, payload), leave(), AUTH));
        assertEquals(1, calls.size());
    }

    private static void awaitRelease(CountDownLatch release) throws IOException {
        try {
            if (!release.await(8, TimeUnit.SECONDS)) throw new IOException("Test response was never released");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IOException(e);
        }
    }

    @Test void slowRetrievalFallsBackBeforeTheServerResponds() throws Exception {
        var release = new CountDownLatch(1);
        var base = serve(exchange -> {
            awaitRelease(release);
            reply(exchange, 200, response(source()).toString());
        });
        var client = new AgentWorkflowAiClient(base, SCOPE, Duration.ofMillis(500));
        try {
            assertTimeoutPreemptively(Duration.ofSeconds(3), () -> assertFallback(preview(client, leave(), AUTH)));
            assertEquals(1, calls.size());
        } finally {
            release.countDown();
        }
    }

    @ParameterizedTest @ValueSource(ints = {200, 503})
    void sameOwnerConcurrentPreviewsKeepTheirOwnSourcesWhenRepliesAreReversed(int secondStatus) throws Exception {
        var releaseFirst = new CountDownLatch(1);
        String examText = "缓考须提交书面申请。";
        var base = serve(exchange -> {
            if (AUTH.equals(exchange.getRequestHeaders().getFirst("Authorization"))) {
                awaitRelease(releaseFirst);
                reply(exchange, 200, response(source()).toString());
            } else {
                var exam = source().put("chunk", "46242b82-d314-49ac-a786-400cc25756f4").put("text", examText);
                reply(exchange, secondStatus, response(exam).toString());
            }
        });
        var client = new AgentWorkflowAiClient(base, SCOPE, Duration.ofSeconds(6));
        var caller = Executors.newSingleThreadExecutor();
        try {
            var first = caller.submit(() -> preview(client, leave(), AUTH));
            var a = calls.poll(3, TimeUnit.SECONDS);
            assertNotNull(a);
            assertEquals(AUTH, a.authorization());
            var second = preview(client, leave().put("exam", true), "Bearer mock-preview-b");
            assertFalse(first.isDone());
            releaseFirst.countDown();
            var b = calls.remove();
            assertEquals("Bearer mock-preview-b", b.authorization());
            assertEquals(a.target(), b.target());
            assertNotEquals(a.body(), b.body());
            if (secondStatus == 200) assertLive(second, examText);
            else assertFallback(second);
            assertLive(first.get(3, TimeUnit.SECONDS), TEXT);
            assertTrue(calls.isEmpty());
        } finally {
            releaseFirst.countDown();
            caller.shutdownNow();
        }
    }
}
