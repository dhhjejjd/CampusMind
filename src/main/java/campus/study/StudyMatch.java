package campus.study;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import java.text.Normalizer;
import java.util.List;
import java.util.regex.Pattern;

/** Conservative candidate retrieval from one already-public title. Never merge demands here. */
public final class StudyMatch {
    private StudyMatch() {}

    private static final Pattern SPACE = Pattern.compile("[\\s\\p{Z}\\p{Cf}]+");
    private static final Pattern EXCLUDE = Pattern.compile(
        "不|无|非|未|没|否定|勿|禁止|跳过|略过|排除|除了|除.{0,24}外|取消|撤销|暂停|停办|停讲|停开|延期|改为|拒绝|避开"
        + "|剪辑|视频转场|影视转场|镜头转场|动画转场"
        + "|(?i)(?<![a-z])(?:not|no|without|except)(?![a-z])");
    private static final String INTERVAL = "(?:时间区间|时间段|时段|区间)";
    private static final String EDGE = "(?:首尾相接|首尾衔接|端点相等|端点重合|边界相接|边界|端点|相接)";
    private static final String INSIDE = "(?:完全包含|相互包含|包含关系|包含|嵌套|内含)";

    // A weaker cue can disqualify a mixed title but cannot by itself establish a candidate.
    private record Rule(String topic, String title, Pattern positive, Pattern cue) {
        Rule(String topic, String title, String positive, String cue) {
            this(topic, title, Pattern.compile(positive), Pattern.compile(cue));
        }
    }
    private static final List<Rule> RULES = List.of(
        new Rule("boundary", "时间边界：首尾相接怎么算",
            "(?:" + INTERVAL + "|时间|排期|日程|课表)的?" + EDGE
            + "|半开区间|左闭右开区间|首尾相接(?:算|是否算)?(?:重叠|冲突)|课程首尾相接",
            EDGE + "|半开区间|左闭右开"),
        new Rule("containment", "时段包含关系答疑",
            INTERVAL + "的?" + INSIDE + "|(?:嵌套|被包含的)(?:时段|区间)|长时段套短时段|时间包含关系",
            "包含|嵌套|内含|长时段套短时段"),
        new Rule("travel", "转场时间估算练习",
            "(?:转场|换场|换教室|步行|走路|赶路|通勤|路程)(?:的|所需|预留)?(?:时间|耗时|用时|时长)",
            "转场|换场|换教室|步行|走路|赶路|通勤|路程"),
        new Rule("literature", "文献检索式练习",
            "(?:学术文献|文献|论文|期刊|学术)(?:的|数据库)?(?:检索式|检索|搜索|查找)"
            + "|(?:检索|查找|搜索)(?:学术)?(?:文献|论文|期刊)",
            "检索|文献搜索|查找论文")
    );

    public static String title(String topic) {
        for (Rule rule : RULES) if (rule.topic.equals(topic)) return rule.title;
        return "";
    }

    // Topic hint only. A matching title never grants a booking or attendance credit.
    private static final Pattern IN_PERSON = Pattern.compile(
        "整场|整节|实操|上机|实习|实训|实验|考试|比赛|考核|到场|线下|必须现场|仅限现场|现场必修|现场操作|测验|签到|考勤");
    public static boolean requiresPresence(String text) {
        String normalized = Normalizer.normalize(text, Normalizer.Form.NFKC);
        return IN_PERSON.matcher(SPACE.matcher(normalized).replaceAll("")).find();
    }

    public static String peerTopic(String title) {
        if (title == null || title.length() > 160 || requiresPresence(title)) return "";
        for (Rule rule : RULES) if (!reason(rule.topic, title).isEmpty()) return rule.topic;
        return "";
    }

    public static String reason(String topic, String title) {
        if (title == null || title.isBlank() || title.length() > 160) return "";
        String normalized = Normalizer.normalize(title, Normalizer.Form.NFKC);
        String text = SPACE.matcher(normalized).replaceAll("");
        if (EXCLUDE.matcher(normalized).find() || EXCLUDE.matcher(text).find()) return "";
        String evidence = "";
        for (Rule rule : RULES) {
            var match = rule.positive.matcher(text);
            if (rule.topic.equals(topic)) {
                if (!match.find()) return "";
                evidence = match.group();
            } else if (match.find() || rule.cue.matcher(text).find()) {
                return "";
            }
        }
        return evidence.isEmpty() ? "" : "标题提及“" + evidence + "”，请核对活动内容。";
    }
}
