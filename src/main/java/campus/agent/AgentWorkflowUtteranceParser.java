package campus.agent;

import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Converts a bounded Chinese utterance into workflow slots without trusting a model as an
 * authority. Complete slots always pass through AgentWorkflowPolicy before they can be used.
 */
final class AgentWorkflowUtteranceParser {
    static final String LIVE = "live-llm";
    static final String DETERMINISTIC = "deterministic-parser";
    private static final ZoneId CAMPUS_ZONE = ZoneId.of("Asia/Shanghai");
    private static final Map<String, List<String>> REQUIRED = Map.of(
        "leave", List.of("course", "startsAt", "endsAt", "reason", "exam"),
        "space", List.of("query", "startsAt", "endsAt"),
        "eligibility", List.of("courses", "requiredCredits", "grade", "rankPercent",
            "comprehensiveRankPercent", "exceptionalEvidence", "basicConditions")
    );
    private static final Map<String, Set<String>> ALLOWED = Map.of(
        "leave", Set.of("course", "startsAt", "endsAt", "reason", "exam"),
        "space", Set.of("query", "startsAt", "endsAt", "purpose", "preferredVenue"),
        "eligibility", Set.of("courses", "requiredCredits", "grade", "rankPercent",
            "comprehensiveRankPercent", "exceptionalEvidence", "basicConditions")
    );
    private static final Set<String> ALL_FIELDS = Set.of(
        "course", "startsAt", "endsAt", "reason", "exam", "query", "purpose", "preferredVenue",
        "courses", "requiredCredits", "grade", "rankPercent", "comprehensiveRankPercent",
        "exceptionalEvidence", "basicConditions"
    );
    private static final List<String> VENUES = List.of(
        "图书馆东馆", "图书馆总馆", "体育馆", "田径场", "讲堂群", "南教楼"
    );
    private static final Pattern DATE_ISO = Pattern.compile("(?<!\\d)(20\\d{2})-(\\d{1,2})-(\\d{1,2})(?!\\d)");
    private static final Pattern DATE_MONTH = Pattern.compile("(?<!\\d)(\\d{1,2})月(\\d{1,2})[日号]?");
    private static final Pattern CLOCK_RANGE = Pattern.compile(
        "(?<!-)(?<h1>\\d{1,2}(?::\\d{1,2})?|[零〇一二两三四五六七八九十]{1,3})"
            + "\\s*(?:点半|点|时)?(?:\\s*(?<m1>半|\\d{1,2})\\s*分?)?"
            + "\\s*(?:到|至|~|～|—|-)\\s*"
            + "(?<h2>\\d{1,2}(?::\\d{1,2})?|[零〇一二两三四五六七八九十]{1,3})"
            + "\\s*(?:点半|点|时)?(?:\\s*(?<m2>半|\\d{1,2})\\s*分?)?");
    private static final Pattern CLOCK_SINGLE = Pattern.compile(
        "(?<h>\\d{1,2}(?::\\d{1,2})?|[零〇一二两三四五六七八九十]{1,3})"
            + "\\s*(?:点半|点|时)(?:\\s*(?<m>半|\\d{1,2})\\s*分?)?");
    private static final Pattern COURSE_PAIR = Pattern.compile(
        "(?:^|[（(，,、；;])\\s*[\\p{IsHan}A-Za-z][\\p{IsHan}A-Za-z0-9·_-]{0,15}"
            + "\\s*(\\d+(?:\\.\\d+)?)\\s*学分\\s*(?:成绩)?\\s*(\\d+(?:\\.\\d+)?)\\s*分");
    private static final Pattern COURSE_PAIR_REVERSED = Pattern.compile(
        "(?:^|[（(，,、；;])\\s*[\\p{IsHan}A-Za-z][\\p{IsHan}A-Za-z0-9·_-]{0,15}"
            + "\\s*(\\d+(?:\\.\\d+)?)\\s*分\\s*(?:成绩)?\\s*(\\d+(?:\\.\\d+)?)\\s*学分");
    private static final Pattern REQUIRED_CREDITS = Pattern.compile(
        "(?:培养方案(?:要求|规定)?|要求|应修|需修|至少修满)\\s*(?:为|是|满)?\\s*"
            + "(\\d+(?:\\.\\d+)?)\\s*学分");
    private static final Pattern DECLARED_CREDITS = Pattern.compile(
        "(?:已修|修了|完成|共修)\\s*(\\d+(?:\\.\\d+)?)\\s*学分");
    private static final Pattern RANK = Pattern.compile(
        "(?:专业|学习|学业|成绩)?排名\\s*(?:为|是)?\\s*(\\d+(?:\\.\\d+)?)\\s*[%％]");
    private static final Pattern COMPREHENSIVE_RANK = Pattern.compile(
        "(?:综测|综合考评|综合素质)(?:成绩)?(?:排名)?\\s*(?:为|是)?\\s*(\\d+(?:\\.\\d+)?)\\s*[%％]");
    private static final Pattern GRADE = Pattern.compile(
        "(?:大([一二三四])|(\\d)\\s*年级|本科\\s*(\\d)\\s*年级)");

    private AgentWorkflowUtteranceParser() {}

    record Parsed(String parseMode, String status, String kind, ObjectNode slots, ObjectNode body,
                  List<String> missingFields, double confidence, String clarification) {}

    static Parsed deterministic(String utterance, long now) {
        String text = utterance == null ? "" : utterance.strip();
        String kind = kind(text);
        if (kind == null) return needs(DETERMINISTIC, null, HttpSupport.json.createObjectNode(),
            List.of("kind"), 0.4, "请说明要办理请假/缓考、空间路线还是学业资助资格。");
        ObjectNode slots = switch (kind) {
            case "leave" -> parseLeave(text, now);
            case "space" -> parseSpace(text, now, true);
            default -> parseEligibility(text);
        };
        return finish(DETERMINISTIC, kind, slots, List.of(), 0.94, "", now);
    }

    static Parsed normalizeLive(JsonNode root, long now, String utterance) {
        if (root == null || !root.isObject()) throw new IllegalArgumentException("LLM response is not an object");
        var names = new HashSet<String>();
        root.fieldNames().forEachRemaining(names::add);
        if (!Set.of("kind", "slots", "missingFields", "confidence").containsAll(names))
            throw new IllegalArgumentException("LLM response contains an unknown top-level field");
        JsonNode kindNode = root.get("kind");
        String kind = null;
        if (kindNode != null && kindNode.isTextual()) kind = kindNode.asText().strip();
        if (kind != null && !AgentWorkflowPolicy.KINDS.contains(kind)) kind = null;
        JsonNode slotsNode = root.get("slots");
        if (slotsNode == null || !slotsNode.isObject() || slotsNode.size() > 20)
            throw new IllegalArgumentException("LLM slots must be a bounded object");
        if (kind == null) return needs(LIVE, null, HttpSupport.json.createObjectNode(),
            List.of("kind"), confidence(root), "请说明要办理的事务类型。");
        var fields = slotsNode.fieldNames();
        while (fields.hasNext()) {
            if (!safeTree(slotsNode.get(fields.next()), 0)) throw new IllegalArgumentException("unsafe LLM slot value");
        }
        ObjectNode slots = slotsNode.deepCopy();
        groundModelSlots(kind, slots, utterance == null ? "" : utterance);
        // Unknown fields stay in the body so AgentWorkflowPolicy performs the authoritative rejection.
        List<String> missing = missing(kind, slots);
        JsonNode declaredMissing = root.get("missingFields");
        if (declaredMissing != null) {
            if (!declaredMissing.isArray() || declaredMissing.size() > 20)
                throw new IllegalArgumentException("LLM missingFields must be an array");
            for (JsonNode value : declaredMissing) {
                if (!value.isTextual() || !ALL_FIELDS.contains(value.asText())
                    || !required(kind).contains(value.asText()))
                    throw new IllegalArgumentException("LLM missingFields contains an unknown field");
                if (!missing.contains(value.asText())) missing = new ArrayList<>(missing);
                if (!missing.contains(value.asText())) missing.add(value.asText());
            }
        }
        double confidence = confidence(root);
        if (!missing.isEmpty()) {
            if (!allowedOnly(kind, slots)) throw new IllegalArgumentException("LLM injected an unknown field");
            return needs(LIVE, kind, slots, List.copyOf(missing), confidence, clarification(kind, missing));
        }
        ObjectNode body = body(kind, slots);
        AgentWorkflowPolicy.plan(body, now, Map.of());
        return ready(LIVE, kind, slots, body, confidence);
    }

    static Parsed fallback(String utterance, long now) {
        return deterministic(utterance, now);
    }

    static String clarification(String kind, List<String> missing) {
        if (missing.isEmpty()) return "";
        Map<String, String> labels = Map.ofEntries(
            Map.entry("kind", "办理类型"), Map.entry("course", "课程名称"),
            Map.entry("startsAt", "开始时间"), Map.entry("endsAt", "结束时间"),
            Map.entry("reason", "请假原因"), Map.entry("exam", "是否期末考试缓考"),
            Map.entry("query", "具体空间需求"), Map.entry("courses", "课程学分与成绩"),
            Map.entry("requiredCredits", "培养方案要求学分"), Map.entry("grade", "当前年级"),
            Map.entry("rankPercent", "学习成绩排名百分比"),
            Map.entry("comprehensiveRankPercent", "综合考评排名百分比"),
            Map.entry("exceptionalEvidence", "是否具备可审核的突出表现证明"),
            Map.entry("basicConditions", "是否满足基本条件")
        );
        var text = new ArrayList<String>();
        for (String field : missing) text.add(labels.getOrDefault(field, field));
        return "还需要补充：" + String.join("、", text) + "。";
    }

    static List<String> required(String kind) {
        return REQUIRED.getOrDefault(kind, List.of());
    }

    private static String kind(String text) {
        if (Pattern.compile("请假|病假|事假|缓考|缺考").matcher(text).find()) return "leave";
        if (Pattern.compile("奖学金|国奖|资助|助学金|学业资格|绩点|综测|排名").matcher(text).find())
            return "eligibility";
        if (Pattern.compile("空闲教室|教室|自习|办事窗口|窗口|盖章|3D|路线|校园地图|体育馆|田径场|图书馆|讲堂群|南教楼",
            Pattern.CASE_INSENSITIVE).matcher(text).find()) return "space";
        return null;
    }

    private static ObjectNode parseLeave(String text, long now) {
        ObjectNode slots = HttpSupport.json.createObjectNode();
        String cleaned = stripDateTime(text);
        Matcher course = Pattern.compile("([\\p{IsHan}A-Za-z0-9·_-]{2,16})课").matcher(cleaned);
        if (course.find()) slots.put("course", course.group(1).strip());
        if (Pattern.compile("发烧|生病|病假|医院|感冒|住院|受伤|不适|疾病").matcher(text).find())
            slots.put("reason", "illness");
        else if (Pattern.compile("事假|家中有事|急事|特殊情况").matcher(text).find()) slots.put("reason", "other");
        slots.put("exam", Pattern.compile("缓考|期末考试|期末考").matcher(text).find());
        putWindow(slots, text, now, false);
        return slots;
    }

    private static ObjectNode parseSpace(String text, long now, boolean query) {
        ObjectNode slots = HttpSupport.json.createObjectNode();
        if (query) slots.put("query", text.length() <= 200 ? text : text.substring(0, 200));
        slots.put("purpose", Pattern.compile("办事|窗口|盖章|证明|咨询").matcher(text).find()
            ? "service_window" : "classroom");
        for (String venue : VENUES) if (text.contains(venue)) { slots.put("preferredVenue", venue); break; }
        putWindow(slots, text, now, true);
        return slots;
    }

    private static ObjectNode parseEligibility(String text) {
        ObjectNode slots = HttpSupport.json.createObjectNode();
        ArrayNode courses = slots.putArray("courses");
        Matcher pair = COURSE_PAIR.matcher(text);
        while (pair.find() && courses.size() < 40)
            courses.addObject().put("credits", number(pair.group(1))).put("score", number(pair.group(2)));
        if (courses.isEmpty()) {
            Matcher reversed = COURSE_PAIR_REVERSED.matcher(text);
            while (reversed.find() && courses.size() < 40)
                courses.addObject().put("credits", number(reversed.group(2))).put("score", number(reversed.group(1)));
        }
        if (courses.isEmpty()) slots.remove("courses");
        Matcher credits = REQUIRED_CREDITS.matcher(text);
        if (credits.find()) slots.put("requiredCredits", number(credits.group(1)));
        Matcher declared = DECLARED_CREDITS.matcher(text);
        Matcher grade = GRADE.matcher(text);
        if (grade.find()) slots.put("grade", chineseGrade(grade.group(1), grade.group(2), grade.group(3)));
        Matcher rank = RANK.matcher(text);
        if (rank.find()) slots.put("rankPercent", number(rank.group(1)));
        Matcher combined = COMPREHENSIVE_RANK.matcher(text);
        if (combined.find()) slots.put("comprehensiveRankPercent", number(combined.group(1)));
        if (Pattern.compile("具备|已有|有.{0,8}(?:证明|材料).{0,8}突出表现|突出表现.{0,8}(?:证明|材料)").matcher(text).find())
            slots.put("exceptionalEvidence", true);
        else if (Pattern.compile("没有|无|不具备.{0,6}突出表现").matcher(text).find())
            slots.put("exceptionalEvidence", false);
        if (Pattern.compile("品行端正|遵纪守法|符合基本条件|满足基本条件").matcher(text).find())
            slots.put("basicConditions", true);
        else if (Pattern.compile("不符合基本条件|不满足基本条件").matcher(text).find())
            slots.put("basicConditions", false);
        // A claimed credit total is not silently substituted for either the course list or its requirement.
        if (declared.find()) {
            Matcher requirement = REQUIRED_CREDITS.matcher(text);
            if (!requirement.find()) slots.put("@declaredCredits", number(declared.group(1)));
        }
        return slots;
    }

    private static void putWindow(ObjectNode slots, String text, long now, boolean wholePeriod) {
        LocalDate date = date(text, now);
        if (date == null) return;
        int period = period(text);
        Matcher range = CLOCK_RANGE.matcher(text);
        if (range.find()) {
            int h1 = hour(range.group("h1")), h2 = hour(range.group("h2"));
            int m1 = minute(range.group("m1")), m2 = minute(range.group("m2"));
            if (h1 < 0 || h2 < 0) return;
            h1 = applyPeriod(h1, period);
            h2 = applyPeriod(h2, period);
            LocalDateTime start = date.atTime(h1, m1), end = date.atTime(h2, m2);
            if (!end.isAfter(start) && period > 0 && h2 <= 11) end = end.plusHours(12);
            putEpoch(slots, start, end, now);
            return;
        }
        if (wholePeriod && period > 0) {
            int startHour = switch (period) {
                case 1 -> 8;
                case 2 -> 12;
                case 3 -> 14;
                default -> 19;
            };
            int endHour = switch (period) {
                case 1 -> 12;
                case 2 -> 14;
                case 3 -> 18;
                default -> 22;
            };
            putEpoch(slots, date.atTime(startHour, 0), date.atTime(endHour, 0), now);
            return;
        }
        Matcher single = CLOCK_SINGLE.matcher(text);
        if (single.find()) {
            int h = hour(single.group("h"));
            if (h < 0) return;
            h = applyPeriod(h, period);
            LocalDateTime start = date.atTime(h, minute(single.group("m")));
            putEpoch(slots, start, null, now);
        }
    }

    private static void putEpoch(ObjectNode slots, LocalDateTime start, LocalDateTime end, long now) {
        long a = start.atZone(CAMPUS_ZONE).toEpochSecond();
        if (a <= now || a > now + 366 * 86400L) return;
        slots.put("startsAt", a);
        if (end != null) {
            long b = end.atZone(CAMPUS_ZONE).toEpochSecond();
            if (b > a && b - a <= 7 * 86400L) slots.put("endsAt", b);
        }
    }

    private static LocalDate date(String text, long now) {
        LocalDate today = Instant.ofEpochSecond(now).atZone(CAMPUS_ZONE).toLocalDate();
        Matcher iso = DATE_ISO.matcher(text);
        if (iso.find()) try {
            return LocalDate.of(Integer.parseInt(iso.group(1)), Integer.parseInt(iso.group(2)),
                Integer.parseInt(iso.group(3)));
        } catch (RuntimeException invalid) { return null; }
        Matcher month = DATE_MONTH.matcher(text);
        if (month.find()) try {
            LocalDate value = LocalDate.of(today.getYear(), Integer.parseInt(month.group(1)),
                Integer.parseInt(month.group(2)));
            if (value.isBefore(today)) value = value.plusYears(1);
            return value;
        } catch (RuntimeException invalid) { return null; }
        if (text.contains("大后天")) return today.plusDays(3);
        if (text.contains("后天")) return today.plusDays(2);
        if (text.contains("明天") || text.contains("明早") || text.contains("明晚")) return today.plusDays(1);
        if (text.contains("今天") || text.contains("今晚") || text.contains("今早")) return today;
        return null;
    }

    /** 1=morning, 2=noon, 3=afternoon, 4=evening, 0=unspecified. */
    private static int period(String text) {
        if (Pattern.compile("上午|早上|清晨|明早|今早").matcher(text).find()) return 1;
        if (text.contains("中午")) return 2;
        if (Pattern.compile("下午|傍晚").matcher(text).find()) return 3;
        if (Pattern.compile("晚上|明晚|今晚|夜里").matcher(text).find()) return 4;
        return 0;
    }

    private static int applyPeriod(int hour, int period) {
        if (hour > 23) return -1;
        if (period == 3 && hour < 12) return hour + 12;
        if (period == 4 && hour < 12) return hour + 12;
        return hour;
    }

    private static int hour(String raw) {
        if (raw == null) return -1;
        if (raw.contains(":")) {
            String[] parts = raw.split(":", 2);
            int h = integer(parts[0], 0, 23);
            return h < 0 ? -1 : h;
        }
        if (raw.matches("\\d{1,2}")) return integer(raw, 0, 23);
        return chineseNumber(raw);
    }

    private static int minute(String raw) {
        if (raw == null || raw.isBlank()) return 0;
        if ("半".equals(raw)) return 30;
        return integer(raw, 0, 59);
    }

    private static int chineseNumber(String raw) {
        int value = 0, current = 0;
        for (char ch : raw.toCharArray()) {
            int digit = switch (ch) {
                case '零', '〇' -> 0;
                case '一' -> 1;
                case '二', '两' -> 2;
                case '三' -> 3;
                case '四' -> 4;
                case '五' -> 5;
                case '六' -> 6;
                case '七' -> 7;
                case '八' -> 8;
                case '九' -> 9;
                case '十' -> 10;
                default -> -1;
            };
            if (digit < 0) return -1;
            if (digit == 10) {
                value += (current == 0 ? 1 : current) * 10;
                current = 0;
            } else current = digit;
        }
        return value + current;
    }

    private static String stripDateTime(String text) {
        String cleaned = DATE_ISO.matcher(text).replaceAll(" ");
        cleaned = DATE_MONTH.matcher(cleaned).replaceAll(" ");
        cleaned = cleaned.replaceAll("大后天|后天|明天|今天|明早|今早|明晚|今晚|上午|下午|中午|晚上|清晨|傍晚|夜里", " ");
        cleaned = CLOCK_RANGE.matcher(cleaned).replaceAll(" ");
        cleaned = CLOCK_SINGLE.matcher(cleaned).replaceAll(" ");
        return cleaned;
    }

    private static Integer grade(String value) {
        if (value == null || value.isBlank()) return null;
        return switch (value) {
            case "一" -> 1;
            case "二" -> 2;
            case "三" -> 3;
            case "四" -> 4;
            default -> null;
        };
    }

    private static Integer chineseGrade(String chinese, String first, String second) {
        Integer value = grade(chinese);
        if (value != null) return value;
        String digits = first != null ? first : second;
        return digits == null ? null : integer(digits, 1, 8);
    }

    private static double number(String raw) {
        try { return Double.parseDouble(raw); }
        catch (NumberFormatException invalid) { return Double.NaN; }
    }

    private static int integer(String raw, int min, int max) {
        try {
            int value = Integer.parseInt(raw);
            return value >= min && value <= max ? value : -1;
        } catch (NumberFormatException invalid) { return -1; }
    }

    private static Parsed finish(String mode, String kind, ObjectNode rawSlots, List<String> extraMissing,
                                 double confidence, String clarification, long now) {
        ObjectNode slots = rawSlots.deepCopy();
        Integer declared = slots.has("@declaredCredits") && slots.get("@declaredCredits").isNumber()
            ? slots.remove("@declaredCredits").asInt() : null;
        List<String> missing = missing(kind, slots);
        for (String field : extraMissing) if (!missing.contains(field)) {
            missing = new ArrayList<>(missing);
            missing.add(field);
        }
        if (!missing.isEmpty()) {
            String reason = clarification;
            if (reason.isBlank()) reason = AgentWorkflowUtteranceParser.clarification(kind, missing);
            if (declared != null && missing.contains("requiredCredits"))
                reason += " 已识别到自述已完成 " + declared + " 学分，但该数字不能代替课程明细或培养方案要求。";
            return needs(mode, kind, slots, List.copyOf(missing), confidence, reason);
        }
        ObjectNode body = body(kind, slots);
        try {
            AgentWorkflowPolicy.plan(body, now, Map.of());
        } catch (IllegalArgumentException invalid) {
            List<String> fields = invalidFields(kind, invalid.getMessage());
            String reason = "解析结果未通过策略校验：" + invalid.getMessage();
            if (declared != null && kind.equals("eligibility"))
                reason += " 已识别到自述已完成 " + declared + " 学分，请同时核对课程明细和培养方案要求。";
            return needs(mode, kind, slots, fields, Math.min(confidence, 0.72), reason);
        }
        return ready(mode, kind, slots, body, confidence);
    }

    private static List<String> invalidFields(String kind, String message) {
        String reason = message == null ? "" : message;
        var fields = new ArrayList<String>();
        if (reason.contains("时间")) fields.add("startsAt");
        if (kind.equals("eligibility")) {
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

    private static Parsed ready(String mode, String kind, ObjectNode slots, ObjectNode body, double confidence) {
        return new Parsed(mode, "ready", kind, slots, body, List.of(), confidence, "");
    }

    private static Parsed needs(String mode, String kind, ObjectNode slots, List<String> missing,
                                double confidence, String clarification) {
        return new Parsed(mode, "needs_clarification", kind, slots, null, missing, confidence, clarification);
    }

    private static ObjectNode body(String kind, ObjectNode slots) {
        ObjectNode body = slots.deepCopy();
        body.put("kind", kind);
        return body;
    }

    private static List<String> missing(String kind, ObjectNode slots) {
        var result = new ArrayList<String>();
        for (String field : required(kind)) {
            JsonNode value = slots.get(field);
            if (value == null || value.isNull() || (value.isTextual() && value.asText().isBlank())) result.add(field);
        }
        return result;
    }

    private static boolean allowedOnly(String kind, ObjectNode slots) {
        var allowed = ALLOWED.getOrDefault(kind, Set.of());
        var names = slots.fieldNames();
        while (names.hasNext()) if (!allowed.contains(names.next())) return false;
        return true;
    }

    /**
     * Correct only fields whose value is explicit in the original utterance. In particular, a
     * model must not turn one clock time into an invented interval, and a missing free-form
     * detail must remain a clarification. These are semantic grounding checks; Policy remains
     * the authority for types, allowlists, numeric bounds and time windows.
     */
    private static void groundModelSlots(String kind, ObjectNode slots, String text) {
        if ("space".equals(kind)) {
            if (slots.hasNonNull("preferredVenue")) {
                String venue = slots.path("preferredVenue").asText("");
                if (!VENUES.contains(venue) || !text.contains(venue)) slots.remove("preferredVenue");
            }
            if (!slots.hasNonNull("preferredVenue"))
                for (String venue : VENUES) if (text.contains(venue)) {
                    slots.put("preferredVenue", venue);
                    break;
                }
            if (Pattern.compile("办事|窗口|盖章|证明|咨询").matcher(text).find())
                slots.put("purpose", "service_window");
            else if (Pattern.compile("空闲教室|教室|自习").matcher(text).find())
                slots.put("purpose", "classroom");
        }
        if ("leave".equals(kind)) {
            if (Pattern.compile("缓考|补考").matcher(text).find()) slots.put("exam", true);
            else if (Pattern.compile("请假|病假|事假").matcher(text).find()
                && !Pattern.compile("期末|考试").matcher(text).find()) slots.put("exam", false);
        }
        boolean range = CLOCK_RANGE.matcher(text).find();
        boolean clock = CLOCK_SINGLE.matcher(text).find();
        boolean period = period(text) > 0;
        if (!range && !clock && !period) {
            slots.remove("startsAt");
            slots.remove("endsAt");
            return;
        }
        int clocks = 0;
        Matcher single = CLOCK_SINGLE.matcher(text);
        while (single.find()) clocks++;
        boolean explicitEnd = Pattern.compile("结束|截止|为止|结束于").matcher(text).find();
        if (!range && !(clocks >= 2 && explicitEnd)) {
            if (clock) {
                slots.remove("endsAt");
            } else if ("leave".equals(kind)) {
                // A vague period such as "明天上午" is not an exact leave interval.
                slots.remove("startsAt");
                slots.remove("endsAt");
            }
            // For space, an explicit period is mapped by the fixed protocol window in the prompt.
        }
    }

    private static double confidence(JsonNode root) {
        JsonNode value = root.get("confidence");
        if (value == null || !value.isNumber()) throw new IllegalArgumentException("LLM confidence is missing");
        double parsed = value.asDouble();
        if (!Double.isFinite(parsed) || parsed < 0 || parsed > 1)
            throw new IllegalArgumentException("LLM confidence is outside 0..1");
        return Math.round(parsed * 10000.0) / 10000.0;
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
