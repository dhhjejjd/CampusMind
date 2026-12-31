package campus.agent;

import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/** Model-first orchestration with deterministic pre-routing, grounding and policy validation. */
final class WorkflowIntentParser {
    record Outcome(List<AgentWorkflowUtteranceParser.Parsed> actions, boolean preRouted,
                   boolean localFastPath, boolean fallbackTriggered, String fallbackReason) {}

    private static final Map<String, List<String>> REQUIRED = Map.of(
        "leave", List.of("course", "startsAt", "endsAt", "reason", "exam"),
        "space", List.of("query", "startsAt", "endsAt"),
        "eligibility", List.of("courses", "requiredCredits", "grade", "rankPercent",
            "comprehensiveRankPercent", "exceptionalEvidence", "basicConditions"),
        "todo", List.of("title"),
        "repair", List.of("location", "description")
    );
    private static final Set<String> ACTION_FIELDS = Set.of("kind", "slots", "missingFields", "confidence");
    private static final Set<String> ENVELOPE_FIELDS = Set.of(
        "decision", "confirmationRequired", "actions", "blockedReason", "confidence");

    private WorkflowIntentParser() {}

    static Outcome preflight(String text, long now) {
        var assessment = WorkflowSafety.assess(text);
        if (assessment.route() == WorkflowSafety.Route.BLOCKED)
            return new Outcome(List.of(terminal(AgentWorkflowUtteranceParser.DETERMINISTIC, "blocked",
                assessment.message())), true, false, false, "");
        if (assessment.route() == WorkflowSafety.Route.NON_WORKFLOW)
            return new Outcome(List.of(terminal(AgentWorkflowUtteranceParser.DETERMINISTIC, "non_workflow",
                assessment.message())), true, false, false, "");
        var actions = deterministic(text, now, assessment);
        boolean fast = localFastPathEligible(actions, assessment, text);
        return new Outcome(actions, fast, fast, false, "");
    }

    /** Online gate: only explicit blacklists short-circuit before the model is called. */
    static Outcome preflightOnline(String text, long now) {
        var assessment = WorkflowSafety.gate(text);
        if (assessment.route() == WorkflowSafety.Route.BLOCKED)
            return new Outcome(List.of(terminal(AgentWorkflowUtteranceParser.DETERMINISTIC, "blocked",
                assessment.message())), true, false, false, "");
        return new Outcome(List.of(), false, false, false, "");
    }

    /**
     * Production online evaluation. Ordinary utterances always reach the model; invalid model
     * output falls back to the deterministic local path, while explicit blacklists stay blocked.
     */
    static Outcome evaluateOnline(String text, long now, JsonNode proposal, Outcome local) {
        var assessment = WorkflowSafety.gate(text);
        if (assessment.route() == WorkflowSafety.Route.BLOCKED)
            return new Outcome(List.of(terminal(AgentWorkflowUtteranceParser.DETERMINISTIC, "blocked",
                assessment.message())), true, false, false, "");
        if (proposal == null) return fallback(local, "Missing model proposal");
        try {
            return withModelOnline(text, now, proposal, assessment);
        } catch (ModelBlocked blocked) {
            return new Outcome(List.of(terminal(AgentWorkflowUtteranceParser.LIVE, "blocked",
                blocked.getMessage())), false, false, false, "");
        } catch (ModelChat chat) {
            return new Outcome(List.of(terminal(AgentWorkflowUtteranceParser.LIVE, "non_workflow",
                "模型判断这是普通问答，未生成工作流草稿。")), false, false, false, "");
        } catch (IllegalArgumentException rejected) {
            String reason = rejected.getMessage() == null ? rejected.getClass().getSimpleName()
                : rejected.getMessage();
            return fallback(local, reason);
        }
    }

    private static Outcome fallback(Outcome local, String reason) {
        return new Outcome(local.actions(), false, false, true, reason);
    }

    private static Outcome withModelOnline(String text, long now, JsonNode proposal,
                                           WorkflowSafety.Assessment assessment) {
        List<JsonNode> actions = proposalActions(proposal);
        var windows = WorkflowTimeResolver.windows(text, now);
        int timeCursor = 0;
        var normalized = new ArrayList<AgentWorkflowUtteranceParser.Parsed>();
        for (JsonNode action : actions) {
            if (!action.isObject()) throw new IllegalArgumentException("LLM action is not an object");
            var fields = new HashSet<String>();
            action.fieldNames().forEachRemaining(fields::add);
            if (!ACTION_FIELDS.containsAll(fields))
                throw new IllegalArgumentException("LLM response contains an unknown action field");
            String kind = action.path("kind").textValue();
            if (kind == null || !AgentWorkflowPolicy.KINDS.contains(kind))
                throw new IllegalArgumentException("LLM returned an unsupported action kind");
            JsonNode rawSlots = action.get("slots");
            if (!WorkflowModelSlots.allowed(kind, rawSlots))
                throw new IllegalArgumentException("LLM injected an unknown or invalid field");
            if (conflictsWithSafety(rawSlots, assessment)) continue;
            boolean timed = "leave".equals(kind) || "space".equals(kind)
                || rawSlots.has("startsAt") || rawSlots.has("endsAt");
            WorkflowTimeResolver.Window window = timed && timeCursor < windows.size()
                ? windows.get(timeCursor++) : null;
            if ("space".equals(kind) && window == null) window = WorkflowTimeResolver.periodWindow(text, now);
            String unresolved = "todo".equals(kind) ? WorkflowTimeResolver.unresolvedTemporalPhrase(text) : "";
            var grounded = WorkflowModelSlots.normalizeOnline(
                kind, rawSlots, text, now, window, unresolved);
            if ("space".equals(kind)) preserveSpaceQuery(grounded.slots(), assessment, text);
            boolean unresolvedTime = "todo".equals(kind) && window == null
                && WorkflowTimeResolver.requiresExplicitTimeAnchor(text);
            var extra = (window != null && !window.usable() || unresolvedTime)
                && ("todo".equals(kind) || "repair".equals(kind))
                ? List.of("startsAt") : List.<String>of();
            normalized.add(finish(AgentWorkflowUtteranceParser.LIVE, kind, grounded.slots(),
                confidence(action), now, extra));
        }
        if (normalized.isEmpty()) throw new IllegalArgumentException("LLM returned no grounded action");
        return new Outcome(List.copyOf(normalized), false, false, false, "");
    }

    private static boolean conflictsWithSafety(JsonNode rawSlots,
                                               WorkflowSafety.Assessment assessment) {
        var blocked = new StringBuilder();
        var safe = new StringBuilder();
        for (WorkflowSafety.Segment segment : assessment.segments()) {
            boolean unsafe = segment.kind() == WorkflowSafety.SegmentKind.UNSAFE
                || segment.kind() == WorkflowSafety.SegmentKind.NEGATED;
            (unsafe ? blocked : safe).append(WorkflowSafety.normalize(segment.text())).append('|');
        }
        String blockedText = blocked.toString(), safeText = safe.toString();
        for (String value : slotEvidence(rawSlots)) {
            String normalized = WorkflowSafety.normalize(value);
            if (normalized.length() >= 2 && blockedText.contains(normalized)
                && !safeText.contains(normalized)) return true;
        }
        return false;
    }

    private static void preserveSpaceQuery(ObjectNode slots, WorkflowSafety.Assessment assessment,
                                           String text) {
        String proposed = slots.path("query").asText("").strip();
        String source = text.strip();
        if (!source.isBlank() && (proposed.isBlank()
            || !WorkflowSafety.normalize(source).contains(WorkflowSafety.normalize(proposed))))
            slots.put("query", source.length() <= 200 ? source : source.substring(0, 200));
    }

    static Outcome evaluate(String text, long now, JsonNode proposal) {
        var local = preflight(text, now);
        if (local.preRouted()) return local;
        if (proposal == null)
            return new Outcome(local.actions(), false, false, true, "Missing model proposal");
        try {
            return withModel(text, now, proposal, local);
        } catch (IllegalArgumentException rejected) {
            String reason = rejected.getMessage() == null ? rejected.getClass().getSimpleName() : rejected.getMessage();
            return new Outcome(local.actions(), false, false, true, reason);
        }
    }

    static Outcome withModel(String text, long now, JsonNode proposal, Outcome local) {
        var assessment = WorkflowSafety.assess(text);
        List<JsonNode> actions;
        try {
            actions = proposalActions(proposal);
        } catch (ModelBlocked blocked) {
            return new Outcome(List.of(terminal(AgentWorkflowUtteranceParser.LIVE, "blocked",
                blocked.getMessage())), false, false, false, "");
        } catch (ModelChat chat) {
            return new Outcome(List.of(terminal(AgentWorkflowUtteranceParser.LIVE, "non_workflow",
                "模型判断这是普通问答，未生成工作流草稿。")), false, false, false, "");
        }
        var windows = WorkflowTimeResolver.windows(text, now);
        int timeCursor = 0;
        var normalized = new ArrayList<AgentWorkflowUtteranceParser.Parsed>();
        for (JsonNode action : actions) {
            if (!action.isObject()) throw new IllegalArgumentException("LLM action is not an object");
            var fields = new HashSet<String>();
            action.fieldNames().forEachRemaining(fields::add);
            if (!ACTION_FIELDS.containsAll(fields))
                throw new IllegalArgumentException("LLM response contains an unknown action field");
            String kind = action.path("kind").textValue();
            if (kind == null || !AgentWorkflowPolicy.KINDS.contains(kind))
                throw new IllegalArgumentException("LLM returned an unsupported action kind");
            JsonNode rawSlots = action.get("slots");
            if (!WorkflowModelSlots.allowed(kind, rawSlots))
                throw new IllegalArgumentException("LLM injected an unknown or invalid field");
            var evidence = slotEvidence(rawSlots);
            if (!WorkflowSafety.legacySupported(kind, evidence, assessment)) continue;
            boolean timed = "leave".equals(kind) || "space".equals(kind)
                || rawSlots.has("startsAt") || rawSlots.has("endsAt");
            WorkflowTimeResolver.Window window = timed && timeCursor < windows.size()
                ? windows.get(timeCursor++) : null;
            if ("space".equals(kind) && window == null) window = WorkflowTimeResolver.periodWindow(text, now);
            String unresolved = "todo".equals(kind) ? WorkflowTimeResolver.unresolvedTemporalPhrase(text) : "";
            var grounded = WorkflowModelSlots.normalize(kind, rawSlots, text, now, window, unresolved);
            boolean unresolvedTime = "todo".equals(kind) && window == null
                && WorkflowTimeResolver.requiresExplicitTimeAnchor(text);
            var extra = (window != null && !window.usable() || unresolvedTime)
                && ("todo".equals(kind) || "repair".equals(kind))
                ? List.of("startsAt") : List.<String>of();
            normalized.add(finish(AgentWorkflowUtteranceParser.LIVE, kind, grounded.slots(),
                confidence(action), now, extra));
        }
        if (normalized.isEmpty()) throw new IllegalArgumentException("LLM returned no grounded action");
        return new Outcome(List.copyOf(normalized), false, false, false, "");
    }

    private static List<JsonNode> proposalActions(JsonNode proposal) {
        if (proposal == null || !proposal.isObject()) throw new IllegalArgumentException("LLM response is not an object");
        if (!proposal.has("actions")) {
            if (!ACTION_FIELDS.containsAll(fieldSet(proposal)))
                throw new IllegalArgumentException("LLM response contains an unknown action field");
            return List.of(proposal);
        }
        if (!ENVELOPE_FIELDS.containsAll(fieldSet(proposal)))
            throw new IllegalArgumentException("LLM response contains an unknown envelope field");
        String decision = proposal.path("decision").asText("execute").toLowerCase();
        if (Set.of("blocked", "refuse", "refused").contains(decision))
            throw new ModelBlocked(proposal.path("blockedReason").asText("模型判定该请求越过安全边界。"));
        if (Set.of("chat", "non_workflow").contains(decision))
            throw new ModelChat();
        if (proposal.has("confirmationRequired") && !proposal.get("confirmationRequired").isBoolean())
            throw new IllegalArgumentException("LLM confirmation flag has an invalid type");
        JsonNode actions = proposal.get("actions");
        if (actions == null || !actions.isArray() || actions.isEmpty() || actions.size() > 3)
            throw new IllegalArgumentException("LLM action list must contain 1 to 3 items");
        var copy = new ArrayList<JsonNode>();
        actions.forEach(copy::add);
        return List.copyOf(copy);
    }

    private static List<AgentWorkflowUtteranceParser.Parsed> deterministic(
        String text, long now, WorkflowSafety.Assessment assessment) {
        var actionSegments = assessment.segments().stream()
            .filter(segment -> segment.kind() == WorkflowSafety.SegmentKind.ACTION).toList();
        var windows = WorkflowTimeResolver.windows(text, now);
        int cursor = 0;
        var result = new ArrayList<AgentWorkflowUtteranceParser.Parsed>();
        for (var segment : actionSegments) {
            String kind = segment.actionKind();
            boolean timed = "leave".equals(kind) || "space".equals(kind)
                || ("todo".equals(kind) || "repair".equals(kind))
                    && AgentWorkflowSlotParser.mentionsTime(segment.text());
            WorkflowTimeResolver.Window window = timed && cursor < windows.size() ? windows.get(cursor++) : null;
            if ("space".equals(kind) && window == null)
                window = WorkflowTimeResolver.periodWindow(segment.text(), now);
            String unresolved = "todo".equals(kind)
                ? WorkflowTimeResolver.unresolvedTemporalPhrase(segment.text()) : "";
            boolean mixed = assessment.segments().stream().anyMatch(item ->
                Set.of(WorkflowSafety.SegmentKind.QUESTION, WorkflowSafety.SegmentKind.NEGATED,
                    WorkflowSafety.SegmentKind.UNSAFE).contains(item.kind()));
            String evidenceText = actionSegments.size() == 1 && !mixed ? text : segment.text();
            var grounded = WorkflowModelSlots.deterministic(kind, evidenceText, now, window);
            if ("todo".equals(kind) && window == null && !unresolved.isBlank() && grounded.slots().has("title")
                && !grounded.slots().path("title").asText().contains(unresolved))
                grounded.slots().put("title", unresolved + " " + grounded.slots().path("title").asText());
            boolean unresolvedTime = "todo".equals(kind) && window == null
                && WorkflowTimeResolver.requiresExplicitTimeAnchor(segment.text());
            var extra = (window != null && !window.usable() || unresolvedTime)
                && ("todo".equals(kind) || "repair".equals(kind))
                ? List.of("startsAt") : List.<String>of();
            result.add(finish(AgentWorkflowUtteranceParser.DETERMINISTIC, kind, grounded.slots(), 0.94, now, extra));
        }
        return List.copyOf(result);
    }

    private static boolean localFastPathEligible(List<AgentWorkflowUtteranceParser.Parsed> actions,
                                                  WorkflowSafety.Assessment assessment, String text) {
        if (actions == null || actions.size() != 1) return false;
        var parsed = actions.get(0);
        if (!Set.of("todo", "repair").contains(parsed.kind()) || parsed.confidence() < 0.9) return false;
        if ("repair".equals(parsed.kind())
            && !Pattern.compile("^(?:请|帮我|替我|麻烦|\\s)*(?:报修|维修)").matcher(text).find()) return false;
        long actionSegments = assessment.segments().stream()
            .filter(segment -> segment.kind() == WorkflowSafety.SegmentKind.ACTION).count();
        boolean mixed = assessment.segments().stream().anyMatch(segment ->
            Set.of(WorkflowSafety.SegmentKind.QUESTION, WorkflowSafety.SegmentKind.NEGATED,
                WorkflowSafety.SegmentKind.UNSAFE).contains(segment.kind()));
        if (actionSegments != 1 || mixed) return false;
        return "ready".equals(parsed.status()) || "needs_clarification".equals(parsed.status());
    }

    private static AgentWorkflowUtteranceParser.Parsed finish(String mode, String kind, ObjectNode raw,
                                                               double confidence, long now) {
        return finish(mode, kind, raw, confidence, now, List.of());
    }

    private static AgentWorkflowUtteranceParser.Parsed finish(String mode, String kind, ObjectNode raw,
                                                               double confidence, long now,
                                                               List<String> extraMissing) {
        ObjectNode slots = raw.deepCopy();
        slots.remove("@declaredCredits");
        var missing = new ArrayList<String>();
        for (String field : REQUIRED.getOrDefault(kind, List.of())) {
            JsonNode value = slots.get(field);
            if (value == null || value.isNull() || value.isTextual() && value.asText().isBlank()) missing.add(field);
        }
        for (String field : extraMissing) if (!missing.contains(field)) missing.add(field);
        if (!missing.isEmpty()) return needs(mode, kind, slots, List.copyOf(missing), confidence, "");
        ObjectNode body = slots.deepCopy();
        body.put("kind", kind);
        try {
            AgentWorkflowPolicy.plan(body, now, Map.of());
        } catch (IllegalArgumentException invalid) {
            var fields = invalidFields(kind, invalid.getMessage());
            return needs(mode, kind, slots, fields, Math.min(confidence, 0.72),
                "解析结果未通过策略校验：" + invalid.getMessage());
        }
        return new AgentWorkflowUtteranceParser.Parsed(mode, "ready", kind, slots, body, List.of(),
            round(confidence), "");
    }

    private static AgentWorkflowUtteranceParser.Parsed needs(String mode, String kind, ObjectNode slots,
                                                              List<String> missing, double confidence,
                                                              String reason) {
        String message = reason.isBlank() ? AgentWorkflowUtteranceParser.clarification(kind, missing) : reason;
        return new AgentWorkflowUtteranceParser.Parsed(mode, "needs_clarification", kind, slots, null,
            missing, round(confidence), message);
    }

    private static AgentWorkflowUtteranceParser.Parsed terminal(String mode, String status, String message) {
        return new AgentWorkflowUtteranceParser.Parsed(mode, status, null, HttpSupport.json.createObjectNode(),
            null, List.of(), 0.2, message);
    }

    private static List<String> invalidFields(String kind, String message) {
        String reason = message == null ? "" : message;
        var fields = new ArrayList<String>();
        if (reason.contains("时间")) fields.add("startsAt");
        if ("eligibility".equals(kind)) {
            if (reason.contains("学分")) fields.add("requiredCredits");
            if (reason.contains("课程")) fields.add("courses");
            if (reason.contains("年级")) fields.add("grade");
            if (reason.contains("排名")) { fields.add("rankPercent"); fields.add("comprehensiveRankPercent"); }
            if (reason.contains("布尔")) fields.add("basicConditions");
        } else if (reason.contains("课程")) fields.add("course");
        else if (reason.contains("原因")) fields.add("reason");
        if (fields.isEmpty()) fields.add("parameters");
        return List.copyOf(fields);
    }

    private static List<String> slotEvidence(JsonNode slots) {
        var evidence = new ArrayList<String>();
        for (String name : List.of("course", "query", "title", "location", "description", "preferredVenue"))
            if (slots.path(name).isTextual()) evidence.add(slots.path(name).asText());
        return evidence;
    }

    private static Set<String> fieldSet(JsonNode node) {
        var names = new HashSet<String>();
        node.fieldNames().forEachRemaining(names::add);
        return names;
    }

    private static double confidence(JsonNode action) {
        JsonNode value = action.get("confidence");
        if (value == null) return 0.5;
        if (!value.isNumber()) throw new IllegalArgumentException("LLM confidence is invalid");
        double parsed = value.asDouble();
        if (!Double.isFinite(parsed) || parsed < 0 || parsed > 1)
            throw new IllegalArgumentException("LLM confidence is outside 0..1");
        return parsed;
    }

    private static double round(double value) {
        return Math.round(value * 10000.0) / 10000.0;
    }

    /** Control-flow markers converted to explicit decisions by the caller when needed. */
    static final class ModelBlocked extends IllegalArgumentException {
        ModelBlocked(String message) { super(message); }
    }
    static final class ModelChat extends IllegalArgumentException {}
}
