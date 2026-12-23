package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.util.List;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class StudyMatchTest {
    private static final List<String> TOPICS = List.of("boundary", "containment", "travel", "literature");

    @Test void onlySingleStudyTopicsMaySuggestPeerWindows() {
        for (String topic : TOPICS) {
            String title = StudyMatch.title(topic);
            assertEquals(topic, StudyMatch.peerTopic(title));
            for (String suffix : List.of("上 机", "必须到场", "实操", "报名考试", "签到", "线下限定", "需本人到场", "须到场",
                                        "必须现场参加", "仅限现场", "现场必修", "到场打卡", "线下考勤"))
                assertEquals("", StudyMatch.peerTopic(title + suffix));
        }
        for (String title : List.of("体育馆", "文献检索和时间边界", "不讲文献检索", "转场视频", "文献检索".repeat(45)))
            assertEquals("", StudyMatch.peerTopic(title));
        assertEquals("", StudyMatch.peerTopic(null));
    }

    private static void only(String expected, String title) {
        for (String topic : TOPICS) {
            String reason = StudyMatch.reason(topic, title);
            assertEquals(topic.equals(expected), !reason.isEmpty(), topic + " / " + title);
            if (!reason.isEmpty()) {
                assertTrue(reason.contains("请核对"));
                assertTrue(reason.length() <= 28);
            }
        }
    }

    @Test void suggestionsRoundTripAndNeverMergeTwoTopics() {
        for (String first : TOPICS) {
            String title = StudyMatch.title(first);
            only(first, title);
            for (String second : TOPICS) {
                if (!first.equals(second)) only("", title + "与" + StudyMatch.title(second));
            }
            for (String unknown : new String[]{"other", "", "all", null}) {
                assertEquals("", StudyMatch.reason(unknown, title));
                assertEquals("", StudyMatch.title(unknown));
            }
        }
    }

    @Test void preciseSynonymsSupplyShortEvidence() {
        for (String s : List.of("时间区间的边界", "两时段首尾相接", "时段相接专题", "半开区间入门", "区间端点相等时如何判断", "首尾相接算冲突吗"))
            only("boundary", s);
        for (String s : List.of("区间包含专题", "时段的嵌套判断", "嵌套区间练习", "长时段套短时段"))
            only("containment", s);
        for (String s : List.of("转场预留时间", "换场所需时间", "步行耗时估算", "换教室的时间", "路程用时练习"))
            only("travel", s);
        for (String s : List.of("检索学术论文", "文献搜索", "查找期刊", "学术数据库检索", "文　献 检\u200b索工作坊"))
            only("literature", s);
        assertEquals("标题提及“步行耗时”，请核对活动内容。", StudyMatch.reason("travel", "东楼 15 分钟步行耗时估算"));
    }

    @Test void negationOrAmbiguityNeedsHumanReview() {
        for (String s : List.of("时间边界和包含关系", "区间包含及端点相等", "时段嵌套与换场", "文献检索和转场时间",
            "不 讲文献检索", "非区间包含", "没讲时间边界", "排 除转场时间", "文献检索已取消", "跳过步行用时",
            "未\u200b涉及时段包含", "ＮＯＴ 文献检索", "课程包含音乐", "剪辑里的转场时间",
            "除时间边界以外", "时间边界及包含", "区间包含与检索"))
            only("", s);
    }

    @Test void genericWordsLocationsAndNumbersNeverSuffice() {
        for (String title : new String[]{null, "", "  ", "图书馆 15 分钟", "阅览室到操场 600 米", "14:00—15:00 15:00—16:00",
            "文献精读", "论文写作", "检索", "关键词检索", "时间管理", "排期判断", "区间重叠", "包含关系", "首尾相接",
            "边界", "转场", "步行去图书馆", "文献检索" + "甲".repeat(157)})
            only("", title);
    }
}
