package campus.agent;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class AgentWorkflowPolicyTest {
    private static final ObjectMapper JSON=new ObjectMapper();
    private static final long NOW=1_800_000_000L;

    private static AgentWorkflowPolicy.Validated plan(String json,Map<String,Object> context)throws Exception{
        return AgentWorkflowPolicy.plan(JSON.readTree(json),NOW,context);
    }
    private static String leave(String extra,boolean exam)throws Exception{
        var n=JSON.createObjectNode().put("kind","leave").put("course","高等数学")
            .put("startsAt",NOW+86400).put("endsAt",NOW+90000).put("reason","illness").put("exam",exam);
        return n.setAll((com.fasterxml.jackson.databind.node.ObjectNode)JSON.readTree(extra)).toString();
    }

    @Test void leaveBuildsCitedDraftWithoutInventingAnApprover()throws Exception{
        var plan=plan(leave("{}",true),Map.of());
        assertEquals("leave",plan.kind());
        assertEquals("awaiting_confirmation",plan.result().get("status"));
        assertTrue(plan.citations().stream().anyMatch(x->x.get("clauseId").equals("B053-023")));
        assertTrue(plan.citations().stream().anyMatch(x->x.get("clauseId").equals("B053-024")));
        assertTrue(plan.result().get("approver").toString().contains("具体接收人"));
        assertEquals(4,plan.trace().size());
    }

    @Test void leaveConflictBlocksConfirmationInsteadOfSilentlyBooking()throws Exception{
        var plan=plan(leave("{}",false),Map.of("scheduleConflict",true,"scheduleConflictItem",Map.of("title","已有课程")));
        assertEquals(true,plan.result().get("confirmationBlocked"));
        assertEquals("blocked",((List<Map<String,Object>>)plan.trace()).get(0).get("status"));
    }

    @Test void naturalSpaceQueryProducesStableVenuePickAndRoute()throws Exception{
        var body=JSON.createObjectNode().put("kind","space").put("query","找空闲教室")
            .put("startsAt",NOW+86400).put("endsAt",NOW+90000);
        var plan=plan(body.toString(),Map.of());
        assertEquals("classroom",plan.result().get("purpose"));
        var selected=(Map<?,?>)plan.result().get("selected");
        assertTrue(selected.get("venuePick").toString().startsWith("VenuePick_"));
        assertTrue(selected.get("mapPath").toString().contains("view=3d"));
        assertEquals(3,((List<?>)plan.result().get("candidates")).size());
        var window=plan(JSON.createObjectNode().put("kind","space").put("query","找个办事窗口")
            .put("startsAt",NOW+86400).put("endsAt",NOW+90000).toString(),Map.of());
        assertEquals("service_window",window.result().get("purpose"));
        assertEquals("demo-window-directory",((List<Map<String,Object>>)window.citations()).get(0).get("clauseId"));
    }

    @Test void longSpaceQueryKeepsDraftTitleWithinJdbcLimitAndEncodesMapPath()throws Exception{
        String query="找空闲教室"+"x".repeat(195);
        var body=JSON.createObjectNode().put("kind","space").put("query",query)
            .put("startsAt",NOW+86400).put("endsAt",NOW+90000);
        var plan=plan(body.toString(),Map.of());
        assertTrue(plan.title().length()<=160);
        var selected=(Map<?,?>)plan.result().get("selected");
        String path=selected.get("mapPath").toString();
        assertTrue(path.contains("%E5"),path);
        assertFalse(path.contains("from=南教楼"),path);
    }

    @Test void twoHundredCharacterSpaceQuerySurvivesPreviewAndConfirm()throws Exception{
        String query="找空闲教室"+"静".repeat(195);
        assertEquals(200,query.length());
        try(var db=new AgentWorkflowServiceContractTest.WorkflowDb()){
            var draft=db.preview(query);
            assertEquals("draft",draft.get("state"));
            assertEquals(1,draft.get("revision"));
            var saved=db.confirm(draft);
            assertEquals(draft.get("id"),saved.get("id"));
            assertEquals("submitted",saved.get("state"));
            assertEquals(2,saved.get("revision"));
            assertEquals(query,((com.fasterxml.jackson.databind.JsonNode)saved.get("input")).path("query").asText());
            var todo=db.onlyTodo();
            assertEquals(saved.get("taskId"),todo.get("task_id"));
            assertEquals("核对并跟进："+saved.get("title"),todo.get("title"));
            assertEquals(160,todo.get("title").toString().length());
            assertEquals(db.start,todo.get("due_at"));
        }
    }

    @Test void preferredVenueIsFirstForServiceWindowAsWellAsClassroom()throws Exception{
        var service=JSON.createObjectNode().put("kind","space").put("query","找办事窗口")
            .put("purpose","service_window").put("preferredVenue","南教楼")
            .put("startsAt",NOW+86400).put("endsAt",NOW+90000);
        var servicePlan=plan(service.toString(),Map.of());
        assertEquals("南教楼",((Map<?,?>)((List<?>)servicePlan.result().get("candidates")).get(0)).get("venue"));
        var classroom=JSON.createObjectNode().put("kind","space").put("query","找空闲教室")
            .put("preferredVenue","图书馆东馆").put("startsAt",NOW+86400).put("endsAt",NOW+90000);
        var classroomPlan=plan(classroom.toString(),Map.of());
        assertEquals("图书馆东馆",((Map<?,?>)((List<?>)classroomPlan.result().get("candidates")).get(0)).get("venue"));
    }

    @Test void blockedPreferredVenueIsFilteredRatherThanIgnored()throws Exception{
        var body=JSON.createObjectNode().put("kind","space").put("query","图书馆东馆空教室")
            .put("preferredVenue","图书馆东馆").put("startsAt",NOW+86400).put("endsAt",NOW+90000);
        var plan=plan(body.toString(),Map.of("blockedVenues",List.of("图书馆东馆")));
        var candidates=(List<Map<String,Object>>)plan.result().get("candidates");
        assertTrue(candidates.stream().noneMatch(x->x.get("venue").equals("图书馆东馆")));
    }

    @Test void eligibilityUsesTheExactPublishedGpaFormulaAndTopThirtyBranch()throws Exception{
        var body=JSON.createObjectNode().put("kind","eligibility").put("requiredCredits",20)
            .put("grade",3).put("rankPercent",25).put("comprehensiveRankPercent",28)
            .put("exceptionalEvidence",true).put("basicConditions",true);
        var courses=JSON.createArrayNode();
        courses.add(JSON.createObjectNode().put("credits",2).put("score",92));
        courses.add(JSON.createObjectNode().put("credits",3).put("score",64));
        body.set("courses",courses);
        var plan=plan(body.toString(),Map.of());
        assertEquals(5.0,((Number)plan.result().get("calculatedCredits")).doubleValue(),1e-9);
        assertEquals(2.2,((Number)plan.result().get("gpa")).doubleValue(),1e-9);
        assertEquals(true,plan.result().get("eligibleForApplication"));
        assertEquals(false,((List<Map<String,Object>>)plan.result().get("checklist")).get(0).get("status").equals("pass"));
        assertTrue(plan.citations().stream().anyMatch(x->x.get("clauseId").equals("grant-1")));
    }

    @Test void eligibilityRejectsTheExceptionalBranchWithoutEvidence()throws Exception{
        var body=JSON.createObjectNode().put("kind","eligibility").put("requiredCredits",2)
            .put("grade",2).put("rankPercent",20).put("comprehensiveRankPercent",15)
            .put("exceptionalEvidence",false).put("basicConditions",true);
        body.set("courses",JSON.createArrayNode().add(JSON.createObjectNode().put("credits",2).put("score",90)));
        var plan=plan(body.toString(),Map.of());
        assertEquals(false,plan.result().get("eligibleForApplication"));
    }

    @Test void exactSchemaAndBoundsFailClosed()throws Exception{
        for(String bad:List.of(
            "{\"kind\":\"leave\",\"course\":\"x\",\"startsAt\":1800086400,\"endsAt\":1800090000,\"reason\":\"illness\",\"exam\":true,\"owner\":\"other\"}",
            "{\"kind\":\"space\",\"query\":\"教室\",\"startsAt\":1,\"endsAt\":2}",
            "{\"kind\":\"space\",\"query\":\"教室\",\"startsAt\":1800086400,\"endsAt\":1800090000,\"preferredVenue\":\"未登记\"}",
            "{\"kind\":\"eligibility\",\"courses\":[],\"requiredCredits\":2,\"grade\":2,\"rankPercent\":10,\"comprehensiveRankPercent\":10,\"exceptionalEvidence\":false,\"basicConditions\":true}",
            "[]","null"
        ))assertThrows(IllegalArgumentException.class,()->plan(bad,Map.of()),bad);
    }

    @Test void todoAndRepairAreLocalOnlyAndAcceptSingleExplicitReminderTime() throws Exception {
        var todo = plan(JSON.createObjectNode().put("kind", "todo").put("title", "补交材料").toString(), Map.of());
        assertEquals("todo", todo.kind());
        assertTrue(todo.result().get("boundary").toString().contains("不会替用户向第三方"));
        var repair = plan(JSON.createObjectNode().put("kind", "repair").put("location", "南教楼")
            .put("description", "空调无法启动").toString(), Map.of());
        assertEquals("repair", repair.kind());
        assertTrue(repair.result().get("boundary").toString().contains("不会提交至物业或学校报修系统"));
        var single = plan(JSON.createObjectNode().put("kind", "todo")
            .put("title", "补交材料").put("startsAt", NOW + 3600).toString(), Map.of());
        assertEquals("todo", single.kind());
        assertFalse(single.input().has("endsAt"));
        assertThrows(IllegalArgumentException.class, () -> plan(JSON.createObjectNode().put("kind", "todo")
            .put("title", "补交材料").put("endsAt", NOW + 3600).toString(), Map.of()));
    }
}
