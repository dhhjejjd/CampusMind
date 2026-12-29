package campus.agent;

import campus.access.Identity;
import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.UUID;

/** Private retrieval plus bounded JSON slot extraction. Neither delegates decisions. */
public final class AgentWorkflowAiClient {
    public record Enrichment(String sourceMode, List<Map<String, Object>> citations) {}
    /** An empty evidence list must never be interpreted as approval. */
    record PolicyGuard(String status, List<Map<String, String>> clauses, boolean needsProof, String proofReason) {
        static PolicyGuard unavailable() { return new PolicyGuard("unavailable", List.of(), false, ""); }
        static PolicyGuard noMatch() { return new PolicyGuard("no_match", List.of(), false, ""); }

        Map<String,Object> asMap() {
            return Map.of("status", status, "clauses", clauses, "needsProof", needsProof, "proofReason", proofReason);
        }
    }
    public record ParsedUtterance(String parseMode, String status, String kind, ObjectNode extractedSlots,
                                  List<String> missingFields, double confidence, String clarification,
                                  ObjectNode candidate) {}
    public record ParsedBatch(String parseMode, List<ParsedUtterance> actions) {}
    public static final String LIVE_LLM = AgentWorkflowUtteranceParser.LIVE;
    public static final String DETERMINISTIC_PARSER = AgentWorkflowUtteranceParser.DETERMINISTIC;
    static final String FALLBACK = "deterministic-fallback";
    private static final Enrichment OFFLINE = new Enrichment(FALLBACK, List.of());
    private static final Duration DEFAULT_LLM_TIMEOUT = Duration.ofSeconds(12);
    private static final int MAX_IMAGE_BYTES = 5 * 1024 * 1024;
    private final HttpClient http;
    private final URI endpoint;
    private final Duration timeout;
    private final String scope;
    private final AgentWorkflowLlmParser parser;
    private final AgentWorkflowGuardClient guard;
    private final String internalToken;

    // Production shares the service address, client and connection pool with AiGateway.
    public AgentWorkflowAiClient(URI base, String scope, HttpClient http) {
        this(base, scope, http, Duration.ofSeconds(4), LlmConfig.fromEnvironment());
    }

    AgentWorkflowAiClient(URI base, String scope) {
        this(base, scope, Duration.ofSeconds(4), LlmConfig.fromEnvironment());
    }

    AgentWorkflowAiClient(URI base, String scope, Duration timeout) {
        this(base, scope, HttpClient.newHttpClient(), timeout, LlmConfig.fromEnvironment());
    }

    AgentWorkflowAiClient(URI base, String scope, Duration timeout, LlmConfig llm) {
        this(base, scope, HttpClient.newHttpClient(), timeout, llm == null ? LlmConfig.disabled() : llm);
    }

    AgentWorkflowAiClient(URI base, String scope, HttpClient http, Duration timeout, LlmConfig llm) {
        this(base, scope, http, timeout, llm, System.getenv("INTERNAL_API_TOKEN"));
    }

    AgentWorkflowAiClient(URI base, String scope, HttpClient http, Duration timeout, LlmConfig llm, String internalToken) {
        this.internalToken = Objects.toString(internalToken, "").strip();
        this.http = http;
        this.timeout = timeout;
        this.scope = scope;
        boolean valid = base != null && base.getHost() != null && base.getUserInfo() == null
            && base.getQuery() == null && base.getFragment() == null
            && Set.of("http", "https").contains(base.getScheme())
            && scope != null && scope.matches("[A-Za-z0-9_-]{1,48}");
        this.endpoint = valid ? base : null;
        this.parser = new AgentWorkflowLlmParser(http, llm == null ? LlmConfig.disabled() : llm);
        this.guard = new AgentWorkflowGuardClient(http, endpoint, timeout, this.internalToken);
    }

    public Enrichment enrich(Identity.User user, JsonNode body, AgentWorkflowPolicy.Validated plan,
                             HttpServletRequest request) {
        if (endpoint == null || user == null || request == null) return OFFLINE;
        String bearer = request.getHeader("Authorization");
        if (bearer == null || bearer.length() > 4096 || !bearer.matches("Bearer [^\\s\\p{Cntrl}]+"))
            return OFFLINE;
        try {
            String uid = URLEncoder.encode(user.uid(), StandardCharsets.UTF_8).replace("+", "%20");
            URI uri = endpoint.resolve("/users/" + uid + "/scopes/" + scope + "/retrieve");
            var payload = Map.of("question", question(body, plan), "mode", "hybrid");
            var req = HttpRequest.newBuilder(uri).timeout(timeout)
                .header("Authorization", bearer).header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofByteArray(HttpSupport.json.writeValueAsBytes(payload))).build();
            var response = http.send(req, HttpResponse.BodyHandlers.ofByteArray());
            if (response.statusCode() != 200 || response.body().length > 96 * 1024) return OFFLINE;
            JsonNode root = HttpSupport.json.reader().with(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
                .readTree(response.body());
            if (root == null || root.path("abstained").asBoolean()) return OFFLINE;
            var refs = citations(root.path("sources"));
            return refs.isEmpty() ? OFFLINE : new Enrichment("live-ai", refs);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            return OFFLINE;
        } catch (IOException | IllegalArgumentException unavailable) {
            return OFFLINE;
        }
    }

    PolicyGuard policyGuard(AgentWorkflowPolicy.Validated plan) {
        return guard.check(plan);
    }

    /** Only the trusted internal service receives the image. No user headers or cloud prompts. */
    String extractImageText(byte[] image, String mediaType) {
        if (image == null || image.length == 0 || image.length > MAX_IMAGE_BYTES)
            throw new IllegalArgumentException("图片为空或超过 5 MiB");
        if (!matchesHeader(image, mediaType)) throw new IllegalArgumentException("图片格式与声明不一致或文件损坏");
        if (endpoint == null || internalToken.isEmpty())
            throw new AgentWorkflowService.Unavailable("图片识别服务未配置，请改用文字输入");
        try {
            var req = HttpRequest.newBuilder(endpoint.resolve("/internal/extract-text"))
                .timeout(Duration.ofSeconds(20)).header("Content-Type", mediaType)
                .header("X-Internal-Token", internalToken)
                .POST(HttpRequest.BodyPublishers.ofByteArray(image)).build();
            var response = http.send(req, HttpResponse.BodyHandlers.ofByteArray());
            if (Set.of(400, 413, 422).contains(response.statusCode()))
                throw new IllegalArgumentException("图片无效或文字无法识别，请裁剪清晰的单张图片后重试");
            if (response.statusCode() != 200 || response.body().length > 64 * 1024)
                throw new AgentWorkflowService.Unavailable("图片识别服务不可用，请稍后重试或改用文字输入");
            JsonNode root = HttpSupport.json.reader().with(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
                .with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(response.body());
            if (root == null || !root.path("text").isTextual())
                throw new AgentWorkflowService.Unavailable("图片识别服务返回格式异常");
            String text = root.path("text").asText().strip();
            if (text.length() < 2 || text.length() > 300)
                throw new IllegalArgumentException("图片识别出的事务文本须为 2 至 300 字，请裁剪后重试");
            return text;
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            throw new AgentWorkflowService.Unavailable("图片识别请求被中断");
        } catch (IOException unavailable) {
            throw new AgentWorkflowService.Unavailable("图片识别服务暂不可用，请稍后重试");
        }
    }

    // Reject obvious mismatches before transfer. The server also decodes and checks every frame.
    private static boolean matchesHeader(byte[] image, String mediaType) {
        if (image.length < 12) return false;
        return switch (Objects.toString(mediaType, "")) {
            case "image/png" -> java.nio.ByteBuffer.wrap(image).getLong() == 0x89504E470D0A1A0AL;
            case "image/jpeg" -> image[0] == (byte) 0xff && image[1] == (byte) 0xd8 && image[2] == (byte) 0xff;
            case "image/webp" -> new String(image, 0, 4, StandardCharsets.US_ASCII).equals("RIFF")
                && new String(image, 8, 4, StandardCharsets.US_ASCII).equals("WEBP");
            default -> false;
        };
    }

    /**
     * Extract slots without borrowing a JDBC connection. Invalid, timed-out or policy-rejected
     * model output is discarded and replaced by the deterministic parser.
     */
    public ParsedUtterance parseUtterance(Identity.User user, String utterance, long nowEpochSeconds,
                                          HttpServletRequest request) {
        var batch = parseUtteranceBatch(user, utterance, nowEpochSeconds, request);
        if (batch.actions().size() != 1) throw new IllegalArgumentException("复合事务需要使用批量解析入口");
        return batch.actions().get(0);
    }

    public ParsedBatch parseUtteranceBatch(Identity.User user, String utterance, long nowEpochSeconds,
                                           HttpServletRequest request) {
        if (user == null || request == null) throw new SecurityException();
        String text = utterance == null ? "" : utterance.strip();
        if (text.length() < 2 || text.length() > 300) throw new IllegalArgumentException("自然语言长度须为 2 至 300 字");
        return batch(parser.parse(text, nowEpochSeconds, request));
    }

    static ParsedBatch parseLocal(String text, long nowEpochSeconds) {
        return batch(AgentWorkflowUtteranceParser.deterministicBatch(text, nowEpochSeconds));
    }

    private static ParsedBatch batch(List<AgentWorkflowUtteranceParser.Parsed> parsed) {
        return new ParsedBatch(parsed.get(0).parseMode(), parsed.stream().map(AgentWorkflowAiClient::result).toList());
    }

    private static ParsedUtterance result(AgentWorkflowUtteranceParser.Parsed parsed) {
        return new ParsedUtterance(parsed.parseMode(), parsed.status(), parsed.kind(), parsed.slots(),
            parsed.missingFields(), parsed.confidence(), parsed.clarification(), parsed.body());
    }

    static final class LlmConfig {
        private final URI endpoint;
        private final String apiKey;
        private final String model;
        private final String wire;
        private final Duration timeout;
        private final String actorAuthorization;

        private LlmConfig(URI endpoint, String apiKey, String model, String wire, Duration timeout,
                          String actorAuthorization) {
            this.endpoint = endpoint;
            this.apiKey = apiKey == null ? "" : apiKey.strip();
            this.model = model == null ? "" : model.strip();
            this.wire = wire == null ? "" : wire.strip();
            this.timeout = timeout == null ? DEFAULT_LLM_TIMEOUT : timeout;
            this.actorAuthorization = actorAuthorization == null ? "" : actorAuthorization.strip();
        }

        static LlmConfig disabled() {
            return new LlmConfig(null, "", "", "", DEFAULT_LLM_TIMEOUT, "");
        }

        static LlmConfig direct(URI endpoint, String key, String model, String wire, Duration timeout) {
            return direct(endpoint, key, model, wire, timeout, "");
        }

        static LlmConfig direct(URI endpoint, String key, String model, String wire, Duration timeout,
                                String actorAuthorization) {
            var config = new LlmConfig(endpoint, key, model, wire, timeout, actorAuthorization);
            return config.validForRequest() ? config : disabled();
        }

        static LlmConfig fromEnvironment() {
            Map<String, String> env = System.getenv();
            String explicitUrl = clean(env.get("CAMPUS_AGENT_LLM_URL"));
            String key = clean(env.get("CAMPUS_AGENT_LLM_API_KEY"));
            String rawWire = clean(env.get("CAMPUS_AGENT_LLM_WIRE_API")).toLowerCase();
            String url = explicitUrl;
            String model = clean(env.get("CAMPUS_AGENT_LLM_MODEL"));
            String actorAuthorization = clean(env.get("CAMPUS_AGENT_LLM_ACTOR_AUTHORIZATION"));
            if (!explicitUrl.isEmpty()) {
                if (rawWire.isEmpty()) rawWire = explicitUrl.contains("/responses") ? "responses" : "chat";
                if (key.isEmpty()) key = clean(env.get("OPENAI_API_KEY"));
                if (model.isEmpty()) model = clean(env.get("AI_MODEL"));
                return direct(resolveEndpoint(explicitUrl, rawWire, false), key, model, rawWire,
                    DEFAULT_LLM_TIMEOUT, actorAuthorization);
            }
            String deepSeek = clean(env.get("DEEPSEEK_API_KEY"));
            String openAi = clean(env.get("OPENAI_API_KEY"));
            String campusAi = clean(env.get("CAMPUS_AI_URL"));
            String provider = clean(env.get("AI_PROVIDER")).toLowerCase();
            if (provider.isEmpty()) provider = !deepSeek.isEmpty() ? "deepseek" : (!openAi.isEmpty() ? "openai" : "");
            String providerWire = "openai".equals(provider) ? "responses" : "chat";
            if (!campusAi.isEmpty() && !model.isEmpty()) {
                String configuredWire = rawWire.isEmpty() ? providerWire : rawWire;
                String configuredKey = switch (provider) {
                    case "openai" -> openAi;
                    case "qwen", "dashscope" -> clean(env.get("DASHSCOPE_API_KEY"));
                    default -> deepSeek;
                };
                var configured = direct(resolveEndpoint(campusAi, configuredWire, true), configuredKey, model,
                    configuredWire, DEFAULT_LLM_TIMEOUT, actorAuthorization);
                if (configured.configured()) return configured;
            }
            if ("openai".equals(provider) && !openAi.isEmpty() && !model.isEmpty()) {
                return direct(URI.create("https://api.openai.com/v1/responses"), openAi, model,
                    "responses", DEFAULT_LLM_TIMEOUT, "");
            }
            if ("deepseek".equals(provider) && !deepSeek.isEmpty()) {
                return direct(URI.create("https://api.deepseek.com/chat/completions"), deepSeek,
                    model.isEmpty() ? "deepseek-chat" : model, "chat", DEFAULT_LLM_TIMEOUT, "");
            }
            return disabled();
        }

        private boolean validForRequest() {
            boolean validEndpoint = endpoint != null && endpoint.getHost() != null && endpoint.getUserInfo() == null
                && endpoint.getQuery() == null && endpoint.getFragment() == null
                && (("https".equals(endpoint.getScheme()))
                    || ("http".equals(endpoint.getScheme()) && Set.of("127.0.0.1", "localhost", "::1").contains(endpoint.getHost())));
            return validEndpoint && apiKey.matches("[!-~]{1,2048}") && model.matches("[A-Za-z0-9._:/@-]{2,80}")
                && ("responses".equals(wire) || "chat".equals(wire))
                && (actorAuthorization.isEmpty() || actorAuthorization.matches("[A-Za-z0-9._-]{1,80}"))
                && timeout.toMillis() >= 50 && timeout.toMillis() <= 30_000;
        }

        boolean configured() {
            return endpoint != null;
        }

        URI endpoint() {
            return endpoint;
        }

        String apiKey() {
            return apiKey;
        }

        String model() {
            return model;
        }

        boolean responses() {
            return "responses".equals(wire);
        }

        Duration timeout() {
            return timeout;
        }

        String actorAuthorization() {
            return actorAuthorization;
        }

        private static String clean(String value) {
            return value == null ? "" : value.strip();
        }

        private static URI resolveEndpoint(String raw, String wire, boolean requireKnownPath) {
            try {
                URI base = URI.create(raw);
                String path = base.getPath() == null ? "" : base.getPath();
                String suffix = "responses".equals(wire) ? "/responses" : "/chat/completions";
                if (path.endsWith(suffix)) return base;
                if (requireKnownPath && !path.matches(".*/(v1|openai/v1)$")) return null;
                String text = raw.endsWith("/") ? raw.substring(0, raw.length() - 1) : raw;
                return URI.create(text + suffix);
            } catch (RuntimeException invalid) {
                return null;
            }
        }

        @Override public String toString() {
            return "LlmConfig[endpoint=" + endpoint + ",model=" + model + ",wire=" + wire + ",key=REDACTED]";
        }
    }

    private static String question(JsonNode body, AgentWorkflowPolicy.Validated plan) {
        // Keep course names, grades, ranks, dates and medical details out of the request.
        return switch (plan.kind()) {
            case "leave" -> body.path("exam").asBoolean()
                ? "请假、期末考试缓考、证明材料和审批要求"
                : "学生请假、事先申请、批准和材料要求";
            case "space" -> "校园场馆、教室或办事窗口使用规定 " + Identity.safePrompt(plan.input().path("query").asText());
            case "todo" -> "校园个人待办与提醒的本地记录边界";
            case "repair" -> "校园设施报修跟进的记录边界与安全说明";
            default -> "学分绩点、国家奖学金申请年级、排名门槛、突出表现证明和审核要求";
        };
    }

    private static List<Map<String, Object>> citations(JsonNode sources) {
        if (!sources.isArray() || sources.size() > 6) return List.of();
        var result = new ArrayList<Map<String, Object>>();
        var seen = new HashSet<String>();
        var refs = new HashSet<Integer>();
        for (JsonNode source : sources) {
            JsonNode index = source.path("ref"), version = source.path("version");
            String document = source.path("document").asText("");
            String chunk = source.path("chunk").asText("");
            String text = clean(source.path("text"), 800);
            if (!index.isIntegralNumber() || !index.canConvertToInt() || index.intValue() < 1 || index.intValue() > 6
                || !version.isIntegralNumber() || !version.canConvertToLong() || version.longValue() < 1
                || !uuid(document) || !uuid(chunk) || text.isEmpty()) return List.of();
            if (!seen.add(chunk)) continue;
            if (!refs.add(index.intValue())) return List.of();
            var row = new LinkedHashMap<String, Object>();
            row.put("clauseId", "live-" + index.intValue());
            row.put("sourceMode", "live-ai");
            row.put("document", document);
            row.put("chunk", chunk);
            row.put("version", version.longValue());
            row.put("heading", clean(source.path("heading"), 160));
            row.put("article", clean(source.path("location"), 120));
            row.put("text", text);
            result.add(row);
        }
        return List.copyOf(result);
    }

    private static boolean uuid(String value) {
        return value.length() == 36 && UUID.fromString(value).toString().equalsIgnoreCase(value);
    }

    static String clean(JsonNode value, int limit) {
        if (!value.isTextual()) return "";
        String text = value.textValue().replaceAll("\\p{Cntrl}+", " ").strip();
        return text.length() <= limit ? text : text.substring(0, text.offsetByCodePoints(0,
            Math.min(limit, text.codePointCount(0, text.length()))));
    }
}
