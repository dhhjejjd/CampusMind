package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class Routing283Test {
    @Test void deterministicRelationsDoNotSendPrompts() {
        for (String[] example : new String[][] {
            {"值班早五分钟开始，比课晚五分钟结束，冲突吗","containment"},
            {"短课整段落在讲座期间，怎么算","containment"},
            {"报名选绘画即可，选书法也行，同时选也行，这个条件怎么表达","or"},
            {"上课前空档二十分钟，换乘后余量呢","travel"}}) {
            var result=HelpDiagnosis.hybrid(example[0],true,q->fail("unexpected inference"));
            var row=(Map<?,?>)((List<?>)result.get("candidates")).get(0);
            assertEquals(example[1],row.get("key"));
            assertTrue(example[0].contains(row.get("evidence").toString()));
        }
    }
    @Test void stopMessagesAndUnresolvedSlotsCannotBecomeDecisions() {
        for (String text : List.of("停止分析，时间 10:00-11:00 和 10:20-10:40","我不问转场，只想查地点",
                "取消求助，预约两端各多十分钟","连续四节课的第三节再排测试"))
            assertEquals("manual",HelpDiagnosis.hybrid(text,true,t->fail("unexpected inference")).get("mode"));
    }
    @Test void negativeFiltersRequireClarificationBeforeAnyDispatch() {
        for (String text : List.of("文献检索不要求同时满足两个关键词","筛选并非任意一个标签即可","查询不接受二选一")) {
            var expected=HelpDiagnosis.enhancedRules(text);
            assertEquals("manual",expected.get("mode"));
            assertEquals(expected,HelpDiagnosis.hybrid(text,false,t->fail("no consent")));
            assertEquals(expected,HelpDiagnosis.hybrid(text,true,t->{throw new java.io.IOException();}));
            assertEquals(expected,HelpDiagnosis.hybrid(text,true,t->fail("unnecessary inference")));
        }
    }
    @Test void networkFailureFallsBackToSameLocalDecision() {
        for (String text : List.of("文献检索的查询怎么写","课程冲突和转场怎么判断","如何判断预约时间冲突")) {
            var expected=HelpDiagnosis.enhancedRules(text);
            assertEquals(expected,HelpDiagnosis.hybrid(text,true,t->{throw new java.io.IOException();}));
            assertEquals(expected,HelpDiagnosis.hybrid(text,false,t->fail("no consent")));
        }
    }
}
