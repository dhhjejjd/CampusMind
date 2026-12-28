package campus.agent;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.RuntimeSettings;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import jakarta.servlet.http.HttpServletRequest;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import org.springframework.stereotype.Service;

/**
 * Small, fail-closed bridge to the existing AI knowledge endpoint.
 *
 * The workflow remains usable when the optional service is absent.  In that
 * case the deterministic policy index is explicitly surfaced as the source
 * mode.  The client never persists model text or credentials in a workflow.
 */
@Service
public final class AgentWorkflowAiClient {
    public record Enrichment(String sourceMode, List<Map<String, Object>> citations) {}

    private final HttpClient http = HttpClient.newBuilder()
        .connectTimeout(Duration.ofSeconds(2)).build();
    private final URI endpoint;
    private final boolean configured;
    private final String scope;

    public AgentWorkflowAiClient() {
        String raw = System.getenv("CAMPUS_AI_URL");
        this.scope = boundedScope(System.getenv().getOrDefault("CAMPUS_AGENT_KNOWLEDGE_SCOPE", "policy"));
        URI resolved = null;
        if (raw != null && !raw.isBlank()) {
            try { resolved = URI.create(raw.trim()); } catch (IllegalArgumentException ignored) { }
        } else if (RuntimeSettings.LOCAL) {
            try {
                var file = java.nio.file.Path.of(System.getProperty("catalina.base", "."), "conf", "library.port");
                if (java.nio.file.Files.isRegularFile(file)) {
                    int port = Integer.parseInt(java.nio.file.Files.readString(file).strip());
                    if (port > 1024 && port <= 65535) {
                        String host = System.getenv().getOrDefault("CAMPUS_LIBRARY_HOST", "127.0.0.1");
                        resolved = URI.create("http://" + host + ":" + port);
                    }
                }
            } catch (Exception ignored) { }
        }
        this.endpoint = resolved;
        this.configured = resolved != null && resolved.getScheme() != null && resolved.getHost() != null;
    }

    public Enrichment enrich(Identity.User user, JsonNode body, AgentWorkflowPolicy.Validated plan,
                             HttpServletRequest request) {
        if (!configured || user == null) return fallback();
        String bearer = request == null ? "" : Objects.toString(request.getHeader("Authorization"), "");
        if (!bearer.startsWith("Bearer ") || bearer.length() > 4096) return fallback();
        try {
            ObjectNode payload = HttpSupport.json.createObjectNode();
            payload.put("question", question(body, plan));
            payload.put("mode", "hybrid");
            payload.put("workflow", false);
            URI uri = endpoint.resolve("/users/" + encode(user.uid()) + "/scopes/" + encode(scope) + "/ask");
            var req = HttpRequest.newBuilder(uri).timeout(Duration.ofSeconds(4))
                .header("Authorization", bearer).header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofByteArray(HttpSupport.json.writeValueAsBytes(payload))).build();
            var response = http.send(req, HttpResponse.BodyHandlers.ofByteArray());
            if (response.statusCode() < 200 || response.statusCode() >= 300) return fallback();
            JsonNode root = HttpSupport.json.readTree(response.body());
            List<Map<String, Object>> citations = citations(root.path("sources"));
            if (citations.isEmpty()) return fallback();
            return new Enrichment("live-ai", citations);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            return fallback();
        } catch (Exception unavailable) {
            return fallback();
        }
    }

    private static Enrichment fallback() { return new Enrichment("deterministic-fallback", List.of()); }

    private static String question(JsonNode body, AgentWorkflowPolicy.Validated plan) {
        String kind = plan.kind();
        if ("leave".equals(kind)) {
            return body.path("exam").asBoolean(false)
                ? "请检索请假、期末考试缓考、证明材料和审批边界相关的现行规章条款。"
                : "请检索学生请假、事先申请、批准和材料边界相关的现行规章条款。";
        }
        if ("space".equals(kind)) {
            String query = body.path("query").asText("").strip();
            return "请检索校园场馆、教室或办事窗口使用边界相关的制度与目录。用户需求：" + query.substring(0, Math.min(query.length(), 180));
        }
        return "请检索学分绩点、国家奖学金申请年级、排名门槛、突出表现证明和审核边界相关的现行规章条款。";
    }

    private static List<Map<String, Object>> citations(JsonNode sources) {
        if (!sources.isArray()) return List.of();
        var result = new ArrayList<Map<String, Object>>();
        for (JsonNode source : sources) {
            if (!source.isObject()) continue;
            String ref = source.path("ref").asText("").strip();
            String document = clean(source.path("document").asText(""), 120);
            String chunk = clean(source.path("chunk").asText(""), 160);
            String heading = clean(source.path("heading").asText(""), 160);
            String location = clean(source.path("location").asText(""), 120);
            String text = clean(source.path("text").asText(""), 800);
            if (ref.isEmpty() || text.isEmpty()) continue;
            var row = new LinkedHashMap<String, Object>();
            row.put("clauseId", "live-" + ref);
            row.put("heading", heading.isEmpty() ? document : heading);
            row.put("article", location.isEmpty() ? chunk : location);
            row.put("year", 0);
            row.put("text", text);
            result.add(row);
            if (result.size() == 6) break;
        }
        return List.copyOf(result);
    }

    private static String clean(String value, int limit) {
        String text = Objects.toString(value, "").replaceAll("[\\r\\n\\t]+", " ").strip();
        return text.length() <= limit ? text : text.substring(0, limit);
    }

    private static String encode(String value) {
        return URLEncoder.encode(value, StandardCharsets.UTF_8).replace("+", "%20");
    }

    private static String boundedScope(String value) {
        String text = Objects.toString(value, "policy").strip();
        return text.matches("[A-Za-z0-9_-]{1,48}") ? text : "policy";
    }
}
