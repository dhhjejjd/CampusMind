package campus.community;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import campus.infra.ModelService;
import campus.infra.Values;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.net.http.*;
import java.sql.Connection;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import static campus.booking.Workflow.validate;
import static campus.infra.HttpSupport.json;
import static campus.infra.Jdbc.db;

public final class PlanAssistant {
    private static final Set<String> THEMES=Set.of("阅读交流","校园讲座","体育体验","社团招新","摄影展览");
    private static final String MODEL=ModelService.model();
    private static final HttpClient HTTP=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).followRedirects(HttpClient.Redirect.NEVER).build();
    private static final Map<String,Object> LINES=Map.of("type","array","items",Map.of("type","string"),"minItems",1,"maxItems",3);
    private static final Map<String,Object> SCHEMA=Map.of("type","object","properties",Map.of("agenda",LINES,"materials",LINES,"tasks",LINES),"required",List.of("agenda","materials","tasks"),"additionalProperties",false);

    private static void error(HttpServletResponse res,int status,String msg)throws IOException{
        res.setStatus(status);HttpSupport.output(res,Map.of("error",msg));
    }
    private static boolean owner(Connection c,Identity.User user,int id)throws Exception{
        return user.role().equals("club")&&!Jdbc.rows(c,"SELECT id FROM events WHERE id=? AND owner=? AND phase NOT IN ('ended','cancelled')",id,user.effective()).isEmpty();
    }
    private static Map<String,List<String>> validate(JsonNode node){
        if(node==null||!node.isObject()||node.size()!=3)throw new IllegalStateException();
        var draft=new LinkedHashMap<String,List<String>>();
        for(String key:List.of("agenda","materials","tasks")){
            var arr=node.path(key);
            if(!arr.isArray()||arr.isEmpty()||arr.size()>3)throw new IllegalStateException();
            var items=new ArrayList<String>();
            for(var item:arr){
                if(!item.isTextual()||item.asText().isBlank()||item.asText().length()>110)throw new IllegalStateException();
                items.add(item.asText().strip());
            }
            draft.put(key,items);
        }
        return draft;
    }
    public static void serve(HttpServletRequest req,HttpServletResponse res)throws IOException{
        res.setHeader("Cache-Control","private,no-store");
        if(!req.getMethod().equals("POST")){error(res,405,"请使用表单提交");return;}
        long clock=System.nanoTime();
        String run=null,state="failed";int tokens=0;boolean recorded=false;
        CompletableFuture<HttpResponse<String>> future=null;
        try{
            run=UUID.fromString(Objects.toString(req.getParameter("run"),"")).toString();
            int event=Integer.parseInt(req.getParameter("event"));
            String op=Objects.toString(req.getParameter("op"),"generate");
            String theme=req.getParameter("theme");int people;
            try(var c=db(req,"primary")){
                c.setTransactionIsolation(Connection.TRANSACTION_READ_COMMITTED);c.setAutoCommit(false);
                var user=Identity.identify(c,req);
                if(user.uid().isEmpty()){error(res,401,"请先登录");return;}
                if(!owner(c,user,event)){error(res,403,"仅有筹备权限的主办方可用");return;}
                if(op.equals("cancel")){
                    Jdbc.change(c,"UPDATE ai_plan_runs SET state='cancelled' WHERE run_id=? AND actor=? AND event_id=? AND state='running'",run,user.uid(),event);
                    c.commit();HttpSupport.output(res,Map.of("cancelRequested",true));return;
                }
                if(!op.equals("generate")||theme==null||!THEMES.contains(theme)){error(res,400,"请选择支持的主题");return;}
                people=Integer.parseInt(req.getParameter("people"));if(people<1||people>10000){error(res,400,"人数范围为 1 到 10000");return;}
                Jdbc.rows(c,"SELECT uid FROM identities WHERE uid=? FOR UPDATE",user.uid());
                long now=Values.now();
                Jdbc.change(c,"DELETE FROM ai_plan_runs WHERE started<?",now-30L*86400);
                if(!Jdbc.rows(c,"SELECT run_id FROM ai_plan_runs WHERE run_id=?",run).isEmpty()){error(res,409,"该生成请求已使用，请查看当前结果");return;}
                if(Jdbc.rows(c,"SELECT run_id FROM ai_plan_runs WHERE actor=? AND started>?",user.uid(),now-600).size()>=8){error(res,429,"十分钟内最多生成八次，可继续手工编辑");return;}
                Jdbc.change(c,"INSERT INTO ai_plan_runs(run_id,actor,event_id,model_name,state,started) VALUES(?,?,?,?,'running',?)",run,user.uid(),event,MODEL,now);
                c.commit();recorded=true;
            }
            String prompt="你为大学社团拟定待审核的中文活动策划草稿。主题："+theme+"。预计 "+people+" 人。agenda、materials、tasks 各提供1至3个具体短句，每句少于45字。仅写建议；设备及人员均待确认。不要声称已预约、审批、通知或签到。";
            int timeout=Math.max(5,Math.min(120,Integer.getInteger("campus.modelTimeoutSeconds",90)));
            var body=Map.of("model",MODEL,"prompt",Identity.safePrompt(prompt),"format",SCHEMA,"stream",false,"options",Map.of("temperature",0.2,"num_predict",360,"num_ctx",2048));
            var request=HttpRequest.newBuilder(ModelService.generationEndpoint()).timeout(Duration.ofSeconds(timeout)).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(HttpSupport.json.writeValueAsString(body))).build();
            future=HTTP.sendAsync(request,HttpResponse.BodyHandlers.ofString());
            while(!future.isDone()){
                try{future.get(1,TimeUnit.SECONDS);}catch(TimeoutException pending){
                    try(var c=db(req,"primary")){
                        if(!owner(c,Identity.identify(c,req),event)){state="denied";error(res,403,"筹备权限已变更");return;}
                        if(Jdbc.rows(c,"SELECT run_id FROM ai_plan_runs WHERE run_id=? AND state='running'",run).isEmpty()){state="cancelled";error(res,409,"生成已取消");return;}
                    }
                }
            }
            var reply=future.get();
            if(reply.statusCode()!=200){error(res,503,"本机模型不可用，可继续手工填写或使用本地规则");return;}
            var envelope=HttpSupport.json.readTree(reply.body());
            if(!envelope.path("done").asBoolean()||"length".equals(envelope.path("done_reason").asText()))throw new IllegalStateException();
            var draft=validate(HttpSupport.json.readTree(envelope.path("response").asText()));
            tokens=envelope.path("eval_count").asInt();
            try(var c=db(req,"primary")){
                if(!owner(c,Identity.identify(c,req),event)){state="denied";error(res,403,"筹备权限已变更");return;}
                try(var stmt=Jdbc.query(c,"UPDATE ai_plan_runs SET state='complete',elapsed_ms=?,output_tokens=? WHERE run_id=? AND state='running'",TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-clock),tokens,run)){
                    if(stmt.executeUpdate()!=1){state="cancelled";error(res,409,"生成已取消");return;}
                }
            }
            state="complete";HttpSupport.output(res,Map.of("draft",draft,"model",MODEL,"run",run,"outputTokens",tokens,"elapsedMs",TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-clock)));
        }catch(IllegalArgumentException ex){error(res,400,"请检查人数、主题和请求编号");}
        catch(SecurityException ex){state="denied";error(res,403,"当前身份无法使用");}
        catch(Exception ex){error(res,503,"模型超时或返回不可用，可重试或继续手工填写");}
        finally{
            if(future!=null&&!future.isDone())future.cancel(true);
            if(recorded&&!state.equals("complete"))try(var c=db(req,"primary")){
                Jdbc.change(c,"UPDATE ai_plan_runs SET state=?,elapsed_ms=? WHERE run_id=? AND state='running'",state,TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-clock),run);
            }catch(Exception ignored){}
        }
    }
}
