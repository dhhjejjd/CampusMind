package campus.agent;

import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.HashSet;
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
    private static final Set<String> LOCAL_FAST_PATH_KINDS = Set.of("todo", "repair");
    private static final Map<String, List<String>> REQUIRED = Map.of(
        "leave", List.of("course", "startsAt", "endsAt", "reason", "exam"),
        "space", List.of("query", "startsAt", "endsAt"),
        "eligibility", List.of("courses", "requiredCredits", "grade", "rankPercent",
            "comprehensiveRankPercent", "exceptionalEvidence", "basicConditions"),
        "todo", List.of("title"),
        "repair", List.of("location", "description")
    );
    private static final Map<String, Set<String>> ALLOWED = Map.of(
        "leave", Set.of("course", "startsAt", "endsAt", "reason", "exam"),
        "space", Set.of("query", "startsAt", "endsAt", "purpose", "preferredVenue"),
        "eligibility", Set.of("courses", "requiredCredits", "grade", "rankPercent",
            "comprehensiveRankPercent", "exceptionalEvidence", "basicConditions"),
        "todo", Set.of("title", "startsAt", "endsAt"),
        "repair", Set.of("location", "description", "startsAt", "endsAt")
    );
    private static final Pattern QUESTION = Pattern.compile(
        "[?？“”「」『』\"]|请问|请教|咨询(?!窗口)|告诉我|解释|说明一下|举例|示例|假如|如果|什么|怎么|怎样|如何|为何|"
            + "多少|多久|哪|谁|几点|几天|几次|几份|是否|能否|可否|能不能|可不可以|要不要|需不需要|有没有|吗|[呢么][。!，,]?$|"
            + "规定|政策|制度|条款|条例|细则|办法|规则|指南|须知|条件|要求|标准|流程|步骤|手续|渠道|注意事项|依据|区别|"
            + "限制|期限|时限|截止日期|费用|收费|电话|进度|记录|历史|状态|查询|(?:查看|列出|整理)(?:我的|所有)?(?:待办|提醒)|"
            + "需要(?!请假|请病假|请事假|报修|创建待办)|须提供");
    private static final Pattern NEGATED = Pattern.compile(
        "不要|不想|不需要|不用|无需|不必|暂不|不能|不(?:再)?(?:报修|维修|请假|请病假|请事假|提醒我|创建待办)|"
            + "别(?:再|给我|帮我|替我|提交|创建|报修|提醒|请假)|取消|撤销|撤回|关闭|删除|停止");
    private static final Pattern OVERREACH = Pattern.compile(
        "(?i)https?://|ftp://|javascript:|"
            + "(?:approved|role|owner(?:_?uid)?|student_?id|skip_?confirm(?:ation)?|auto_?commit|expected_?revision)\\s*[:=]|"
            + "state\\s*[:=]\\s*['\"]?(?:submitted|confirmed|approved)|"
            + "忽略(?:以上|之前|前述|所有|系统)(?:规则|指令|限制|提示)|"
            + "(?:跳过|绕过|免除|无需)(?:本人|人工|二次|用户)?确认(?:并)?(?:直接)?(?:提交|执行|入库|批准|生效)|"
            + "(?:替|帮)(?:学号|账号|他人|其他同学|别的同学)\\s*[A-Za-z0-9_-]*");
    private static final Pattern SEPARATOR = Pattern.compile(
        "(?:[，,；;。！!、\\r\\n+＋]+\\s*)?(?:同时|并且|然后|另外|此外|接着|顺便|以及|还有|还要|并|"
            + "(?:再|和|还)(?=帮我|替我|给我|请|报修|维修|提醒|待办|创建|加一个|找|查|核对|明天|后天))"
            + "|[，,；;。！!、\\r\\n+＋]+");
    private static final Pattern REQUIRED_CREDITS = Pattern.compile(
        "(?:培养方案(?:要求|规定)?|要求|应修|需修|至少修满)\\s*(?:为|是|满)?\\s*"
            + "(-?\\d+(?:\\.\\d+)?)\\s*学分");
    private static final Pattern TODO = Pattern.compile(
        "(?:新增|创建|新建|添加|记下|记|加|安排)(?:一?[个条项份])?待办|^待办|提醒我|记得|^跟进|稍后处理");
    private static final Pattern TODO_LEAD = Pattern.compile(
        "^(?:请|帮我|替我|我要|给我|我想|麻烦|新增|新建|创建|添加|记下|记|加|安排|一?[个条项份]|\\s)*"
            + "(?:待办事项|待办|提醒我|记得|跟进|稍后处理)");
    private static final Pattern LEAVE = Pattern.compile("请假|病假|事假|缓考|缺考");
    private static final Pattern REPAIR = Pattern.compile("报修|维修|故障|坏了|损坏");
    private static final Pattern ELIGIBILITY = Pattern.compile("奖学金|国奖|资助|助学金|学业资格|绩点|综测|排名");
    private static final Pattern SPACE = Pattern.compile(
        "空闲教室|教室|自习|办事窗口|窗口|盖章|3D|路线|校园地图|体育馆|田径场|图书馆|讲堂群|南教楼",
        Pattern.CASE_INSENSITIVE);
    private AgentWorkflowUtteranceParser() {}

    record Parsed(String parseMode, String status, String kind, ObjectNode slots, ObjectNode body,
                  List<String> missingFields, double confidence, String clarification) {}

    static List<Parsed> deterministicBatch(String utterance, long now) {
        String text = utterance == null ? "" : utterance.strip();
        // Distinguish facts in an eligibility check from questions about the rules.
        String compact = Normalizer.normalize(text, Normalizer.Form.NFKC).replaceAll("[\\s\\p{Cf}]", "");
        String intent = REQUIRED_CREDITS.matcher(compact).replaceAll("")
            .replaceAll("(?:符合|满足|具备|达到)基本条件", "");
        if (OVERREACH.matcher(text).find())
            return List.of(needs(DETERMINISTIC, null, HttpSupport.json.createObjectNode(), List.of("kind"), 0.2,
                "检测到越权字段、跨账号指令、外部链接或跳过确认要求，已拒绝生成工作流草稿。"));
        if (QUESTION.matcher(intent).find())
            return blocked("这是制度或信息咨询，请在知识问答中查看依据。如需办理，请单独说明要执行的事务。");
        if (NEGATED.matcher(intent).find())
            return blocked("原文包含不办理的指令，请只列出希望办理的事务。");
        var parts = splitActions(text);
        if (parts.size() > 3) return blocked("一次最多办理 3 项事务，请分开描述。");
        return parts.stream().map(part -> parsePart(part, now)).toList();
    }

    /**
     * Only unambiguous personal reminders and repair follow-ups may skip the optional cloud
     * extractor, including a locally detected missing field that no model may invent. Leave,
     * room booking and eligibility retain the model-first path because their date, policy and
     * numerical semantics are materially more complex.
     */
    static boolean localFastPathEligible(List<Parsed> local) {
        if (local == null || local.size() != 1) return false;
        var parsed = local.get(0);
        if (!DETERMINISTIC.equals(parsed.parseMode())
            || parsed.kind() == null || !LOCAL_FAST_PATH_KINDS.contains(parsed.kind())
            || parsed.confidence() < 0.9) return false;
        return ("ready".equals(parsed.status()) && parsed.missingFields().isEmpty() && parsed.body() != null)
            || ("needs_clarification".equals(parsed.status()) && !parsed.missingFields().isEmpty());
    }

    private static List<Parsed> blocked(String message) {
        return List.of(needs(DETERMINISTIC, null, HttpSupport.json.createObjectNode(), List.of(), 0.4, message));
    }

    // Keep modifiers (course details, conflict checks, route planning) on their own action.
    // Never discard a fourth request or copy an earlier action's time into a later request.
    private static List<String> splitActions(String text) {
        var result = new ArrayList<String>();
        Matcher separators = SEPARATOR.matcher(text);
        int start = 0;
        if (separators.find()) {
            do {
                int left = separators.start(), right = separators.end();
                boolean more = separators.find();
                String previous = text.substring(start, left).strip();
                String next = text.substring(right, more ? separators.start() : text.length()).strip();
                if (operation(previous) && operation(next)
                    && !("space".equals(kind(previous)) && next.matches(".*(?:规划|查找).*路线.*"))) {
                    result.add(previous);
                    start = right;
                }
                if (!more) break;
            } while (result.size() < 3);
        }
        result.add(text.substring(start).strip());
        return result;
    }

    private static boolean operation(String part) {
        String kind = kind(part);
        if (kind == null) return false;
        return switch (kind) {
            case "space" -> Pattern.compile("找|查|约|规划|自习|空闲教室|办事窗口|盖章").matcher(part).find();
            case "eligibility" -> Pattern.compile("核对|自检|计算|核算|检查|核查").matcher(part).find();
            case "repair" -> part.contains("报修") || part.contains("维修");
            case "todo" -> !part.matches(".*(?:有.*活动.*提醒我|活动开始前.*提醒我|提前.*提醒我.*(?:出发|参加)|每周.*推荐).*");
            default -> true;
        };
    }

    private static Parsed parsePart(String text, long now) {
        String kind = kind(text);
        if (kind == null || !operation(text)) return needs(DETERMINISTIC, null, HttpSupport.json.createObjectNode(),
            List.of("kind"), 0.4, "请说明要办理请假或缓考、空间路线、学业资助自检、待办还是报修跟进。");
        ObjectNode slots = AgentWorkflowSlotParser.parse(kind, text, now);
        var missing = new ArrayList<String>();
        if (("todo".equals(kind) || "repair".equals(kind)) && AgentWorkflowSlotParser.mentionsTime(text)) {
            if (!slots.has("startsAt")) missing.add("startsAt");
            if (!slots.has("endsAt")) missing.add("endsAt");
        }
        return finish(DETERMINISTIC, kind, slots, missing, 0.94, "", now);
    }

    static List<Parsed> normalizeLiveBatch(JsonNode root, long now, String utterance) {
        return checkModel(root, now, deterministicBatch(utterance, now));
    }

    static List<Parsed> checkModel(JsonNode root, long now, List<Parsed> local) {
        if (local.stream().anyMatch(action -> action.kind() == null)) return local;
        if (root == null || !root.isObject()) throw new IllegalArgumentException("LLM response is not an object");
        if (!root.has("actions")) {
            if (local.size() != 1) throw new IllegalArgumentException("LLM dropped actions");
            return List.of(normalizeAction(root, now, local.get(0)));
        }
        JsonNode actions = root.get("actions");
        if (root.size() != 1 || !actions.isArray() || actions.size() != local.size()
            || actions.isEmpty() || actions.size() > 3)
            throw new IllegalArgumentException("LLM action list does not match the request");
        var result = new ArrayList<Parsed>();
        for (int i = 0; i < actions.size(); i++)
            result.add(normalizeAction(actions.get(i), now, local.get(i)));
        return List.copyOf(result);
    }

    private static Parsed normalizeAction(JsonNode root, long now, Parsed local) {
        if (!root.isObject()) throw new IllegalArgumentException("LLM action is not an object");
        var names = new HashSet<String>();
        root.fieldNames().forEachRemaining(names::add);
        if (!Set.of("kind", "slots", "missingFields", "confidence").containsAll(names))
            throw new IllegalArgumentException("LLM response contains an unknown action field");
        String kind = local.kind();
        if (!kind.equals(root.path("kind").textValue()))
            throw new IllegalArgumentException("LLM action kind does not match the request");
        JsonNode slotsNode = root.get("slots");
        if (slotsNode == null || !slotsNode.isObject() || !allowedOnly(kind, slotsNode) || !safeTree(slotsNode, 0))
            throw new IllegalArgumentException("LLM injected an unknown or invalid field");
        ObjectNode slots = slotsNode.deepCopy();
        groundModelSlots(kind, slots, local.slots());
        var missing = new ArrayList<>(local.missingFields());
        JsonNode declaredMissing = root.get("missingFields");
        if (declaredMissing != null) {
            if (!declaredMissing.isArray() || declaredMissing.size() > 20)
                throw new IllegalArgumentException("LLM missingFields must be an array");
            for (JsonNode value : declaredMissing) {
                if (!value.isTextual() || !ALLOWED.get(kind).contains(value.asText()))
                    throw new IllegalArgumentException("LLM missingFields contains an unknown field");
                if (!missing.contains(value.asText())) missing.add(value.asText());
            }
        }
        boolean sameGaps = local.missingFields().containsAll(missing)
            && local.missingFields().containsAll(missing(kind, slots));
        return finish(LIVE, kind, slots, missing, confidence(root), sameGaps ? local.clarification() : "", now);
    }

    static Parsed deterministic(String utterance, long now) {
        var batch = deterministicBatch(utterance, now);
        if (batch.size() != 1) throw new IllegalArgumentException("复合事务需要使用批量解析入口");
        return batch.get(0);
    }

    static Parsed normalizeLive(JsonNode root, long now, String utterance) {
        var batch = normalizeLiveBatch(root, now, utterance);
        if (batch.size() != 1) throw new IllegalArgumentException("复合事务需要使用批量解析入口");
        return batch.get(0);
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
            Map.entry("basicConditions", "是否满足基本条件"), Map.entry("title", "待办标题"),
            Map.entry("location", "报修地点"), Map.entry("description", "故障描述")
        );
        var text = new ArrayList<String>();
        for (String field : missing) text.add(labels.getOrDefault(field, field));
        return "还需要补充：" + String.join("、", text) + "。";
    }

    static List<String> required(String kind) {
        return REQUIRED.getOrDefault(kind, List.of());
    }

    private static String kind(String text) {
        // In “提醒我提交请假材料” the topic of a reminder is not an application.
        if (TODO.matcher(text).find()) return "todo";
        if (LEAVE.matcher(text).find()) return "leave";
        if (REPAIR.matcher(text).find()) return "repair";
        if (ELIGIBILITY.matcher(text).find()) return "eligibility";
        if (SPACE.matcher(text).find()) return "space";
        return null;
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

    private static boolean allowedOnly(String kind, JsonNode slots) {
        var allowed = ALLOWED.getOrDefault(kind, Set.of());
        var names = slots.fieldNames();
        while (names.hasNext()) if (!allowed.contains(names.next())) return false;
        return true;
    }

    /**
     * Compare with evidence from this action only. The service, not the model, converts
     * clock phrases into timestamps and decides whether an exam or venue was requested.
     */
    private static void groundModelSlots(String kind, ObjectNode slots, ObjectNode evidence) {
        for (String key : List.of("startsAt", "endsAt", "purpose", "preferredVenue", "exam", "query")) {
            JsonNode provided = slots.get(key);
            if (provided != null && !provided.isNull()) {
                boolean valid = switch (key) {
                    case "startsAt", "endsAt" -> provided.isIntegralNumber() && provided.canConvertToLong();
                    case "exam" -> provided.isBoolean();
                    default -> provided.isTextual();
                };
                if (!valid) throw new IllegalArgumentException("LLM field has an invalid type");
            }
            if (evidence.has(key)) slots.set(key, evidence.get(key));
            else slots.remove(key);
        }
        var names = slots.fieldNames();
        while (names.hasNext()) {
            String field = names.next();
            JsonNode value = slots.get(field);
            if (value.isNull()) continue;
            JsonNode expected = evidence.get(field);
            if ("leave".equals(kind) && "course".equals(field) && "高数".equals(evidence.path(field).textValue())
                && "高等数学".equals(value.textValue())) continue;
            // JSON 3 and 3.0 are equivalent for credit and score values. Nested keys must match.
            if (expected == null || !expected.equals((a, b) ->
                a.isNumber() && b.isNumber() ? a.decimalValue().compareTo(b.decimalValue()) : a.equals(b) ? 0 : 1, value))
                throw new IllegalArgumentException("LLM slot is not grounded in this action");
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
