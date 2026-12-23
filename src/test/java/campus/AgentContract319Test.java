package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import com.fasterxml.jackson.databind.JsonNode;
import java.io.IOException;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class AgentContract319Test {
    private static final Map<String,String> TOOLS=Map.of(
        "events","活动查询","schedule","已确认行程","waiting","候补状态","available","可选活动");
    private static final List<String> DATES=List.of("不限","今天","明天","后天","未来七天");

    private static JsonNode json(String text)throws Exception{return Api.json.readTree(text);}

    @Test void studentIntentAcceptsTheExactContract()throws Exception {
        var choice=StudentIntent.checkedIntent("明天推荐摄影活动",json("""
            {"tool":"recommend","keyword":"摄影"}
            """));
        assertEquals("recommend",choice.tool());
        assertEquals("摄影",choice.keyword());
        assertEquals("find",StudentIntent.checkedIntent("找活动",json("""
            {"tool":"find","keyword":""}
            """)).tool());
        String boundary="活".repeat(60);
        assertEquals(boundary,StudentIntent.checkedIntent(boundary,json(
            "{\"tool\":\"find\",\"keyword\":\""+boundary+"\"}")).keyword());
    }

    @Test void studentIntentRejectsProtocolDrift()throws Exception {
        for(String bad:List.of(
            "{\"tool\":\"find\",\"keyword\":\"摄影\",\"extra\":true}",
            "{\"tool\":\"find\"}",
            "{\"tool\":\"remove\",\"keyword\":\"\"}",
            "{\"tool\":\"find\",\"keyword\":5}",
            "{\"tool\":\"find\",\"keyword\":null}",
            "[]","null")) {
            assertThrows(IOException.class,()->StudentIntent.checkedIntent("找摄影活动",json(bad)),bad);
        }
        assertThrows(IOException.class,()->StudentIntent.checkedIntent("找摄影活动",json("""
            {"tool":"find","keyword":"篮球"}
            """)));
        String longWord="活".repeat(61);
        assertThrows(IOException.class,()->StudentIntent.checkedIntent(longWord,json(
            "{\"tool\":\"find\",\"keyword\":\""+longWord+"\"}")));
    }

    @Test void studentIntentDowngradesNegationAndCompoundWrites()throws Exception {
        var denied=StudentIntent.checkedIntent("不要帮我报名摄影活动",json("""
            {"tool":"join","keyword":"摄影活动"}
            """));
        assertEquals("unknown",denied.tool());
        var compound=StudentIntent.checkedIntent("报名并且确认摄影活动",json("""
            {"tool":"join","keyword":"摄影活动"}
            """));
        assertEquals("unknown",compound.tool());
    }

    @Test void readPlanIsRevalidatedAndCanonicalized()throws Exception {
        var valid=StudentChat.checkedPlanNode(json("""
            {"tool":"reference","keyword":"摄影","day":"tomorrow","position":2}
            """));
        assertNotNull(valid);
        assertEquals(4,valid.size());
        assertEquals("reference",valid.path("tool").asText());
        assertEquals("摄影",valid.path("keyword").asText());
        assertEquals("tomorrow",valid.path("day").asText());
        assertEquals(2,valid.path("position").asInt());
        for(String bad:List.of(
            "{\"tool\":\"catalog\",\"keyword\":\"\",\"day\":\"any\",\"position\":0,\"extra\":true}",
            "{\"tool\":\"catalog\",\"keyword\":\"\",\"day\":\"any\"}",
            "{\"tool\":\"write\",\"keyword\":\"\",\"day\":\"any\",\"position\":0}",
            "{\"tool\":\"catalog\",\"keyword\":7,\"day\":\"any\",\"position\":0}",
            "{\"tool\":\"catalog\",\"keyword\":\"\",\"day\":\"yesterday\",\"position\":0}",
            "{\"tool\":\"catalog\",\"keyword\":\"\",\"day\":\"any\",\"position\":\"1\"}",
            "{\"tool\":\"catalog\",\"keyword\":\"\",\"day\":\"any\",\"position\":-1}",
            "{\"tool\":\"catalog\",\"keyword\":\"\",\"day\":\"any\",\"position\":7}",
            "[]","null")) {
            assertNull(StudentChat.checkedPlanNode(json(bad)),bad);
        }
        var longKeyword=Api.json.createObjectNode().put("tool","catalog")
            .put("keyword","活".repeat(101)).put("day","any").put("position",0);
        assertNull(StudentChat.checkedPlanNode(longKeyword));
    }

    @Test void batchTasksRequireExactUniqueReadOnlyEntries()throws Exception {
        var valid=StudentChat.checkedTasks(json("""
            {"tasks":[{"tool":"events","day":"今天"},{"tool":"waiting","day":"不限"}]}
            """),TOOLS,DATES);
        assertEquals(List.of(new StudentChat.BatchChoice("events","今天"),
            new StudentChat.BatchChoice("waiting","不限")),valid);
        for(String bad:List.of(
            "{\"tasks\":[{\"tool\":\"events\",\"day\":\"今天\"},{\"tool\":\"waiting\",\"day\":\"不限\"}],\"extra\":1}",
            "{\"tasks\":[{\"tool\":\"events\",\"day\":\"今天\"}]}",
            "{\"tasks\":[{\"tool\":\"events\",\"day\":\"今天\"},{\"tool\":\"events\",\"day\":\"今天\"}]}",
            "{\"tasks\":[{\"tool\":\"events\",\"day\":\"今天\",\"extra\":1},{\"tool\":\"waiting\",\"day\":\"不限\"}]}",
            "{\"tasks\":[{\"tool\":\"delete\",\"day\":\"今天\"},{\"tool\":\"waiting\",\"day\":\"不限\"}]}",
            "{\"tasks\":[{\"tool\":\"events\",\"day\":\"昨天\"},{\"tool\":\"waiting\",\"day\":\"不限\"}]}",
            "{\"tasks\":[{\"tool\":1,\"day\":\"今天\"},{\"tool\":\"waiting\",\"day\":\"不限\"}]}",
            "{\"tasks\":[]}",
            "{\"tasks\":{}}",
            "{\"tasks\":[{\"tool\":\"events\",\"day\":\"今天\"},{\"tool\":\"events\",\"day\":\"明天\"},{\"tool\":\"waiting\",\"day\":\"不限\"},{\"tool\":\"schedule\",\"day\":\"不限\"},{\"tool\":\"available\",\"day\":\"明天\"}]}",
            "[]","null")) {
            assertNull(StudentChat.checkedTasks(json(bad),TOOLS,DATES),bad);
        }
    }
}
