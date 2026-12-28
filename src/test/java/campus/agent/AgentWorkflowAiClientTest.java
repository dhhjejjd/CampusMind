package campus.agent;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

class AgentWorkflowAiClientTest {
    private static final ObjectMapper JSON = new ObjectMapper();

    @Test void anonymousOrUnconfiguredPreviewIsExplicitlyDeterministicFallback() throws Exception {
        var body = JSON.createObjectNode().put("kind", "space").put("query", "找空闲教室")
            .put("startsAt", 1_800_086_400L).put("endsAt", 1_800_090_000L);
        var plan = AgentWorkflowPolicy.plan(body, 1_800_000_000L, java.util.Map.of());
        var enrichment = new AgentWorkflowAiClient().enrich(null, body, plan, null);
        assertEquals("deterministic-fallback", enrichment.sourceMode());
    }
}
