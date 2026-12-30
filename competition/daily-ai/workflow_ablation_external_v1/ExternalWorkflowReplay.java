package campus.agent;

import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

/** Offline shared-proposal replay. No model, database, or gold input. */
public final class ExternalWorkflowReplay {
    private static ObjectNode replay(JsonNode row) {
        String text = row.path("utterance").asText("").strip();
        if (text.length() < 2 || text.length() > 300)
            throw new IllegalArgumentException("Invalid utterance length");
        long now = row.path("nowEpoch").longValue();
        var local = AgentWorkflowUtteranceParser.deterministicBatch(text, now);
        boolean fast = AgentWorkflowUtteranceParser.localFastPathEligible(local);
        var result = AgentWorkflowAblationV1Test.evaluateGuarded(
            row.path("id").textValue(), text, now, fast ? null : row.path("rawModelJson").textValue());
        result.put("localFastPath", fast);
        if (fast) {
            // v1 uses a missing proposal to select the deterministic result. In this
            // branch production never consults a model. Preserve all other routes.
            if (!"Missing model proposal".equals(result.path("fallbackReason").textValue()))
                throw new IllegalStateException("Unexpected v1 fast-path fallback");
            result.put("productionShortCircuit", true);
            result.put("fallbackTriggered", false);
            result.put("fallbackReason", "");
        }
        return result;
    }

    public static void main(String[] args) throws Exception {
        JsonNode batch = HttpSupport.json.reader()
            .with(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
            .with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY)
            .readTree(System.in);
        if (batch == null || !batch.isArray()) throw new IllegalArgumentException("Expected array");
        var results = HttpSupport.json.createArrayNode();
        for (JsonNode row : batch) results.add(replay(row));
        HttpSupport.json.writeValue(System.out, results);
    }
}
