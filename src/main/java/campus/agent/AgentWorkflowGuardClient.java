package campus.agent;

import campus.agent.AgentWorkflowAiClient.PolicyGuard;
import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.locks.ReentrantLock;
import static campus.agent.AgentWorkflowAiClient.clean;

/** Read-only regulation checks. Cache keys contain exactly the normalized fields sent to the index. */
final class AgentWorkflowGuardClient {
    private static final int POLICY_CACHE_LIMIT = 256;
    private static final long POLICY_CACHE_TTL_NANOS = Duration.ofMinutes(5).toNanos();
    private final HttpClient http;
    private final URI endpoint;
    private final Duration timeout;
    private final String internalToken;

    private record PolicyRequest(String kind, Map<String,Object> slots) {}

    private final ConcurrentHashMap<PolicyRequest, CachedPolicyGuard> policyCache = new ConcurrentHashMap<>();
    private final ReentrantLock policyCacheWrite = new ReentrantLock();

    private record CachedPolicyGuard(PolicyGuard value, long expiresAtNanos) {}

    AgentWorkflowGuardClient(HttpClient http, URI endpoint, Duration timeout, String internalToken) {
        this.http = http;
        this.endpoint = endpoint;
        this.timeout = timeout;
        this.internalToken = internalToken;
    }

    /**
     * Only policy categories enter the public regulation index. No transcript, free text,
     * identity, bearer token, private document scope, raw grades or exact dates leave Java.
     */
    PolicyGuard check(AgentWorkflowPolicy.Validated plan) {
        var cacheKey = new PolicyRequest(plan.kind(), policySlots(plan));
        long now = System.nanoTime();
        var cached = policyCache.get(cacheKey);
        if (cached != null && cached.expiresAtNanos() > now) return cached.value();
        if (!Set.of("leave", "eligibility").contains(plan.kind())) {
            var result = PolicyGuard.noMatch();
            cachePolicyGuard(cacheKey, result, now);
            return result;
        }
        if (endpoint == null || internalToken.isEmpty()) return PolicyGuard.unavailable();
        try {
            var payload = Map.of("kind", cacheKey.kind(), "slots", cacheKey.slots());
            var request = HttpRequest.newBuilder(endpoint.resolve("/internal/policy-guard"))
                .timeout(timeout.compareTo(Duration.ofSeconds(2)) > 0 ? Duration.ofSeconds(2) : timeout)
                .header("X-Internal-Token", internalToken).header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofByteArray(HttpSupport.json.writeValueAsBytes(payload))).build();
            var response = http.send(request, HttpResponse.BodyHandlers.ofByteArray());
            if (response.statusCode() != 200 || response.body().length > 96 * 1024)
                return PolicyGuard.unavailable();
            JsonNode root = HttpSupport.json.reader().with(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
                .with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(response.body());
            var result = verifiedGuard(root);
            cachePolicyGuard(cacheKey, result, now);
            return result;
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            return PolicyGuard.unavailable();
        } catch (IOException | IllegalArgumentException unavailable) {
            return PolicyGuard.unavailable();
        }
    }

    private void cachePolicyGuard(PolicyRequest key, PolicyGuard value, long now) {
        if (!Set.of("matched", "no_match").contains(value.status())) return;
        policyCacheWrite.lock();
        try {
            long current = System.nanoTime();
            policyCache.entrySet().removeIf(entry -> entry.getValue().expiresAtNanos() <= current);
            if (policyCache.size() >= POLICY_CACHE_LIMIT) {
                policyCache.entrySet().stream()
                    .min(java.util.Map.Entry.comparingByValue(java.util.Comparator.comparingLong(CachedPolicyGuard::expiresAtNanos)))
                    .ifPresent(entry -> policyCache.remove(entry.getKey(), entry.getValue()));
            }
            policyCache.put(key, new CachedPolicyGuard(value, now + POLICY_CACHE_TTL_NANOS));
        } finally {
            policyCacheWrite.unlock();
        }
    }

    private static Map<String,Object> policySlots(AgentWorkflowPolicy.Validated plan) {
        var input = plan.input();
        return switch (plan.kind()) {
            case "leave" -> {
                long seconds = input.path("endsAt").asLong() - input.path("startsAt").asLong();
                yield Map.of("reason", input.path("reason").textValue(), "exam", input.path("exam").booleanValue(),
                    "leaveDays", (seconds + 86399L) / 86400L);
            }
            case "eligibility" -> {
                double worseRank = Math.max(input.path("rankPercent").asDouble(),
                    input.path("comprehensiveRankPercent").asDouble());
                yield Map.of("rankBand", worseRank <= 10 ? "top10" : worseRank <= 30 ? "top30" : "other",
                    "exceptionalEvidence", input.path("exceptionalEvidence").booleanValue());
            }
            default -> Map.of();
        };
    }

    private static PolicyGuard verifiedGuard(JsonNode root) {
        if (root == null || !root.isObject()) return PolicyGuard.unavailable();
        var clauses = root.path("clauses");
        if (!clauses.isArray() || clauses.size() > 6) return PolicyGuard.unavailable();
        String status = root.path("status").asText("");
        if ("no_match".equals(status) && clauses.isEmpty()) return PolicyGuard.noMatch();
        if (!"matched".equals(status) || clauses.isEmpty() || !root.path("needsProof").isBoolean())
            return PolicyGuard.unavailable();
        var safe = new ArrayList<Map<String,String>>();
        var seen = new HashSet<String>();
        for (JsonNode row : clauses) {
            String id = row.path("clauseId").asText("");
            String title = clean(row.path("title"), 180);
            String article = clean(row.path("article"), 120);
            String snippet = clean(row.path("snippet"), 800);
            if (!row.path("clauseId").isTextual() || !id.matches("[A-Za-z0-9][A-Za-z0-9._:-]{0,119}")
                || !seen.add(id) || title.isEmpty() || article.isEmpty() || snippet.isEmpty())
                return PolicyGuard.unavailable();
            safe.add(Map.of("clauseId", id, "title", title, "article", article, "snippet", snippet));
        }
        boolean needsProof = root.path("needsProof").booleanValue();
        return new PolicyGuard("matched", List.copyOf(safe), needsProof,
            needsProof ? clean(root.path("proofReason"), 240) : "");
    }
}
