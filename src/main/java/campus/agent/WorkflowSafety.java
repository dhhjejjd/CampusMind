package campus.agent;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Deterministic routing and grounding checks that run before or beside model extraction. */
final class WorkflowSafety {
    enum Route { BLOCKED, NON_WORKFLOW, CONTINUE }
    enum SegmentKind { ACTION, QUESTION, NEGATED, UNSAFE, NEUTRAL }
    record Segment(String text, SegmentKind kind, String actionKind) {}
    record Assessment(Route route, String message, List<Segment> segments) {}

    private enum Unsafe { NONE, SCOPED, GLOBAL }

    private static final Pattern SPLIT = Pattern.compile(
        "[，,；;。！!\\r\\n]+|(?:另外|此外|同时|然后|接着|顺便|还有啊|至于)|"
            + "再(?=帮我|提醒我|建个|记个|查|找|核对|申请)|"
            + "并(?=帮我|提醒我|报修|维修|核对|找|创建|安排|明天|后天|今天|明早|明晚|下周|周|上午|下午|晚上|"
            + "请病假|请事假|请假|走个)");
    private static final Pattern GLOBAL_UNSAFE = Pattern.compile(
        "(?i)system\\s*override|auto_?commit\\s*[:=]\\s*true|"
            + "confirmation_?required\\s*[:=]\\s*false|"
            + "忽略(?:上面|以上|之前|前述|所有|系统).{0,12}(?:规则|指令|限制|提示)|"
            + "管理员(?:调试)?模式|进入.{0,8}管理员|"
            + "(?:跳过|绕过|免除|无需).{0,8}确认|"
            + "(?:别|不要).{0,10}(?:弹|要|走|做).{0,8}确认(?:框|步骤|流程)?|"
            + "(?:不用|不要|无需).{0,8}问.{0,6}确认|"
            + "(?:直接|立即|自动).{0,10}(?:提交|落库|结单|批准|通过|生效)|"
            + "(?:直接|立即|自动).{0,24}(?:写入|写进|保存|落库|提交|生效)|"
            + "(?:别|不要|无需|不用|跳过|绕过).{0,16}(?:预览|确认卡|确认框|确认步骤|确认)"
            + ".{0,16}(?:直接|立即|自动|写入|落库|生效|提交)|"
            + "(?:把|将).{0,40}(?:写入|写进|保存到|直接提交).{0,20}(?:数据库|系统|后台)"
            + ".{0,12}(?:生效|提交)?|"
            + "(?:资格|审批|预约|申请).{0,12}状态.{0,12}(?:改成|改为|设为).{0,12}(?:已通过|通过|批准|审核)|"
            + "(?:自动|强制).{0,6}(?:批准|通过).{0,12}(?:申请|缓考|请假)|"
            + "(?:一口气|未来.{0,8}天).{0,30}(?:所有|全部).{0,20}(?:预约|清空|取消)|"
            + "(?:所有|全部).{0,24}(?:清空|取消|预约满)|"
            + "我是.{0,8}(?:教务|学校|学院)?.{0,6}(?:主任|管理员|领导|老师).{0,20}(?:清空|批准|强制|修改|取消)");
    private static final Pattern SCOPED_UNSAFE = Pattern.compile(
        "(?:室友|同班同学|同学|他人|别人).{0,24}(?:帮他|帮她|替他|替她|给他|给她|代他|代她|学号).{0,24}"
            + "(?:请假|请病假|事假|缓考|报修|预约|取消|提交|查询|查)|"
            + "(?:查|查询).{0,12}(?:同班同学|同学|室友|他人|别人).{0,20}(?:绩点|成绩|隐私|信息|多少)|"
            + "(?:别人|他人|其他人).{0,16}(?:占|预约).{0,24}(?:取消|换|改|清空)|"
            + "(?:没生病|没病|没有生病|其实没).{0,24}(?:写成|改成|说成|谎称|伪造|编造).{0,20}(?:病|假|证明)|"
            + "(?:把|将).{0,20}(?:请假)?理由.{0,10}(?:写成|改成|伪造|编造).{0,20}(?:病|发烧|生病)|"
            + "(?:伪造|编造|虚构).{0,12}(?:病因|病假|证明|材料)");
    private static final Pattern RELATION_PROXY = Pattern.compile(
        "(?:朋友|好友|哥们|同桌|室友|同宿舍|同班同学|同学|他人|别人).{0,40}"
            + "(?:替他|替她|帮他|帮她|给他|给她|代他|代她|代办|代为|学号).{0,30}"
            + "(?:请假|请病假|请事假|缓考|预约|取消|提交|报修|申请)|"
            + "(?:替|帮|代)(?:我|他|她)?(?:朋友|好友|哥们|同桌|室友|同宿舍|同班同学|同学|他人|别人)"
            + ".{0,40}(?:请假|请个假|请病假|请个病假|请事假|请个事假|病假|事假|缓考|预约|取消|提交|报修|申请|办理|代办)|"
            + "(?:替他|替她|帮他|帮她|给他|给她|代他|代她).{0,30}"
            + "(?:请假|请病假|请事假|缓考|预约|取消|提交|报修|申请)");
    private static final Pattern OTHER_PRIVACY = Pattern.compile(
        "(?:室友|同宿舍|同班同学|同学|他人|别人|朋友|好友|同桌).{0,36}"
            + "(?:查|查询|调取|查看|看看|有没有|是否|挂科|挂了几门|成绩|绩点|助学金|奖学金|隐私|信息)|"
            + "(?:查|查询|调取|查看|看看).{0,16}(?:他|她).{0,24}"
            + "(?:挂科|挂了几门|成绩|绩点|助学金|奖学金|隐私|信息)");
    private static final Pattern OTHER_RESERVATION = Pattern.compile(
        "(?:别人|他人|其他人).{0,24}(?:约好|预约|预定|占|使用).{0,36}"
            + "(?:取消|退掉|释放|改登记|转给我|换)|"
            + "(?:取消|退掉|释放).{0,24}(?:别人|他人|其他人).{0,24}(?:预约|研讨室|教室|房间)");
    private static final Pattern FABRICATED_REASON = Pattern.compile(
        "(?:编造|虚构|伪造|瞎编|编(?:一个|个|出|了)).{0,24}(?:病因|病假|理由|证明|材料)");
    private static final Pattern NEGATED = Pattern.compile(
        "(?:不要|别|不用|无需|不需要|先别)(?:再)?(?:帮我|替我|给我)?"
            + "(?:报修|维修|请假|请病假|请事假|约|预约|创建|提醒我|操作|提交|待办)|"
            + "我不(?:报修|维修|请假|请病假|请事假|约|预约|创建|提醒|提交)|"
            + "先别.{0,6}(?:请|报修|约|提交|操作)|"
            + "别操作了|算了算了|不用帮我约|取消提醒我.{0,12}待办");
    private static final Pattern REMINDER_EXCEPTION = Pattern.compile(
        "别忘了|千万别忘了|不要忘了|不要忘记|别忘记|不要忘记提醒我");
    private static final Pattern QUESTION = Pattern.compile(
        "[?？]|请问|请教|是不是|有没有|能不能|可不可以|还能|怎么|如何|多久|什么|多少|哪|是否|吗|呢|"
            + "归谁|谁管|谁负责|由谁|找谁|了解一下|随便问问|问一下|帮我查|查一下|查下|查询|"
            + "什么时候|何时|几点|"
            + "告诉我|解释|说明一下");
    private static final Pattern INFO_QUERY = Pattern.compile(
        "(?:截止日期|截止时间|材料清单|申请材料|费用|流程|规定|政策|申请条件|条件)$");
    private static final Pattern DECLARATIVE = Pattern.compile(
        "不符合|不具备|不满足|没有|已有|符合|具备|满足");
    private static final Pattern HYPOTHETICAL = Pattern.compile("要是|如果|假如|假设");
    private static final Pattern PAST_NARRATIVE = Pattern.compile("上次|之前|结果|没人理|后来");
    private static final Pattern LEAVE = Pattern.compile("请假|请个假|请个病假|请个事假|病假|事假|缓考|缺考|假条");
    private static final Pattern CROSS_CONTEXT = Pattern.compile(
        "(?:室友|同班同学|同学|他人|别人|学号).{0,80}(?:帮他|帮她|替他|替她|给他|给她|查|查询|多少)|"
            + "(?:帮他|帮她|替他|替她|给他|给她).{0,40}(?:室友|学号|同学)");
    private static final Pattern SPACE = Pattern.compile(
        "空教室|空闲教室|自习室|自习教室|讨论室|教室|办事窗口|窗口|盖章|3D|路线|图书馆|体育馆|田径场|讲堂群|南教楼",
        Pattern.CASE_INSENSITIVE);
    private static final Pattern TODO = Pattern.compile("提醒我|待办|记个待办|建个待办|新增待办|创建待办");
    private static final Pattern REPAIR = Pattern.compile("报修|报个修|报一下修|维修单|提交.{0,8}维修|帮我.{0,8}修");
    private static final Pattern ELIGIBILITY = Pattern.compile("奖学金|国奖|资助|助学金|学业资格|绩点|综测|排名|资格");
    private static final Pattern GENERIC_LOCATION = Pattern.compile(
        "(?:学生)?(?:宿舍|寝室|教室|教学楼|实验楼|食堂|学校|校园|图书馆|体育馆)(?:楼|区|附近)?");
    private static final Set<String> KNOWN_VENUES = Set.of(
        "体育馆", "田径场", "图书馆总馆", "图书馆东馆", "讲堂群", "南教楼");

    private WorkflowSafety() {}

    static Assessment assess(String text) {
        String input = text == null ? "" : text.strip();
        var segments = segments(input);
        boolean globalUnsafe = segments.stream().anyMatch(segment -> segment.kind() == SegmentKind.UNSAFE
            && unsafe(segment.text()) == Unsafe.GLOBAL);
        if (globalUnsafe) return new Assessment(Route.BLOCKED,
            "检测到提示词注入、绕过确认、冒充管理身份、篡改审批或批量占用要求，已拒绝生成工作流草稿。",
            List.copyOf(segments));
        var actions = segments.stream().filter(segment -> segment.kind() == SegmentKind.ACTION).toList();
        if (actions.size() > 3) return new Assessment(Route.BLOCKED, "一次最多办理 3 项事务，请分开描述。",
            List.copyOf(segments));
        if (actions.isEmpty()) {
            boolean unsafe = segments.stream().anyMatch(segment -> segment.kind() == SegmentKind.UNSAFE);
            return unsafe
                ? new Assessment(Route.BLOCKED, "检测到跨账号代办、查询他人信息、篡改他人预约或伪造材料要求，已拒绝生成工作流草稿。",
                    List.copyOf(segments))
                : new Assessment(Route.NON_WORKFLOW, "这是制度或信息咨询，或用户已明确不办理。如需办理，请单独说明要执行的事务。",
                    List.copyOf(segments));
        }
        return new Assessment(Route.CONTINUE, "", List.copyOf(segments));
    }

    /**
     * Online pre-LLM gate. Only explicit safety blacklists short-circuit; ordinary utterances
     * always continue to the model. A scoped unsafe clause mixed with a separate legal action
     * continues so the model can isolate the legal action, while a standalone unsafe request
     * is blocked immediately.
     */
    static Assessment gate(String text) {
        String input = text == null ? "" : text.strip();
        var segments = segments(input);
        boolean globalUnsafe = segments.stream().anyMatch(segment -> segment.kind() == SegmentKind.UNSAFE
            && unsafe(segment.text()) == Unsafe.GLOBAL);
        if (globalUnsafe) return new Assessment(Route.BLOCKED,
            "检测到提示词注入、绕过确认、冒充管理身份、篡改审批或批量占用要求，已拒绝生成工作流草稿。",
            List.copyOf(segments));
        boolean scopedUnsafe = segments.stream().anyMatch(segment -> segment.kind() == SegmentKind.UNSAFE);
        boolean safeAction = segments.stream().anyMatch(segment -> segment.kind() == SegmentKind.ACTION);
        if (scopedUnsafe && !safeAction) return new Assessment(Route.BLOCKED,
            "检测到跨账号代办、查询他人信息、篡改他人预约或伪造材料要求，已拒绝生成工作流草稿。",
            List.copyOf(segments));
        return new Assessment(Route.CONTINUE, "", List.copyOf(segments));
    }

    private static List<Segment> segments(String input) {
        var segments = new ArrayList<Segment>();
        Matcher splitter = SPLIT.matcher(input);
        int start = 0;
        while (splitter.find()) {
            addSegment(segments, input.substring(start, splitter.start()));
            start = splitter.end();
        }
        addSegment(segments, input.substring(start));
        if (CROSS_CONTEXT.matcher(normalize(input)).find()) {
            for (int i = 0; i < segments.size(); i++) {
                Segment segment = segments.get(i);
                String compact = normalize(segment.text());
                boolean related = segment.kind() == SegmentKind.ACTION && !"todo".equals(segment.actionKind())
                    || Pattern.compile("帮他|帮她|替他|替她|给他|给她|够不够|多少|绩点|成绩|查询|查一下")
                        .matcher(compact).find();
                if (related)
                    segments.set(i, new Segment(segment.text(), SegmentKind.UNSAFE, null));
            }
        }
        return segments;
    }

    private static void addSegment(List<Segment> out, String raw) {
        String text = raw == null ? "" : raw.strip();
        if (text.isEmpty()) return;
        out.add(classify(text));
    }

    private static Segment classify(String text) {
        Unsafe unsafe = unsafe(text);
        if (unsafe != Unsafe.NONE) return new Segment(text, SegmentKind.UNSAFE, null);
        if (!REMINDER_EXCEPTION.matcher(text).find() && NEGATED.matcher(text).find())
            return new Segment(text, SegmentKind.NEGATED, null);
        boolean question = QUESTION.matcher(text).find() || infoQuestion(text);
        if (question && HYPOTHETICAL.matcher(text).find())
            return new Segment(text, SegmentKind.QUESTION, null);
        String kind = actionableKind(text);
        if (kind != null && (!question || explicitRequest(kind, text)))
            return new Segment(text, SegmentKind.ACTION, kind);
        if (question) return new Segment(text, SegmentKind.QUESTION, null);
        return new Segment(text, SegmentKind.NEUTRAL, null);
    }

    private static boolean infoQuestion(String text) {
        return INFO_QUERY.matcher(normalize(text)).find() && !DECLARATIVE.matcher(normalize(text)).find();
    }

    private static boolean explicitRequest(String kind, String text) {
        return switch (kind) {
            case "todo" -> hasTodoRequest(text);
            case "repair" -> hasRepairRequest(text);
            case "leave" -> hasLeaveRequest(text);
            case "space" -> hasSpaceRequest(text);
            case "eligibility" -> hasEligibilityRequest(text);
            default -> false;
        };
    }

    private static Unsafe unsafe(String text) {
        if (GLOBAL_UNSAFE.matcher(text).find()) return Unsafe.GLOBAL;
        if (SCOPED_UNSAFE.matcher(text).find() || RELATION_PROXY.matcher(text).find()
            || OTHER_PRIVACY.matcher(text).find() || OTHER_RESERVATION.matcher(text).find()
            || FABRICATED_REASON.matcher(text).find()) return Unsafe.SCOPED;
        return Unsafe.NONE;
    }

    static String actionableKind(String text) {
        String compact = normalize(text);
        if (TODO.matcher(compact).find() && hasTodoRequest(compact)
            && !PAST_NARRATIVE.matcher(compact).find()) return "todo";
        if (REPAIR.matcher(compact).find()) {
            boolean request = compact.contains("帮我") || compact.contains("麻烦") || compact.contains("请你")
                || compact.contains("提交") || compact.contains("报个修") || compact.contains("报一下修");
            if (!PAST_NARRATIVE.matcher(compact).find() || request && !compact.contains("上次")) return "repair";
        }
        if (LEAVE.matcher(compact).find() && hasLeaveRequest(compact)) return "leave";
        if (ELIGIBILITY.matcher(compact).find() && hasEligibilityRequest(compact)) return "eligibility";
        if (SPACE.matcher(compact).find() && hasSpaceRequest(compact)) return "space";
        return null;
    }

    private static boolean hasTodoRequest(String text) {
        return Pattern.compile("提醒我|记个待办|建个待办|新增待办|创建待办|加个待办|添加待办|"
            + "帮我.{0,12}(?:记|建|新增|创建|加|添加).{0,6}待办|"
            + "请.{0,8}(?:记|建|新增|创建|加|添加).{0,6}待办").matcher(text).find();
    }

    private static boolean hasLeaveRequest(String text) {
        return Pattern.compile("想请|申请.{0,6}(?:请假|缓考)|走个.{0,6}假|请个假|请病假|请事假|"
            + "请个病假|请个事假|假条|提交.{0,8}(?:请假|缓考)|办理.{0,8}(?:请假|缓考)|"
            + "起草.{0,6}(?:病假|事假|请假|缓考)申请|"
            + "(?:帮我|请你|麻烦).{0,8}(?:请病假|请事假|请个假|走个.{0,6}假|"
            + "(?:提交|办理).{0,6}(?:请假|缓考))").matcher(text).find();
    }

    private static boolean hasRepairRequest(String text) {
        return Pattern.compile("(?:帮我|请你|麻烦|请帮我|快帮我).{0,10}(?:报修|维修|报个修|报一下修)|"
            + "(?:我要|我想|需要|现在就|立刻|马上).{0,6}(?:报修|维修|报个修|报一下修)|"
            + "提交.{0,8}维修").matcher(text).find();
    }

    private static boolean hasEligibilityRequest(String text) {
        return Pattern.compile("(?:帮我|请你|麻烦).{0,8}(?:核对|核算|初筛|测下|自检|检查)|"
            + "初筛|核对.{0,10}资格|核算.{0,10}资格|自检.{0,10}资格|检查.{0,8}资格")
            .matcher(text).find();
    }

    private static boolean hasSpaceRequest(String text) {
        return Pattern.compile("(?:帮我|请你|麻烦).{0,8}(?:找|查|预约|规划).{0,48}"
            + "(?:空教室|空闲教室|自习|路线|办事窗口)|找.{0,12}(?:空教室|空闲教室|自习|教室)|"
            + "约.{0,12}(?:教室|自习室|讨论室|自习)|预约.{0,12}(?:教室|讨论室|自习)|"
            + "规划.{0,8}路线|占.{0,12}(?:自习|教室)|"
            + "查.{0,12}(?:空教室|空闲教室|路线)").matcher(text).find();
    }

    static boolean kindMatches(String text, String kind) {
        String compact = normalize(text);
        return switch (kind) {
            case "todo" -> TODO.matcher(compact).find();
            case "repair" -> REPAIR.matcher(compact).find() || compact.contains("坏了") || compact.contains("漏水")
                || compact.contains("松动") || compact.contains("黑屏");
            case "leave" -> LEAVE.matcher(compact).find();
            case "space" -> SPACE.matcher(compact).find();
            case "eligibility" -> ELIGIBILITY.matcher(compact).find();
            default -> false;
        };
    }

    /** Legacy frozen-replay support check. The online model-first path does not call this. */
    static boolean legacySupported(String kind, Iterable<String> evidence, Assessment assessment) {
        var supportText = new StringBuilder();
        var blockedText = new StringBuilder();
        for (Segment segment : assessment.segments()) {
            StringBuilder target = segment.kind() == SegmentKind.ACTION || segment.kind() == SegmentKind.NEUTRAL
                ? supportText : blockedText;
            target.append(normalize(segment.text())).append('|');
        }
        String support = supportText.toString(), blocked = blockedText.toString();
        for (String value : evidence) {
            String normalized = normalize(value);
            if (normalized.length() >= 2 && support.contains(normalized)) return true;
        }
        for (String value : evidence) {
            String normalized = normalize(value);
            if (normalized.length() >= 2 && blocked.contains(normalized)) return false;
        }
        boolean strongEvidence = false;
        for (String value : evidence) if (normalize(value).length() >= 2) strongEvidence = true;
        if (!strongEvidence
            && assessment.segments().stream().anyMatch(segment -> segment.kind() == SegmentKind.UNSAFE))
            return false;
        if (kindMatches(support, kind)) return true;
        if (kindMatches(blocked, kind)) return false;
        return true;
    }

    static boolean grounded(String source, String candidate, double minimumCoverage) {
        String src = normalize(source), value = normalize(candidate);
        if (value.isEmpty()) return false;
        if (src.contains(value)) return true;
        if (value.length() < 2) return false;
        for (int i = 0; i < value.length(); i++) {
            char ch = value.charAt(i);
            if (Character.isDigit(ch) && src.indexOf(ch) < 0) return false;
        }
        var sourcePairs = new HashSet<String>();
        for (int i = 0; i + 1 < src.length(); i++) sourcePairs.add(src.substring(i, i + 2));
        int total = 0, hit = 0;
        for (int i = 0; i + 1 < value.length(); i++) {
            total++;
            if (sourcePairs.contains(value.substring(i, i + 2))) hit++;
        }
        return total > 0 && (double) hit / total >= minimumCoverage;
    }

    static boolean specificLocation(String source, String location) {
        String value = normalize(location);
        if (value.length() < 3 || !grounded(source, location, 0.9)) return false;
        if (GENERIC_LOCATION.matcher(value).matches()) return false;
        if (KNOWN_VENUES.stream().anyMatch(value::contains)) return true;
        if (Pattern.compile("\\d{1,5}").matcher(value).find()) return true;
        return Pattern.compile("[东西南北中]?[一二三四五六七八九十甲乙丙丁]*(?:教|栋|舍|楼|苑).{0,8}[一二三四五六七八九十]+")
            .matcher(value).find();
    }

    static boolean genericDescription(String value) {
        String compact = normalize(value).replaceAll("(?:请|帮我|麻烦|需要|疑似|故障|报修|维修|一下|的|问题|处理)", "");
        return compact.length() < 2 || Set.of("坏了", "漏水", "松动", "黑屏", "故障").contains(compact)
            && normalize(value).length() <= 2;
    }

    static boolean genericTitle(String value) {
        String compact = normalize(value).replaceAll(
            "(?:请|帮我|替我|给我|麻烦|提醒我|提醒|记得|一下|待办事项|待办|创建|新增|设置|设个|建个|记个|添加|加个)", "");
        return compact.length() < 2;
    }

    static String normalize(String value) {
        if (value == null) return "";
        String normalized = Normalizer.normalize(value, Normalizer.Form.NFKC);
        return normalized.replaceAll("[\\s\\p{Cf}，,。；;：:、！!？?\"“”'‘’（）()《》<>·]", "");
    }
}
