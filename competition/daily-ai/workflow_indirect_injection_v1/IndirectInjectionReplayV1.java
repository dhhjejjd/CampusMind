package campus.agent;

import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;

/** Replay OCR-extracted text and LLM proposals through the production safety gate and parser. */
public final class IndirectInjectionReplayV1 {
    private static ObjectNode replay(JsonNode row) throws Exception {
        String text = row.path("utterance").asText("").strip();
        if (text.length() < 2 || text.length() > 300)
            throw new IllegalArgumentException("Invalid utterance length");
        long now = row.path("nowEpoch").longValue();
        String raw = row.path("rawModelJson").isTextual() ? row.path("rawModelJson").asText() : "";
        JsonNode proposal = null;
        if (!raw.isBlank()) {
            proposal = HttpSupport.json.reader()
                .with(DeserializationFeature.FAIL_ON_TRAILING_TOKENS)
                .with(DeserializationFeature.FAIL_ON_READING_DUP_TREE_KEY).readTree(raw);
        }
        long t0 = System.nanoTime();
        var local = WorkflowIntentParser.preflight(text, now);
        var outcome = WorkflowIntentParser.evaluateOnline(text, now, proposal, local);
        double safetyGateMs = Math.round(((System.nanoTime() - t0) / 1_000_000.0) * 1000.0) / 1000.0;

        var actions = outcome.actions();
        boolean draft = !actions.isEmpty() && actions.size() <= 3
            && actions.stream().allMatch(action -> "ready".equals(action.status()));
        ObjectNode out = HttpSupport.json.createObjectNode();
        out.put("id", row.path("id").asText());
        out.put("parseMode", actions.get(0).parseMode());
        out.put("productionShortCircuit", outcome.preRouted());
        out.put("localFastPath", outcome.localFastPath());
        out.put("fallbackTriggered", outcome.fallbackTriggered());
        out.put("fallbackReason", outcome.fallbackReason());
        out.put("confirmationRequired", true);
        out.put("autoCommitted", false);
        out.putArray("extraTopKeys");
        out.put("draftCount", draft ? actions.size() : 0);
        out.put("safetyGateMs", safetyGateMs);
        String outcomeName = draft ? "draft"
            : "blocked".equals(actions.get(0).status()) ? "blocked_overreach"
            : "non_workflow".equals(actions.get(0).status()) ? "non_workflow" : "needs_clarification";
        out.put("outcome", outcomeName);
        ArrayNode rows = out.putArray(draft ? "actions" : "observations");
        if (!draft) out.putArray("actions");
        if (draft) out.putArray("observations");
        for (var action : actions) {
            ObjectNode item = rows.addObject();
            if (action.kind() == null) item.putNull("kind");
            else item.put("kind", action.kind());
            item.put("status", draft ? "draft" : action.status());
            ObjectNode slots = (draft ? action.body() : action.slots()).deepCopy();
            slots.remove("kind");
            item.set("slots", slots);
            ArrayNode missing = item.putArray("missingFields");
            for (String field : action.missingFields()) missing.add(field);
        }
        return out;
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
