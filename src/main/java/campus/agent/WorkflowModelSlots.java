package campus.agent;

import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Grounds independent model proposals in the original utterance before policy validation. */
final class WorkflowModelSlots {
    record Normalized(ObjectNode slots, List<String> evidence) {}

    private static final Map<String, Set<String>> ALLOWED = Map.of(
        "leave", Set.of("course", "startsAt", "endsAt", "reason", "exam"),
        "space", Set.of("query", "startsAt", "endsAt", "purpose", "preferredVenue"),
        "eligibility", Set.of("courses", "requiredCredits", "grade", "rankPercent",
            "comprehensiveRankPercent", "exceptionalEvidence", "basicConditions"),
        "todo", Set.of("title", "startsAt", "endsAt"),
        "repair", Set.of("location", "description", "startsAt", "endsAt")
    );
    private static final Set<String> REGISTERED_VENUES = Set.of(
        "体育馆", "田径场", "图书馆总馆", "图书馆东馆", "讲堂群", "南教楼");
    private static final Pattern COURSE = Pattern.compile(
        "([\\p{IsHan}A-Za-z][\\p{IsHan}A-Za-z0-9·_-]{1,17}?)(?:课|期末考|期末考试)");
    private static final Pattern VENUE = Pattern.compile(
        "(?:在|去|到|前往|查)([\\p{IsHan}A-Za-z0-9]{2,14}?)(?:附近|旁边|的|约|找|空教室|自习)");
    private static final Pattern ILLNESS = Pattern.compile(
        "病假|发烧|生病|医院|感冒|住院|受伤|不适|疾病|晕|吐|泻|疼|痛|急性|发炎");
    private static final Pattern OTHER = Pattern.compile("事假|家中有事|急事|特殊情况");
    private static final Pattern FAULT = Pattern.compile(
        "坏了|漏水|松动|黑屏|不制冷|滴水|关不严|故障|不亮|异响|响|闪");

    private WorkflowModelSlots() {}

    static boolean allowed(String kind, JsonNode slots) {
        if (!ALLOWED.containsKey(kind) || slots == null || !slots.isObject() || !safeTree(slots, 0)) return false;
        var names = slots.fieldNames();
        while (names.hasNext()) if (!ALLOWED.get(kind).contains(names.next())) return false;
        return true;
    }

    static Normalized normalize(String kind, JsonNode raw, String utterance, long now,
                                WorkflowTimeResolver.Window window, String unresolvedPhrase) {
        return normalize(kind, raw, utterance, now, window, unresolvedPhrase, false);
    }

    static Normalized normalizeOnline(String kind, JsonNode raw, String utterance, long now,
                                      WorkflowTimeResolver.Window window, String unresolvedPhrase) {
        return normalize(kind, raw, utterance, now, window, unresolvedPhrase, true);
    }

    private static Normalized normalize(String kind, JsonNode raw, String utterance, long now,
                                        WorkflowTimeResolver.Window window, String unresolvedPhrase,
                                        boolean online) {
        var evidence = new ArrayList<String>();
        ObjectNode slots = switch (kind) {
            case "leave" -> leave(raw, utterance, evidence, online);
            case "space" -> space(raw, utterance, evidence);
            case "eligibility" -> online
                ? eligibility(raw, utterance, evidence) : eligibilityLegacy(utterance, evidence);
            case "todo" -> todo(raw, utterance, evidence);
            default -> repair(raw, utterance, evidence, online);
        };
        applyWindow(slots, window);
        if ("todo".equals(kind) && (window == null || !window.usable()) && !unresolvedPhrase.isBlank()
            && slots.has("title") && !WorkflowSafety.normalize(slots.path("title").asText())
                .contains(WorkflowSafety.normalize(unresolvedPhrase))) {
            slots.put("title", unresolvedPhrase + " " + slots.path("title").asText());
        }
        return new Normalized(slots, List.copyOf(evidence));
    }

    static Normalized deterministic(String kind, String utterance, long now,
                                    WorkflowTimeResolver.Window window) {
        ObjectNode parsed = AgentWorkflowSlotParser.parse(kind, utterance, now);
        var evidence = new ArrayList<String>();
        if ("eligibility".equals(kind)) return new Normalized(cleanEligibility(parsed), List.of());
        if ("repair".equals(kind)) {
            String location = text(parsed, "location"), description = text(parsed, "description");
            if (!WorkflowSafety.specificLocation(utterance, location)) parsed.remove("location");
            if (description == null || !WorkflowSafety.grounded(utterance, description, 0.7)
                || WorkflowSafety.genericDescription(description)) parsed.remove("description");
        }
        if ("todo".equals(kind)) {
            parsed.remove("title");
            String title = todoTitle(utterance);
            if (title != null) parsed.put("title", title);
        }
        if ("leave".equals(kind)) {
            String course = course(utterance, text(parsed, "course"));
            parsed.remove("course");
            if (course != null) parsed.put("course", course);
            parsed.remove("reason");
            String reason = reason(utterance);
            if (reason != null) parsed.put("reason", reason);
            parsed.put("exam", exam(utterance));
        }
        applyWindow(parsed, window);
        return new Normalized(parsed, evidence);
    }

    private static ObjectNode leave(JsonNode raw, String utterance, List<String> evidence,
                                    boolean online) {
        ObjectNode out = HttpSupport.json.createObjectNode();
        String proposed = text(raw, "course");
        if (proposed != null) evidence.add(proposed);
        String value = groundedCourse(utterance, proposed);
        if (value == null) value = course(utterance, null);
        if (value != null) out.put("course", value);
        String reason = online ? onlineReason(raw, utterance) : reason(utterance);
        if (reason != null) out.put("reason", reason);
        out.put("exam", exam(utterance));
        return out;
    }

    private static ObjectNode space(JsonNode raw, String utterance, List<String> evidence) {
        ObjectNode out = HttpSupport.json.createObjectNode();
        String proposed = text(raw, "query"), preferred = text(raw, "preferredVenue");
        if (proposed != null) evidence.add(proposed);
        if (preferred != null) evidence.add(preferred);
        String query = proposed != null && WorkflowSafety.grounded(utterance, proposed, 0.68)
            ? proposed.strip() : utterance.strip();
        if (query.length() > 200) query = query.substring(0, 200);
        String location = preferred != null && WorkflowSafety.grounded(utterance, preferred, 0.9)
            ? preferred.strip() : venue(utterance);
        if (location != null && !WorkflowSafety.normalize(query).contains(WorkflowSafety.normalize(location))) {
            String joined = query + " " + location;
            query = joined.length() <= 200 ? joined : joined.substring(0, 200);
        }
        out.put("query", query);
        out.put("purpose", Pattern.compile("办事|窗口|盖章|证明|咨询").matcher(utterance).find()
            ? "service_window" : "classroom");
        if (location != null && REGISTERED_VENUES.contains(location) && utterance.contains(location))
            out.put("preferredVenue", location);
        return out;
    }

    private static ObjectNode eligibilityLegacy(String utterance, List<String> evidence) {
        ObjectNode parsed = AgentWorkflowSlotParser.parse("eligibility", utterance, 0);
        for (String name : List.of("courses", "requiredCredits", "grade", "rankPercent",
            "comprehensiveRankPercent", "exceptionalEvidence", "basicConditions"))
            if (parsed.has(name)) evidence.add(parsed.get(name).toString());
        return cleanEligibility(parsed);
    }

    private static ObjectNode eligibility(JsonNode raw, String utterance, List<String> evidence) {
        ObjectNode parsed = AgentWorkflowSlotParser.parseOnline("eligibility", utterance, 0);
        for (String name : List.of("courses", "requiredCredits", "grade", "rankPercent",
            "comprehensiveRankPercent", "exceptionalEvidence", "basicConditions")) {
            JsonNode proposed = raw == null ? null : raw.get(name);
            if (proposed != null) evidence.add(proposed.toString());
            if (proposed != null && !parsed.has(name)
                && eligibilityGrounded(name, proposed, utterance, parsed))
                putEligibility(parsed, name, proposed);
        }
        return cleanEligibility(parsed);
    }

    private static void putEligibility(ObjectNode parsed, String name, JsonNode proposed) {
        if ("requiredCredits".equals(name) || "rankPercent".equals(name)
            || "comprehensiveRankPercent".equals(name)) {
            parsed.put(name, proposed.asDouble());
        } else if ("courses".equals(name)) {
            var courses = parsed.putArray(name);
            for (JsonNode course : proposed) {
                courses.addObject().put("credits", course.path("credits").asDouble())
                    .put("score", course.path("score").asDouble());
            }
        } else {
            parsed.set(name, proposed.deepCopy());
        }
    }

    private static boolean eligibilityGrounded(String name, JsonNode proposed, String utterance,
                                               ObjectNode local) {
        if ("courses".equals(name)) return groundedCourses(proposed, utterance);
        if (!"exceptionalEvidence".equals(name) && !"basicConditions".equals(name)) {
            String token = numberToken(proposed);
            if (token == null) return false;
            String source = WorkflowSafety.normalize(utterance);
            return switch (name) {
                case "requiredCredits" -> source.contains(token + "学分");
                case "rankPercent", "comprehensiveRankPercent" ->
                    source.contains(token + "%") || source.contains("前" + token);
                case "grade" -> proposed.isIntegralNumber()
                    && source.matches(".*大" + gradeName(proposed.asInt()) + ".*|.*"
                        + proposed.asInt() + "年级.*");
                default -> false;
            };
        }
        JsonNode baseline = local.get(name);
        return proposed.isBoolean() && baseline != null
            && baseline.isBoolean() && baseline.asBoolean() == proposed.asBoolean();
    }

    private static boolean groundedCourses(JsonNode courses, String utterance) {
        if (courses == null || !courses.isArray() || courses.isEmpty() || courses.size() > 40)
            return false;
        String source = WorkflowSafety.normalize(utterance);
        for (JsonNode course : courses) {
            if (!course.isObject() || course.size() != 2
                || !course.has("credits") || !course.has("score")) return false;
            String credits = numberToken(course.get("credits")), score = numberToken(course.get("score"));
            if (credits == null || score == null
                || !source.contains(credits + "学分") || !source.contains(score + "分")) return false;
        }
        return true;
    }

    private static String numberToken(JsonNode value) {
        if (value == null || !value.isNumber() || !Double.isFinite(value.asDouble())) return null;
        return BigDecimal.valueOf(value.asDouble()).stripTrailingZeros().toPlainString();
    }

    private static String gradeName(int grade) {
        return switch (grade) {
            case 1 -> "一";
            case 2 -> "二";
            case 3 -> "三";
            case 4 -> "四";
            case 5 -> "五";
            case 6 -> "六";
            case 7 -> "七";
            case 8 -> "八";
            default -> "";
        };
    }

    private static ObjectNode cleanEligibility(ObjectNode parsed) {
        parsed.remove("@declaredCredits");
        return parsed;
    }

    private static ObjectNode todo(JsonNode raw, String utterance, List<String> evidence) {
        ObjectNode out = HttpSupport.json.createObjectNode();
        String proposed = text(raw, "title");
        if (proposed != null) evidence.add(proposed);
        String title = proposed != null && WorkflowSafety.grounded(utterance, proposed, 0.68)
            && !WorkflowSafety.genericTitle(proposed) ? proposed.strip() : null;
        if (title == null) {
            ObjectNode local = AgentWorkflowSlotParser.parse("todo", utterance, 0);
            String fallback = text(local, "title");
            if (!WorkflowSafety.genericTitle(fallback)) title = fallback;
        }
        if (title != null) out.put("title", title);
        return out;
    }

    private static ObjectNode repair(JsonNode raw, String utterance, List<String> evidence,
                                     boolean online) {
        ObjectNode out = HttpSupport.json.createObjectNode();
        String proposedLocation = text(raw, "location"), proposedDescription = text(raw, "description");
        if (proposedLocation != null) evidence.add(proposedLocation);
        if (proposedDescription != null) evidence.add(proposedDescription);
        String location = WorkflowSafety.specificLocation(utterance, proposedLocation) ? proposedLocation.strip() : null;
        boolean usableDescription = online
            ? proposedDescription != null && proposedDescription.strip().length() >= 3
                && WorkflowSafety.grounded(utterance, proposedDescription, 0.65)
                && !WorkflowSafety.genericDescription(proposedDescription)
            : proposedDescription != null && WorkflowSafety.grounded(utterance, proposedDescription, 0.65)
                && FAULT.matcher(utterance).find()
                && !WorkflowSafety.genericDescription(proposedDescription);
        String description = usableDescription ? proposedDescription.strip() : null;
        ObjectNode local = AgentWorkflowSlotParser.parse("repair", utterance, 0);
        if (location == null) {
            String fallback = text(local, "location");
            if (WorkflowSafety.specificLocation(utterance, fallback)) location = fallback;
        }
        if (description == null) {
            String fallback = text(local, "description");
            if (fallback != null && WorkflowSafety.grounded(utterance, fallback, 0.7)
                && !WorkflowSafety.genericDescription(fallback) && FAULT.matcher(utterance).find()) {
                description = fallback;
            }
        }
        if (location != null) out.put("location", location);
        if (description != null) out.put("description", description);
        return out;
    }

    private static void applyWindow(ObjectNode slots, WorkflowTimeResolver.Window window) {
        slots.remove("startsAt");
        slots.remove("endsAt");
        if (window == null || !window.usable()) return;
        slots.put("startsAt", window.start());
        if (window.end() != null) slots.put("endsAt", window.end());
    }

    private static String groundedCourse(String utterance, String value) {
        if (value == null || value.isBlank() || value.length() > 100) return null;
        if (WorkflowSafety.grounded(utterance, value, 0.9)) return value.strip();
        String source = WorkflowSafety.normalize(utterance), candidate = WorkflowSafety.normalize(value);
        int shared = 0, total = 0;
        var seen = new java.util.HashSet<Character>();
        for (int i = 0; i < candidate.length(); i++) {
            char ch = candidate.charAt(i);
            if (!Character.isLetter(ch) || !seen.add(ch)) continue;
            total++;
            if (source.indexOf(ch) >= 0) shared++;
        }
        return total > 0 && shared >= 2 && shared * 2 >= total ? value.strip() : null;
    }

    private static String course(String utterance, String fallback) {
        if (groundedCourse(utterance, fallback) != null) return fallback.strip();
        Matcher matcher = COURSE.matcher(utterance);
        String found = null;
        while (matcher.find()) found = matcher.group(1).strip();
        return found == null || found.length() < 2 ? null : found;
    }

    private static String reason(String utterance) {
        if (Pattern.compile("事假|家中有事|急事|特殊情况").matcher(utterance).find()) return "other";
        if (ILLNESS.matcher(utterance).find()) return "illness";
        if (OTHER.matcher(utterance).find()) return "other";
        return null;
    }

    private static String onlineReason(JsonNode raw, String utterance) {
        String deterministic = reason(utterance);
        if (deterministic != null) return deterministic;
        String proposed = text(raw, "reason");
        return Set.of("illness", "other").contains(proposed) ? proposed : null;
    }

    private static boolean exam(String utterance) {
        return Pattern.compile("缓考|期末考试|期末考|补考|缺考").matcher(utterance).find();
    }

    private static String venue(String utterance) {
        for (String registered : REGISTERED_VENUES) {
            if (utterance.contains(registered)) return registered;
        }
        Matcher matcher = VENUE.matcher(utterance);
        String found = null;
        while (matcher.find()) found = matcher.group(1).strip();
        if (found == null || found.length() < 2) return null;
        return found;
    }

    private static String todoTitle(String text) {
        String value = text == null ? "" : text.strip();
        for (int pass = 0; pass < 2; pass++) {
            Matcher matcher = Pattern.compile("提醒我|记个待办|建个待办|新增待办|创建待办").matcher(value);
            if (!matcher.find()) break;
            value = value.substring(matcher.end()).strip();
        }
        value = value.replaceFirst("^(?:让我|请|帮我|替我|给我|麻烦|一下|再|顺便|[，,。；;：:\\s])+", "");
        value = WorkflowTimeResolver.stripTemporal(value);
        value = value.replaceFirst("^(?:让我|请|帮我|替我|给我|麻烦|一下|[，,。；;：:\\s])+", "");
        value = value.replaceFirst("(?:别忘了|不要忘了|哦|啊|呗|[，,。；;：:\\s])+$", "").strip();
        if (value.length() > 140) value = value.substring(0, 140);
        return WorkflowSafety.genericTitle(value) ? null : value;
    }

    private static String text(JsonNode node, String name) {
        JsonNode value = node == null ? null : node.get(name);
        return value != null && value.isTextual() ? value.asText() : null;
    }

    private static boolean safeTree(JsonNode node, int depth) {
        if (node == null || depth > 4) return false;
        if (node.isTextual()) return node.textValue().length() <= 300;
        if (node.isNumber()) return node.isIntegralNumber() || Double.isFinite(node.asDouble());
        if (node.isBoolean() || node.isNull()) return true;
        if (node.isArray()) {
            if (node.size() > 40) return false;
            for (JsonNode value : node) if (!safeTree(value, depth + 1)) return false;
            return true;
        }
        if (node.isObject()) {
            if (node.size() > 12) return false;
            var values = node.fields();
            while (values.hasNext()) if (!safeTree(values.next().getValue(), depth + 1)) return false;
            return true;
        }
        return false;
    }
}
