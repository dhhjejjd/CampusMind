package campus.agent;

import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.text.Normalizer;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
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
    private static final ZoneId CAMPUS_ZONE = ZoneId.of("Asia/Shanghai");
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
    private static final List<String> VENUES = List.of(
        "图书馆东馆", "图书馆总馆", "体育馆", "田径场", "讲堂群", "南教楼"
    );
    private static final Pattern DATE_ISO = Pattern.compile("(?<!\\d)(20\\d{2})-(\\d{1,2})-(\\d{1,2})(?!\\d)");
    private static final Pattern DATE_MONTH = Pattern.compile(
        "(?<!\\d)(?:(\\d{4})年)?(\\d{1,2})月(\\d{1,2})(?!\\d)[日号]?");
    private static final String HOUR = "(?:\\d{1,2}|[一二]?十[一二三四五六七八九]?|[零〇一二两三四五六七八九])";
    private static final String CLOCK = "(?:\\d{1,2}[:：]\\d{1,2}|" + HOUR + "\\s*(?:点|时)(?:半|\\d{1,2}分?)?)";
    private static final String WHEN = "上午|早上|清晨|中午|下午|傍晚|晚上|夜里";
    private static final Pattern CLOCK_RANGE = Pattern.compile(
        "(?<![\\d:：-])(" + CLOCK + "|" + HOUR + ")\\s*(?:到|至|~|～|—|-)\\s*"
            + "(" + WHEN + ")?\\s*(" + CLOCK + "|" + HOUR + ")(?![\\d:：])");
    private static final Pattern CLOCK_SINGLE = Pattern.compile("(?<![\\d:：])(" + CLOCK + ")(?![\\d:：])");
    private static final Pattern RELATIVE_DATE = Pattern.compile("大后天|后天|明天|今天|明早|今早|明晚|今晚");
    private static final Pattern ANY_DATE = Pattern.compile(DATE_ISO + "|" + DATE_MONTH + "|" + RELATIVE_DATE);
    private static final Pattern COURSE_PAIR = Pattern.compile(
        "(?:^|[（(，,、；;])\\s*[\\p{IsHan}A-Za-z][\\p{IsHan}A-Za-z0-9·_-]{0,15}"
            + "\\s*(-?\\d+(?:\\.\\d+)?)\\s*学分\\s*(?:成绩)?\\s*(-?\\d+(?:\\.\\d+)?)\\s*分");
    private static final Pattern COURSE_PAIR_REVERSED = Pattern.compile(
        "(?:^|[（(，,、；;])\\s*[\\p{IsHan}A-Za-z][\\p{IsHan}A-Za-z0-9·_-]{0,15}"
            + "\\s*(-?\\d+(?:\\.\\d+)?)\\s*分\\s*(?:成绩)?\\s*(-?\\d+(?:\\.\\d+)?)\\s*学分");
    private static final Pattern REQUIRED_CREDITS = Pattern.compile(
        "(?:培养方案(?:要求|规定)?|要求|应修|需修|至少修满)\\s*(?:为|是|满)?\\s*"
            + "(-?\\d+(?:\\.\\d+)?)\\s*学分");
    private static final Pattern DECLARED_CREDITS = Pattern.compile(
        "(?:已修|修了|完成|共修)\\s*(-?\\d+(?:\\.\\d+)?)\\s*学分");
    private static final Pattern RANK = Pattern.compile(
        "(?:专业|学习|学业|成绩)?排名\\s*(?:为|是)?\\s*(-?\\d+(?:\\.\\d+)?)\\s*[%％]");
    private static final Pattern COMPREHENSIVE_RANK = Pattern.compile(
        "(?:综测|综合考评|综合素质)(?:成绩)?(?:排名)?\\s*(?:为|是)?\\s*(-?\\d+(?:\\.\\d+)?)\\s*[%％]");
    private static final Pattern GRADE = Pattern.compile(
        "(?:大([一二三四])|(\\d)\\s*年级|本科\\s*(\\d)\\s*年级)");
    private static final String PROOF = "(?:可审核的?|经学校审核盖章的?)?(?:非常)?突出表现(?:的)?";
    private static final Pattern NO_PROOF = Pattern.compile(
        "(?:没有|没|暂无|尚无|无|不具备|不具有|缺少|未提供)" + PROOF
            + "|" + PROOF + "(?:证明材料|证明|材料)(?:没有|暂无|无|不具备|未提供)");
    private static final Pattern HAS_PROOF = Pattern.compile(
        "(?:已有|有|持有|具备|具有|已提供|提供了)" + PROOF + "(?:证明|材料)"
            + "|" + PROOF + "(?:证明材料|证明|材料)(?:齐全|已有|具备|已提供)");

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
        ObjectNode slots = switch (kind) {
            case "leave" -> parseLeave(text, now);
            case "space" -> parseSpace(text, now);
            case "eligibility" -> parseEligibility(text);
            case "todo" -> parseTodo(text, now);
            default -> parseRepair(text, now);
        };
        var missing = new ArrayList<String>();
        if (("todo".equals(kind) || "repair".equals(kind)) && mentionsTime(text)) {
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

    private static String cleanDetail(String text) {
        return text.replaceAll("^[\\s，,。；;：:、！!]+|[\\s，,。；;：:、！!]+$", "").strip();
    }

    private static ObjectNode parseTodo(String text, long now) {
        ObjectNode slots = HttpSupport.json.createObjectNode();
        String cleaned = cleanDetail(stripDateTime(text));
        Matcher lead = TODO_LEAD.matcher(cleaned);
        if (lead.find()) {
            String title = cleanDetail(cleaned.substring(lead.end()));
            if (!title.isBlank() && !title.contains("提醒我")) slots.put("title", title);
        }
        putWindow(slots, text, now, false);
        return slots;
    }

    private static final Pattern REPAIR_LOCATION = Pattern.compile(
        "(?:" + String.join("|", VENUES) + "|图书馆|(?:学生)?宿舍(?:楼)?|寝室|教学楼|实验楼|食堂|[A-Za-z0-9一二三四五六七八九十]+号楼)"
            + "(?:\\s*[A-Za-z]?\\d{1,5}(?:号楼|号|室|教室|房间|栋|楼)?){0,2}");
    private static final Pattern MARKED_LOCATION = Pattern.compile(
        "(?:在|地点[是为：:]?|位置[是为：:]?)([\\p{IsHan}A-Za-z0-9·_-]{2,40}?)(?=的|空调|水龙头|灯|桌|椅|门|窗|电梯|报修|维修|[，,。\\s]|$)");

    private static ObjectNode parseRepair(String text, long now) {
        ObjectNode slots = HttpSupport.json.createObjectNode();
        String detail = stripDateTime(text).strip()
            .replaceFirst("^(?:请|帮我|替我|我要|给我|我想|麻烦|\\s)*(?:报修|维修)(?:一下)?", "").strip();
        Matcher site = REPAIR_LOCATION.matcher(detail);
        Matcher marked = MARKED_LOCATION.matcher(detail);
        if (site.find()) {
            slots.put("location", site.group());
            detail = detail.substring(0, site.start()).replaceFirst("(?:在|地点[是为：:]?|位置[是为：:]?)\\s*$", "")
                + detail.substring(site.end()).replaceFirst("^\\s*的", "");
        } else if (marked.find()) {
            slots.put("location", marked.group(1));
            detail = detail.substring(0, marked.start()) + detail.substring(marked.end()).replaceFirst("^的", "");
        }
        detail = cleanDetail(detail).replaceFirst("^(?:请|帮我|替我|我要|给我|我想|麻烦|\\s)*(?:报修|维修)(?:一下)?", "")
            .replaceFirst("(?:请|帮我)?(?:报修|维修)$", "");
        detail = cleanDetail(detail);
        if (!detail.isBlank()) slots.put("description", detail);
        putWindow(slots, text, now, false);
        return slots;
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

    private static final Pattern EXPLICIT_VENUE = Pattern.compile(
        "(?:在|去|到|前往)\\s*((?:游泳馆|音乐厅|艺术馆|行政楼|科创楼|综合楼|北实验楼|西教学楼|"
            + "[\\p{IsHan}A-Za-z0-9]{1,10}?(?:大厦|大楼|中心|礼堂|会堂)))");

    private static ObjectNode parseSpace(String text, long now) {
        ObjectNode slots = HttpSupport.json.createObjectNode();
        slots.put("query", text);
        slots.put("purpose", Pattern.compile("办事|窗口|盖章|证明|咨询").matcher(text).find()
            ? "service_window" : "classroom");
        for (String venue : VENUES) if (text.contains(venue)) { slots.put("preferredVenue", venue); break; }
        if (!slots.has("preferredVenue")) {
            Matcher unknownVenue = EXPLICIT_VENUE.matcher(text);
            if (unknownVenue.find()) slots.put("preferredVenue", unknownVenue.group(1));
        }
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
        Matcher rank = RANK.matcher(COMPREHENSIVE_RANK.matcher(text).replaceAll(" "));
        if (rank.find()) slots.put("rankPercent", number(rank.group(1)));
        Matcher combined = COMPREHENSIVE_RANK.matcher(text);
        if (combined.find()) slots.put("comprehensiveRankPercent", number(combined.group(1)));
        String facts = text.replaceAll("[\\s\\p{Cf}]", "");
        if (NO_PROOF.matcher(facts).find()) slots.put("exceptionalEvidence", false);
        else if (HAS_PROOF.matcher(facts).find()) slots.put("exceptionalEvidence", true);
        if (Pattern.compile("(?:不|未|没有)(?:符合|满足|具备|达到)基本条件").matcher(facts).find())
            slots.put("basicConditions", false);
        else if (Pattern.compile("(?:符合|满足|具备|达到)基本条件").matcher(facts).find())
            slots.put("basicConditions", true);
        // A claimed credit total is not silently substituted for either the course list or its requirement.
        if (declared.find()) {
            Matcher requirement = REQUIRED_CREDITS.matcher(text);
            if (!requirement.find()) slots.put("@declaredCredits", number(declared.group(1)));
        }
        return slots;
    }

    private static boolean mentionsTime(String text) {
        return ANY_DATE.matcher(text).find() || period(text) != 0
            || CLOCK_SINGLE.matcher(text).find() || CLOCK_RANGE.matcher(text).find();
    }

    private static void putWindow(ObjectNode slots, String text, long now, boolean wholePeriod) {
        LocalDate date = date(text, now);
        if (date == null) return;
        String clocks = DATE_MONTH.matcher(DATE_ISO.matcher(text).replaceAll(" ")).replaceAll(" ");
        Matcher range = CLOCK_RANGE.matcher(clocks);
        if (range.find()) {
            int p = period(clocks.substring(0, range.start()));
            LocalDateTime start = clock(date, range.group(1), p);
            LocalDateTime end = clock(date, range.group(3), range.group(2) == null ? p : period(range.group(2)));
            String outside = clocks.substring(0, range.start()) + " " + clocks.substring(range.end());
            if (start == null || end == null || !end.isAfter(start)
                || range.find() || CLOCK_SINGLE.matcher(outside).find()) return;
            putEpoch(slots, start, end, now);
            return;
        }
        Matcher single = CLOCK_SINGLE.matcher(clocks);
        int p = period(text);
        if (single.find()) {
            LocalDateTime start = clock(date, single.group(1), p);
            if (start != null && !single.find()) putEpoch(slots, start, null, now);
            return;
        }
        if (wholePeriod && p > 0) {
            int startHour = switch (p) {
                case 1 -> 8;
                case 2 -> 12;
                case 3 -> 14;
                default -> 19;
            };
            int endHour = switch (p) {
                case 1 -> 12;
                case 2 -> 14;
                case 3 -> 18;
                default -> 22;
            };
            putEpoch(slots, date.atTime(startHour, 0), date.atTime(endHour, 0), now);
        }
    }

    private static LocalDateTime clock(LocalDate date, String raw, int period) {
        String[] parts = raw.split("[:：点时]", 2);
        String h = parts[0].strip();
        int hour = h.matches("\\d{1,2}") ? integer(h, 0, 23) : chineseNumber(h);
        int minute = parts.length == 1 ? 0 : minute(parts[1].replace("分", ""));
        if (hour < 0 || hour > 23 || minute < 0 || (period == 1 && hour > 12)) return null;
        if ((period >= 3 && hour < 12) || (period == 2 && (hour == 1 || hour == 2))) hour += 12;
        return date.atTime(hour, minute);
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
        if (ANY_DATE.matcher(text).results().limit(2).count() != 1) return null;
        LocalDate today = Instant.ofEpochSecond(now).atZone(CAMPUS_ZONE).toLocalDate();
        Matcher iso = DATE_ISO.matcher(text);
        if (iso.find()) try {
            return LocalDate.of(Integer.parseInt(iso.group(1)), Integer.parseInt(iso.group(2)),
                Integer.parseInt(iso.group(3)));
        } catch (RuntimeException invalid) { return null; }
        Matcher month = DATE_MONTH.matcher(text);
        if (month.find()) try {
            int year = month.group(1) == null ? today.getYear() : Integer.parseInt(month.group(1));
            LocalDate value = LocalDate.of(year, Integer.parseInt(month.group(2)), Integer.parseInt(month.group(3)));
            if (month.group(1) == null && value.isBefore(today)) value = value.plusYears(1);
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
        String cleaned = ANY_DATE.matcher(text).replaceAll(" ").replaceAll(WHEN, " ");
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
