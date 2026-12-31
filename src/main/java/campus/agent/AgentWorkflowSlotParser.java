package campus.agent;

import campus.infra.HttpSupport;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Deterministic slot and Chinese calendar normalization for workflow utterances. */
final class AgentWorkflowSlotParser {
    private static final ZoneId CAMPUS_ZONE = ZoneId.of("Asia/Shanghai");
    private static final Pattern TODO_LEAD = Pattern.compile(
        "^(?:请|帮我|替我|我要|给我|我想|麻烦|新增|新建|创建|添加|记下|记|加|安排|一?[个条项份]|\\s)*"
            + "(?:待办事项|待办|提醒我|记得|跟进|稍后处理)");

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
    private static final Pattern ONLINE_COURSE_PAIR = Pattern.compile(
        "(?:^|[（(，,、；;])\\s*[\\p{IsHan}A-Za-z][\\p{IsHan}A-Za-z0-9·_-]{0,15}"
            + "\\s*(-?\\d+(?:\\.\\d+)?)\\s*学分\\s*(?:成绩|考了|得了|为|是)?\\s*"
            + "(-?\\d+(?:\\.\\d+)?)\\s*分");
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
    private static final Pattern ONLINE_RANK = Pattern.compile(
        "(?:专业|学习|学业|成绩)?排名\\s*(?:为|是|在)?\\s*(?:专业|年级|学院|班级)?\\s*(?:前)?\\s*"
            + "(-?\\d+(?:\\.\\d+)?)\\s*[%％]");
    private static final Pattern ONLINE_COMPREHENSIVE_RANK = Pattern.compile(
        "(?:综测|综合考评|综合素质)(?:成绩)?(?:排名)?\\s*(?:为|是|在)?\\s*(?:前)?\\s*"
            + "(-?\\d+(?:\\.\\d+)?)\\s*[%％]");
    private static final Pattern GRADE = Pattern.compile(
        "(?:大([一二三四])|(\\d)\\s*年级|本科\\s*(\\d)\\s*年级)");
    private static final String PROOF = "(?:可审核的?|经学校审核盖章的?)?(?:非常)?突出表现(?:的)?";
    private static final Pattern NO_PROOF = Pattern.compile(
        "(?:没有|没|暂无|尚无|无|不具备|不具有|缺少|未提供)" + PROOF
            + "|" + PROOF + "(?:证明材料|证明|材料)(?:没有|暂无|无|不具备|未提供)");
    private static final Pattern HAS_PROOF = Pattern.compile(
        "(?:已有|有|持有|具备|具有|已提供|提供了)" + PROOF + "(?:证明|材料)"
            + "|" + PROOF + "(?:证明材料|证明|材料)(?:齐全|已有|具备|已提供)");

    private AgentWorkflowSlotParser() {}

    static ObjectNode parse(String kind, String text, long now) {
        return switch (kind) {
            case "leave" -> parseLeave(text, now);
            case "space" -> parseSpace(text, now);
            case "eligibility" -> parseEligibility(text, false);
            case "todo" -> parseTodo(text, now);
            default -> parseRepair(text, now);
        };
    }

    static ObjectNode parseOnline(String kind, String text, long now) {
        return "eligibility".equals(kind) ? parseEligibility(text, true) : parse(kind, text, now);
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

    private static ObjectNode parseEligibility(String text, boolean online) {
        ObjectNode slots = HttpSupport.json.createObjectNode();
        ArrayNode courses = slots.putArray("courses");
        Matcher pair = (online ? ONLINE_COURSE_PAIR : COURSE_PAIR).matcher(text);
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
        Pattern rankPattern = online ? ONLINE_RANK : RANK;
        Pattern combinedPattern = online ? ONLINE_COMPREHENSIVE_RANK : COMPREHENSIVE_RANK;
        Matcher rank = rankPattern.matcher(combinedPattern.matcher(text).replaceAll(" "));
        if (rank.find()) slots.put("rankPercent", number(rank.group(1)));
        Matcher combined = combinedPattern.matcher(text);
        if (combined.find()) slots.put("comprehensiveRankPercent", number(combined.group(1)));
        String facts = text.replaceAll("[\\s\\p{Cf}]", "");
        Pattern proofNegative = online ? Pattern.compile(
            "(?:没有|没|暂无|尚无|无|不具备|不具有|缺少|未提供)"
                + "[\\p{IsHan}A-Za-z0-9·_-]{0,16}(?:证明|材料)"
                + "|(?:证明|材料)(?:没有|暂无|无|不具备|未提供|缺少)") : NO_PROOF;
        Pattern proofPositive = online ? Pattern.compile(
            "(?:已有|有|持有|具备|具有|已提供|提供了)"
                + "[\\p{IsHan}A-Za-z0-9·_-]{0,16}(?:证明|材料)"
                + "|(?:证明|材料)(?:齐全|已有|具备|已提供|提供)") : HAS_PROOF;
        if (proofNegative.matcher(facts).find())
            slots.put("exceptionalEvidence", false);
        else if (proofPositive.matcher(facts).find())
            slots.put("exceptionalEvidence", true);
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

    static boolean mentionsTime(String text) {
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

}
