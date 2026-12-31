package campus.agent;

import campus.access.Identity;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.lang.reflect.Proxy;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class AgentWorkflowAiClientParseTest {
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final Identity.User USER = new Identity.User("parse-owner", "student", "parse-owner", "", "");
    private static final ZonedDateTime CLOCK = ZonedDateTime.of(2026, 6, 15, 9, 0, 0, 0, ZoneId.of("Asia/Shanghai"));
    private static final long NOW = CLOCK.toEpochSecond();
    private final AtomicReference<HttpServer> server = new AtomicReference<>();

    private URI serve(String content) throws IOException {
        return serve(exchange -> reply(exchange, 200, envelope(content)));
    }

    private URI serve(Handler handler) throws IOException {
        var created = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        created.createContext("/", exchange -> {
            try (exchange) { handler.handle(exchange); }
        });
        created.start();
        // A single test may exercise two independent provider failures in sequence.
        var previous = server.getAndSet(created);
        if (previous != null) previous.stop(0);
        return URI.create("http://127.0.0.1:" + created.getAddress().getPort() + "/chat/completions");
    }

    @AfterEach void stop() {
        var current = server.getAndSet(null);
        if (current != null) current.stop(0);
    }

    private interface Handler { void handle(HttpExchange exchange) throws IOException; }

    private static void reply(HttpExchange exchange, int status, String body) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json");
        exchange.sendResponseHeaders(status, bytes.length);
        exchange.getResponseBody().write(bytes);
    }

    private static String envelope(String content) throws IOException {
        return JSON.writeValueAsString(java.util.Map.of("choices",
            List.of(java.util.Map.of("message", java.util.Map.of("content", content)))));
    }

    private static String live(String kind, String slots, String missing) {
        return "{\"kind\":\"" + kind + "\",\"slots\":" + slots
            + ",\"missingFields\":" + missing + ",\"confidence\":0.91}";
    }

    private static AgentWorkflowAiClient client(URI endpoint, Duration timeout) {
        return new AgentWorkflowAiClient(null, "policy", HttpClientHolder.client(),
            Duration.ofMillis(400), AgentWorkflowAiClient.LlmConfig.direct(endpoint, "test-secret",
                "test-model", "chat", timeout));
    }

    private static final class HttpClientHolder {
        static java.net.http.HttpClient client() { return java.net.http.HttpClient.newHttpClient(); }
    }

    private static HttpServletRequest request() {
        return (HttpServletRequest) Proxy.newProxyInstance(HttpServletRequest.class.getClassLoader(),
            new Class<?>[]{HttpServletRequest.class}, (proxy, method, args) ->
                "getAttribute".equals(method.getName()) && "trace".equals(args[0]) ? "parse-test" : null);
    }

    @Test void normalLlmJsonPassesThePolicyAndReturnsStructuredSlots() throws Exception {
        long start = CLOCK.plusDays(1).withHour(14).toEpochSecond(), end = start + 7200;
        URI endpoint = serve(live("leave",
            "{\"course\":\"高等数学\",\"startsAt\":" + start + ",\"endsAt\":" + end
                + ",\"reason\":\"illness\",\"exam\":false}", "[]"));
        var parsed = client(endpoint, Duration.ofSeconds(2)).parseUtterance(
            USER, "明天下午两点到四点高数课发烧想请假", NOW, request());
        assertEquals("live-llm", parsed.parseMode());
        assertEquals("ready", parsed.status());
        assertEquals("leave", parsed.kind());
        assertEquals("高等数学", parsed.extractedSlots().path("course").asText());
        assertTrue(parsed.missingFields().isEmpty());
        assertEquals("leave", parsed.candidate().path("kind").asText());
        assertEquals(start, parsed.candidate().path("startsAt").asLong());
        assertEquals(end, parsed.candidate().path("endsAt").asLong());
    }

    @Test void responsesWireSendsConfiguredActorHeaderAndReadsOutputText() throws Exception {
        long start = CLOCK.plusDays(1).withHour(14).toEpochSecond(), end = start + 7200;
        var actor = new AtomicReference<String>();
        URI endpoint = serve(exchange -> {
            actor.set(exchange.getRequestHeaders().getFirst("x-openai-actor-authorization"));
            String content = live("leave",
                "{\"course\":\"高等数学\",\"startsAt\":" + start + ",\"endsAt\":" + end
                    + ",\"reason\":\"illness\",\"exam\":false}", "[]");
            reply(exchange, 200, JSON.writeValueAsString(java.util.Map.of(
                "output_text", content)));
        });
        var client = new AgentWorkflowAiClient(null, "policy", HttpClientHolder.client(),
            Duration.ofMillis(400), AgentWorkflowAiClient.LlmConfig.direct(
                endpoint, "test-secret", "test-model", "responses", Duration.ofSeconds(2),
                "local-image-extension"));
        var parsed = client.parseUtterance(
            USER, "明天下午两点到四点高数课发烧想请假", NOW, request());
        assertEquals("local-image-extension", actor.get());
        assertEquals("live-llm", parsed.parseMode());
        assertEquals("ready", parsed.status());
        assertEquals("高等数学", parsed.extractedSlots().path("course").asText());
    }

    @Test void injectedSlotIsRejectedByPolicyAndCannotEscapeThroughFallback() throws Exception {
        long start = NOW + 86400, end = start + 7200;
        String malicious = live("leave", "{\"course\":\"高数\",\"startsAt\":" + start + ",\"endsAt\":" + end
            + ",\"reason\":\"illness\",\"exam\":false,\"owner\":\"someone-else\"}", "[]");
        URI endpoint = serve(malicious);
        var parsed = client(endpoint, Duration.ofSeconds(2)).parseUtterance(
            USER, "明天上午8点到10点高数课发烧请病假", NOW, request());
        assertEquals("deterministic-parser", parsed.parseMode());
        assertEquals("ready", parsed.status());
        assertFalse(parsed.candidate().has("owner"));
        assertFalse(parsed.extractedSlots().has("owner"));
        assertFalse(parsed.toString().contains("someone-else"));
    }

    @Test void llmMissingRequiredSlotsReturnsNeedsClarificationWithoutInventingValues() throws Exception {
        URI endpoint = serve(live("space", "{\"query\":\"找空闲教室\"}", "[\"startsAt\",\"endsAt\"]"));
        var parsed = client(endpoint, Duration.ofSeconds(2)).parseUtterance(
            USER, "帮我找一间空闲教室", NOW, request());
        assertEquals("live-llm", parsed.parseMode());
        assertEquals("needs_clarification", parsed.status());
        assertNull(parsed.candidate());
        assertEquals(List.of("startsAt", "endsAt"), parsed.missingFields());
        assertTrue(parsed.clarification().contains("开始时间"));
    }

    @Test void liveModelCannotInventAnEndTimeFromASingleClockTime() throws Exception {
        long start = NOW + 86400, inventedEnd = start + 7200;
        URI endpoint = serve(live("leave",
            "{\"course\":\"高数\",\"startsAt\":" + start + ",\"endsAt\":" + inventedEnd
                + ",\"reason\":\"illness\",\"exam\":true}", "[]"));
        var parsed = client(endpoint, Duration.ofSeconds(2)).parseUtterance(
            USER, "明天下午两点高数课发烧，帮我起草病假申请", NOW, request());
        assertEquals("live-llm", parsed.parseMode());
        assertEquals("needs_clarification", parsed.status());
        assertTrue(parsed.missingFields().contains("endsAt"));
        assertFalse(parsed.extractedSlots().has("endsAt"));
        assertFalse(parsed.extractedSlots().path("exam").asBoolean(true));
        assertNull(parsed.candidate());
    }

    @Test void liveModelExplicitVenueAndPurposeAreGroundableFromTheUtterance() throws Exception {
        long start = NOW + 86400, end = start + 4 * 3600;
        URI endpoint = serve(live("space",
            "{\"query\":\"空闲教室\",\"purpose\":\"service_window\",\"startsAt\":" + start
                + ",\"endsAt\":" + end + "}", "[]"));
        var parsed = client(endpoint, Duration.ofSeconds(2)).parseUtterance(
            USER, "帮我找明天上午南教楼附近能自习的空闲教室", NOW, request());
        assertEquals("live-llm", parsed.parseMode());
        assertEquals("ready", parsed.status());
        assertEquals("南教楼", parsed.extractedSlots().path("preferredVenue").asText());
        assertEquals("classroom", parsed.extractedSlots().path("purpose").asText());
        // The provider supplied 09:00–13:00, but “明天上午” has a fixed 08:00–12:00 policy.
        assertEquals(CLOCK.plusDays(1).withHour(8).toEpochSecond(), parsed.extractedSlots().path("startsAt").asLong());
        assertEquals(CLOCK.plusDays(1).withHour(12).toEpochSecond(), parsed.extractedSlots().path("endsAt").asLong());
        assertNotNull(parsed.candidate());
    }

    @Test void slowLlmFallsBackToDeterministicParserBeforeProviderResponds() throws Exception {
        var release = new CountDownLatch(1);
        URI endpoint = serve(exchange -> {
            try {
                if (!release.await(5, TimeUnit.SECONDS)) throw new IOException("test latch");
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                throw new IOException(interrupted);
            }
            reply(exchange, 200, envelope(live("space", "{}", "[\"query\",\"startsAt\",\"endsAt\"]")));
        });
        try {
            var parsed = assertTimeoutPreemptively(Duration.ofSeconds(3), () ->
                client(endpoint, Duration.ofMillis(120)).parseUtterance(
                    USER, "明天上午8点到10点南教楼附近找空闲教室", NOW, request()));
            assertEquals("deterministic-parser", parsed.parseMode());
            assertEquals("ready", parsed.status());
            assertEquals("space", parsed.kind());
            assertTrue(parsed.candidate().path("startsAt").asLong() > NOW);
        } finally {
            release.countDown();
        }
    }

    @Test void simpleReminderAndRepairSkipTheConfiguredCloudProvider() throws Exception {
        var calls = new AtomicInteger();
        URI endpoint = serve(exchange -> {
            calls.incrementAndGet();
            reply(exchange, 200, envelope(live("todo", "{\"title\":\"不应被调用\"}", "[]")));
        });
        var client = client(endpoint, Duration.ofSeconds(2));

        var reminder = client.parseUtterance(
            USER, "提醒我交高数作业", NOW, request());
        assertEquals("deterministic-parser", reminder.parseMode());
        assertEquals("ready", reminder.status());
        assertEquals("todo", reminder.kind());
        assertEquals("交高数作业", reminder.extractedSlots().path("title").asText());
        assertNotNull(reminder.candidate());

        var repair = client.parseUtterance(
            USER, "报修3号楼402空调漏水", NOW, request());
        assertEquals("deterministic-parser", repair.parseMode());
        assertEquals("ready", repair.status());
        assertEquals("repair", repair.kind());
        assertEquals("3号楼402", repair.extractedSlots().path("location").asText());
        assertEquals("空调漏水", repair.extractedSlots().path("description").asText());
        assertNotNull(repair.candidate());
        assertEquals(0, calls.get(), "complete simple actions must not touch the cloud endpoint");

        var partialWindow = client.parseUtterance(
            USER, "提醒我明天9点交高数作业", NOW, request());
        assertEquals("deterministic-parser", partialWindow.parseMode());
        assertEquals("ready", partialWindow.status());
        assertTrue(partialWindow.missingFields().isEmpty());
        assertTrue(partialWindow.extractedSlots().path("startsAt").asLong() > NOW);
        assertFalse(partialWindow.extractedSlots().has("endsAt"));
        assertNotNull(partialWindow.candidate());
        assertEquals(0, calls.get(), "a single explicit reminder time is complete without inventing an end");
    }

    @Test void incompleteSimpleRepairClarifiesLocallyWithoutCallingTheModel() throws Exception {
        var calls = new AtomicInteger();
        URI endpoint = serve(exchange -> {
            calls.incrementAndGet();
            reply(exchange, 200, envelope(live("repair",
                "{\"description\":\"空调漏水\"}", "[\"location\"]")));
        });
        var parsed = client(endpoint, Duration.ofSeconds(2)).parseUtterance(
            USER, "帮我报修空调漏水", NOW, request());
        assertEquals(0, calls.get());
        assertEquals("deterministic-parser", parsed.parseMode());
        assertEquals("needs_clarification", parsed.status());
        assertEquals(List.of("location"), parsed.missingFields());
        assertNull(parsed.candidate());
    }

    @Test void fastPathInProcessProbeStaysOffTheCloudCallCount() throws Exception {
        var calls = new AtomicInteger();
        URI endpoint = serve(exchange -> {
            calls.incrementAndGet();
            reply(exchange, 200, envelope(live("todo", "{\"title\":\"不应被调用\"}", "[]")));
        });
        var client = client(endpoint, Duration.ofSeconds(2));
        for (int i = 0; i < 10; i++) {
            assertEquals("deterministic-parser",
                client.parseUtterance(USER, "提醒我交高数作业", NOW, request()).parseMode());
        }
        long[] nanos = new long[120];
        for (int i = 0; i < nanos.length; i++) {
            long started = System.nanoTime();
            var parsed = client.parseUtterance(USER, "提醒我交高数作业", NOW, request());
            nanos[i] = System.nanoTime() - started;
            assertEquals("ready", parsed.status());
        }
        java.util.Arrays.sort(nanos);
        double p50 = nanos[59] / 1_000_000.0;
        double p95 = nanos[113] / 1_000_000.0;
        assertEquals(0, calls.get());
        System.out.printf(java.util.Locale.ROOT,
            "PERF_FASTPATH p50Ms=%.3f p95Ms=%.3f samples=120 cloudCalls=0%n", p50, p95);
    }

    @Test void malformedOrUnauthorizedProviderResponseNeverPromotesRawText() throws Exception {
        URI malformed = serve("not-json");
        var parsed = client(malformed, Duration.ofSeconds(2)).parseUtterance(
            USER, "明天上午8点到10点南教楼附近找空闲教室", NOW, request());
        assertEquals("deterministic-parser", parsed.parseMode());
        assertEquals("space", parsed.kind());
        var unauthorized = serve((Handler) exchange -> reply(exchange, 401,
            envelope(live("space", "{\"query\":\"x\"}", "[]"))));
        var fallback = client(unauthorized, Duration.ofSeconds(2)).parseUtterance(
            USER, "明天上午8点到10点南教楼附近找空闲教室", NOW, request());
        assertEquals("deterministic-parser", fallback.parseMode());
        assertFalse(fallback.missingFields().contains("raw"));
    }

    @Test void deterministicFallbackHandlesTheThreeProductExamplesWithoutInventingFacts() {
        var fallback = new AgentWorkflowAiClient(null, "policy", Duration.ofSeconds(2),
            AgentWorkflowAiClient.LlmConfig.disabled());
        var leave = fallback.parseUtterance(USER,
            "明天下午两点高数课发烧想去医院，帮我查下冲突并起草病假申请", NOW, request());
        assertEquals("deterministic-parser", leave.parseMode());
        assertEquals("leave", leave.kind());
        assertEquals("needs_clarification", leave.status());
        assertTrue(leave.missingFields().contains("endsAt"));
        assertEquals("高数", leave.extractedSlots().path("course").asText());

        var space = fallback.parseUtterance(USER,
            "帮我找明天上午南教楼附近能自习的空闲教室并规划 3D 路线", NOW, request());
        assertEquals("deterministic-parser", space.parseMode());
        assertEquals("ready", space.status());
        assertEquals("space", space.kind());
        assertEquals("南教楼", space.extractedSlots().path("preferredVenue").asText());
        assertEquals(8 * 3600, space.extractedSlots().path("startsAt").asLong()
            - CLOCK.toLocalDate().plusDays(1)
                .atStartOfDay(ZoneId.of("Asia/Shanghai")).toEpochSecond());

        var eligibility = fallback.parseUtterance(USER,
            "我大二修了 22 学分（高数 3 学分 92 分、线代 2 学分 88 分），专业排名 8%、综测 9%，帮我核对国奖申请资格",
            NOW, request());
        assertEquals("deterministic-parser", eligibility.parseMode());
        assertEquals("eligibility", eligibility.kind());
        assertEquals("needs_clarification", eligibility.status());
        assertEquals(2, eligibility.extractedSlots().path("courses").size());
        assertTrue(eligibility.missingFields().contains("requiredCredits"));
        assertEquals("", eligibility.extractedSlots().path("requiredCredits").asText());
    }
}
