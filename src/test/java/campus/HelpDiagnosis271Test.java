package campus;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Test;

class HelpDiagnosis271Test {
    private static final HelpDiagnosis.Model NEVER = s -> fail("unexpected cloud request");

    @Test void resolveOnlyExplicitIntent() {
        for (String[] item : new String[][] {
            {"图书馆到教室要走十二分钟，下课十分钟后开会，我会迟到吗？","travel"},
            {"搜索必须同时出现两个关键词的文献","and"},
            {"筛选结果中任意一个标签就行","or"}}) {
            var out=HelpDiagnosis.hybrid(item[0], true, NEVER);
            assertEquals(item[1], TrialKey.first(out));
            assertFalse(out.containsKey("id"));
        }
        assertEquals("manual",HelpDiagnosis.hybrid("学号123456789 步行要十分钟，来得及吗",true,NEVER).get("mode"));
        assertEquals("manual",HelpDiagnosis.hybrid("检索和上课时间冲突",true,NEVER).get("mode"));
    }

    @Test void quoteFailuresAreClassifiedNotForgiven() throws Exception {
        var text="两个条件怎么查";
        String json="{\"first\":\"and\",\"second\":\"or\",\"evidence\":\"两个条件\",\"alternative\":\"杜撰\"}";
        var out=HelpDiagnosis.verifiedPair(text,json);
        assertEquals("alternative_quote",out.get("reason"));
        assertFalse(out.toString().contains("杜撰"));
        assertEquals("primary_quote",HelpDiagnosis.verifiedPair(text.replace("两个","三个"),json).get("reason"));
    }

    @Test void disagreementChecksKeyNotTopic() {
        var out=HelpDiagnosis.hybrid("文献检索用交集还是并集",true,t -> new HelpDiagnosis.Reply(
            "{\"first\":\"or\",\"second\":\"and\",\"evidence\":\"并集\",\"alternative\":\"交集\"}",()->{}));
        assertEquals(true,out.get("clarify"));
    }

    private static class TrialKey {
        static Object first(java.util.Map<String,Object> result) {
            return ((java.util.Map<?,?>)((java.util.List<?>) result.get("candidates")).get(0)).get("key");
        }
    }
}
