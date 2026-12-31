package campus.agent;

import java.time.DayOfWeek;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Resolves bounded Chinese date and clock expressions without trusting model timestamps. */
final class WorkflowTimeResolver {
    record Window(Long start, Long end, String phrase) {
        boolean usable() { return start != null; }
    }

    private record DateHit(LocalDate date, int period, int start, boolean weekday) {}
    private record Clock(int start, int end, String first, String secondPeriod, String second) {}

    private static final ZoneId CAMPUS_ZONE = ZoneId.of("Asia/Shanghai");
    private static final String WHEN = "上午|早上|清晨|中午|下午|傍晚|晚上|夜里";
    private static final String HOUR = "(?:\\d{1,2}|[零〇一二两三四五六七八九十]{1,3})";
    private static final String CLOCK = "(?:\\d{1,2}[:：]\\d{1,2}|" + HOUR
        + "\\s*(?:点|时)(?:半|\\d{1,2}分?)?)";
    private static final Pattern RANGE = Pattern.compile(
        "(?<![\\d:：])(" + CLOCK + ")\\s*(?:到|至|~|～|—|-)\\s*(" + WHEN + ")?\\s*("
            + CLOCK + ")(?![\\d:：])");
    private static final Pattern SINGLE = Pattern.compile("(?<![\\d:：])(" + CLOCK + ")(?![\\d:：])");
    private static final Pattern ISO = Pattern.compile("(?<!\\d)(20\\d{2})-(\\d{1,2})-(\\d{1,2})(?!\\d)");
    private static final Pattern MONTH = Pattern.compile(
        "(?<!\\d)(?:(\\d{4})年)?(\\d{1,2})月(\\d{1,2})(?!\\d)[日号]?");
    private static final Pattern RELATIVE = Pattern.compile("大后天|后天|明天|明早|明晚|今天|今早|今晚");
    private static final Pattern WEEKDAY = Pattern.compile("(?:周|星期|礼拜)([一二三四五六日天])");
    private static final Pattern PERIOD = Pattern.compile(WHEN);
    private static final Pattern UNRESOLVED = Pattern.compile(
        "(?:周|星期|礼拜)[一二三四五六日天](?:上午|早上|中午|下午|晚上|夜里)?|"
            + "(?:大后天|后天|明天|今天|明早|明晚|今晚)(?:上午|早上|中午|下午|晚上|夜里)?");
    private static final Pattern RELATIVE_ANCHOR = Pattern.compile(
        "(?:提前|延后|推迟|晚|早)\\s*(?:半|\\d+|[一二两三四五六七八九十]+)?\\s*(?:分钟|小时|天)|"
            + "(?:活动|会议|课程|上课|出发|开始|结束)(?:开始)?(?:之前|前)");
    private static final String DATE_TOKEN = "(?:大后天|后天|明天|今天|明早|明晚|今晚|"
        + "(?:周|星期|礼拜)[一二三四五六日天])";
    private static final Pattern DATE_ALTERNATIVE = Pattern.compile(
        DATE_TOKEN + "\\s*(?:或|或者|还是)\\s*" + DATE_TOKEN);
    private static final Pattern CLOCK_ALTERNATIVE = Pattern.compile(
        CLOCK + "\\s*(?:或|或者|还是)\\s*" + CLOCK);

    private WorkflowTimeResolver() {}

    static List<Window> windows(String text, long now) {
        String input = text == null ? "" : text;
        if (DATE_ALTERNATIVE.matcher(input).find() || CLOCK_ALTERNATIVE.matcher(input).find())
            return List.of(new Window(null, null, ""));
        var clocks = clocks(input);
        var result = new ArrayList<Window>();
        LocalDate inherited = null;
        int previousEnd = 0;
        for (Clock clock : clocks) {
            String prefix = input.substring(previousEnd, clock.start());
            DateHit hit = lastDate(prefix, now);
            if (hit != null) inherited = hit.date();
            int period = periodNear(input, Math.max(previousEnd, clock.start() - 18), clock.start());
            if (period == 0 && hit != null) period = hit.period();
            LocalDate date = hit == null ? inherited : hit.date();
            if (date == null) {
                previousEnd = clock.end();
                continue;
            }
            boolean weekday = hit != null && hit.weekday();
            int secondPeriod = period(clock.secondPeriod());
            Window window = resolve(input.substring(clock.start(), clock.end()), date, clock.first(),
                clock.second(), period, secondPeriod == 0 ? period : secondPeriod, now, weekday);
            result.add(window);
            previousEnd = clock.end();
        }
        return List.copyOf(result);
    }

    static Window periodWindow(String text, long now) {
        DateHit hit = lastDate(text == null ? "" : text, now);
        if (hit == null) return null;
        int period = hit.period() == 0 ? periodNear(text, 0, text.length()) : hit.period();
        if (period == 0) return null;
        String phrase = UNRESOLVED.matcher(text).find()
            ? UNRESOLVED.matcher(text).results().findFirst().map(match -> match.group()).orElse("") : "";
        return fixedWindow(phrase, hit.date(), period, now, hit.weekday());
    }

    static String unresolvedTemporalPhrase(String text) {
        if (text == null) return "";
        Matcher date = UNRESOLVED.matcher(text);
        if (date.find()) return date.group();
        Matcher matcher = RELATIVE_ANCHOR.matcher(text);
        return matcher.find() ? matcher.group() : "";
    }

    static boolean requiresExplicitTimeAnchor(String text) {
        return text != null && RELATIVE_ANCHOR.matcher(text).find();
    }

    static String stripTemporal(String text) {
        String value = text == null ? "" : text;
        value = RANGE.matcher(value).replaceAll(" ");
        value = SINGLE.matcher(value).replaceAll(" ");
        value = ISO.matcher(value).replaceAll(" ");
        value = MONTH.matcher(value).replaceAll(" ");
        value = RELATIVE.matcher(value).replaceAll(" ");
        value = WEEKDAY.matcher(value).replaceAll(" ");
        value = PERIOD.matcher(value).replaceAll(" ");
        return value.replaceFirst("^[\\s，,。；;：:]*(?:前|之前|以前)?", "").strip();
    }

    private static Window resolve(String phrase, LocalDate date, String first, String second,
                                  int firstPeriod, int secondPeriod, long now, boolean weekday) {
        LocalDateTime start = clock(date, first, firstPeriod);
        if (start == null) return new Window(null, null, phrase);
        if (weekday && start.atZone(CAMPUS_ZONE).toEpochSecond() <= now) start = start.plusDays(7);
        long a = start.atZone(CAMPUS_ZONE).toEpochSecond();
        if (second == null) return future(a, null, phrase, now);
        LocalDateTime finish = clock(date, second, secondPeriod);
        if (finish == null) return new Window(null, null, phrase);
        if (weekday && finish.isBefore(start)) finish = finish.plusDays(7);
        return future(a, finish.atZone(CAMPUS_ZONE).toEpochSecond(), phrase, now);
    }

    private static Window fixedWindow(String phrase, LocalDate date, int period, long now, boolean weekday) {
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
        LocalDateTime start = date.atTime(startHour, 0);
        if (weekday && start.atZone(CAMPUS_ZONE).toEpochSecond() <= now) start = start.plusDays(7);
        return future(start.atZone(CAMPUS_ZONE).toEpochSecond(),
            start.toLocalDate().atTime(endHour, 0).atZone(CAMPUS_ZONE).toEpochSecond(), phrase, now);
    }

    private static Window future(long start, Long end, String phrase, long now) {
        if (start <= now || start > now + 366 * 86400L) return new Window(null, null, phrase);
        if (end != null && (end <= start || end - start > 7 * 86400L)) return new Window(null, null, phrase);
        return new Window(start, end, phrase);
    }

    private static List<Clock> clocks(String text) {
        var result = new ArrayList<Clock>();
        var occupied = new ArrayList<int[]>();
        Matcher range = RANGE.matcher(text);
        while (range.find()) {
            result.add(new Clock(range.start(), range.end(), range.group(1), range.group(2), range.group(3)));
            occupied.add(new int[]{range.start(), range.end()});
        }
        Matcher single = SINGLE.matcher(text);
        while (single.find()) {
            boolean inside = occupied.stream().anyMatch(span -> single.start() >= span[0] && single.end() <= span[1]);
            if (!inside) result.add(new Clock(single.start(), single.end(), single.group(1), null, null));
        }
        result.sort(Comparator.comparingInt(Clock::start));
        return result;
    }

    private static DateHit lastDate(String text, long now) {
        if (text == null || text.isBlank()) return null;
        LocalDate today = Instant.ofEpochSecond(now).atZone(CAMPUS_ZONE).toLocalDate();
        var hits = new ArrayList<DateHit>();
        Matcher iso = ISO.matcher(text);
        while (iso.find()) {
            try {
                hits.add(new DateHit(LocalDate.of(Integer.parseInt(iso.group(1)), Integer.parseInt(iso.group(2)),
                    Integer.parseInt(iso.group(3))), 0, iso.start(), false));
            } catch (RuntimeException ignored) { /* Invalid dates never become slots. */ }
        }
        Matcher month = MONTH.matcher(text);
        while (month.find()) {
            try {
                int year = month.group(1) == null ? today.getYear() : Integer.parseInt(month.group(1));
                LocalDate value = LocalDate.of(year, Integer.parseInt(month.group(2)),
                    Integer.parseInt(month.group(3)));
                if (month.group(1) == null && value.isBefore(today)) value = value.plusYears(1);
                hits.add(new DateHit(value, 0, month.start(), false));
            } catch (RuntimeException ignored) { /* Invalid dates never become slots. */ }
        }
        Matcher relative = RELATIVE.matcher(text);
        while (relative.find()) {
            String token = relative.group();
            int days = token.startsWith("大后") ? 3 : token.startsWith("后") ? 2
                : token.startsWith("明") ? 1 : 0;
            int period = token.endsWith("早") ? 1 : token.endsWith("晚") ? 4 : 0;
            hits.add(new DateHit(today.plusDays(days), period, relative.start(), false));
        }
        Matcher weekday = WEEKDAY.matcher(text);
        while (weekday.find()) {
            int target = weekdayNumber(weekday.group(1));
            int current = today.getDayOfWeek().getValue();
            int delta = (target - current + 7) % 7;
            String before = text.substring(Math.max(0, weekday.start() - 3), weekday.start());
            boolean previousWeek = before.contains("上");
            LocalDate base = previousWeek ? today.minusWeeks(1) : today;
            hits.add(new DateHit(base.plusDays(delta), 0, weekday.start(), !previousWeek));
        }
        return hits.stream().max(Comparator.comparingInt(DateHit::start)).orElse(null);
    }

    private static int weekdayNumber(String value) {
        return switch (value) {
            case "一" -> 1;
            case "二" -> 2;
            case "三" -> 3;
            case "四" -> 4;
            case "五" -> 5;
            case "六" -> 6;
            default -> 7;
        };
    }

    private static int periodNear(String text, int from, int to) {
        Matcher matcher = PERIOD.matcher(text.substring(Math.max(0, from), Math.max(0, to)));
        int value = 0;
        while (matcher.find()) value = period(matcher.group());
        return value;
    }

    private static int period(String raw) {
        if (raw == null || raw.isBlank()) return 0;
        if (Pattern.compile("上午|早上|清晨").matcher(raw).find()) return 1;
        if (raw.contains("中午")) return 2;
        if (Pattern.compile("下午|傍晚").matcher(raw).find()) return 3;
        if (Pattern.compile("晚上|夜里").matcher(raw).find()) return 4;
        return 0;
    }

    private static LocalDateTime clock(LocalDate date, String raw, int period) {
        String value = raw.strip();
        String[] parts = value.split("[:：点时]", 2);
        String hourRaw = parts[0].strip();
        int hour = hourRaw.matches("\\d{1,2}") ? integer(hourRaw, 0, 23) : chineseNumber(hourRaw);
        int minute = parts.length == 1 ? 0 : minute(parts[1].replace("分", "").strip());
        if (hour < 0 || hour > 23 || minute < 0 || minute > 59) return null;
        if (period == 1 && hour > 12) return null;
        if ((period == 3 || period == 4) && hour < 12) hour += 12;
        return date.atTime(hour, minute);
    }

    private static int minute(String raw) {
        if (raw == null || raw.isBlank()) return 0;
        if ("半".equals(raw)) return 30;
        return integer(raw, 0, 59);
    }

    private static int chineseNumber(String raw) {
        int value = 0, current = 0;
        for (char ch : raw.toCharArray()) {
            if (ch == '零' || ch == '〇') continue;
            int digit = switch (ch) {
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

    private static int integer(String raw, int min, int max) {
        try {
            int value = Integer.parseInt(raw);
            return value >= min && value <= max ? value : -1;
        } catch (NumberFormatException invalid) {
            return -1;
        }
    }
}
