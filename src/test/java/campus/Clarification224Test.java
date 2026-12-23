package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class Clarification224Test {
    @Test void literalQuoteCanStillIgnoreNegation() {
        var result=HelpDiagnosis.contrast("时间不冲突，换教室要七分钟",true,raw->
            new HelpDiagnosis.Reply("""
              {"first":"boundary","second":"travel","evidence":"冲突","alternative":"换教室"}
              """,()->{}));
        assertEquals("travel",result.get("topic"));
        assertEquals("rule",result.get("mode"));
        assertEquals(true,result.get("clarify"));
        assertEquals("boundary",result.get("yes"));
        assertEquals("travel",result.get("no"));
    }

    @Test void rangesAndInsufficientContext() {
        assertEquals("containment",HelpDiagnosis.rules("时间 08:00-11:30 和 09:00-10:00").get("topic"));
        assertEquals("boundary",HelpDiagnosis.rules("时间 08:00-09:00 和 09:00-11:00").get("topic"));
        for(String text:new String[]{"今天步行了多久","时间 23:00-01:00 和 00:30-01:00",
                "时间 10:00-11:00 和明天 11:00-12:00","时间 09:00-10:00 10:00-11:00 11:00-12:00"})
            assertEquals("manual",HelpDiagnosis.rules(text).get("mode"));
    }
}
