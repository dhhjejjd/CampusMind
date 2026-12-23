package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class Diagnosis297Test {
    @Test void wrongSubjectDespiteExactQuotation() {
        for (var row : new String[][]{
                {"文献检索怎么做","文献","travel","boundary"},
                {"课程排期怎么算","课程","and","or"}}) {
            String response="""
                {"first":"%s","second":"%s","evidence":"%s","alternative":"%s"}
                """.formatted(row[2],row[3],row[1],row[1]);
            var result=HelpDiagnosis.hybrid(row[0],true,t->new HelpDiagnosis.Reply(response,()->fail("invalid receipt")));
            assertEquals("domain_mismatch",result.get("reason"));
            assertEquals("manual",result.get("mode"));
            assertEquals("",result.get("evidence"));
        }
        var legacy=HelpDiagnosis.analyze("课程排期怎么算",true,t->new HelpDiagnosis.Reply(
            "{\"topic\":\"literature\",\"evidence\":\"课程\"}",()->fail("invalid receipt")));
        assertEquals("manual",legacy.get("mode"));
    }

    @Test void alternativeCandidateCannotCrossIntoAnotherDomain() {
        var result=HelpDiagnosis.hybrid("文献检索怎么做",true,t->new HelpDiagnosis.Reply(
            "{\"first\":\"boundary\",\"second\":\"travel\",\"evidence\":\"文献\",\"alternative\":\"文献\"}",
            ()->fail("invalid receipt")));
        assertEquals("domain_mismatch",result.get("reason"));
        assertEquals("manual",result.get("mode"));
    }

    @Test void genericLookupDoesNotVetoATimetable() {
        var result=HelpDiagnosis.analyze("查询时间能否赶到",true,t->new HelpDiagnosis.Reply(
            "{\"topic\":\"travel\",\"evidence\":\"赶到\"}",()->{}));
        assertEquals("cloud",result.get("mode"));
    }

    @Test void conflictingCloudSuggestionDoesNotAcknowledge() {
        var calls = new java.util.concurrent.atomic.AtomicInteger();
        var result=HelpDiagnosis.contrast("15点下课后换楼会迟到吗",true,t->new HelpDiagnosis.Reply(
            "{\"first\":\"boundary\",\"second\":\"travel\",\"evidence\":\"换楼\",\"alternative\":\"换楼\"}",
            calls::incrementAndGet));
        assertTrue(result.containsKey("clarify"));
        assertEquals(0,calls.get());
    }

    @Test void stopAppliesBeforeEitherTransport() {
        HelpDiagnosis.Model never=t->fail("withdrawn input");
        for (var text:new String[]{"停止 分析，帮我检索论文","别再分析这次课表","不允许分析这次预约","请不要再分析我的论文","停止，分析这次课表"}) {
            assertEquals("manual",HelpDiagnosis.analyze(text,true,never).get("mode"));
            assertEquals("manual",HelpDiagnosis.hybrid(text,true,never).get("mode"));
            assertEquals("manual",HelpDiagnosis.contrast(text,true,never).get("mode"));
        }
    }
}
