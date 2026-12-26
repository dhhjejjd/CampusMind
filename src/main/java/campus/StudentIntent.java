package campus;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.ModelService;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.Semaphore;
import static campus.infra.Jdbc.db;

public final class StudentIntent {
    private static final Semaphore SLOTS=new Semaphore(1);
    private static final Set<String> TOOLS=Set.of("find","recommend","mine","invites","waiting","detail","ticket","join","cancel","confirm","unknown");
    private static final HttpClient CLIENT=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();
    public record IntentChoice(String tool,String keyword){}
    public static IntentChoice checkedIntent(String q,JsonNode intent)throws IOException{
        // The provider schema is advisory. Enforce the contract again before
        // any lookup so malformed, prompt-injected or multi-intent output is
        // always reduced to the safe shortcut path.
        if(!intent.isObject()||intent.size()!=2||!intent.has("tool")||!intent.has("keyword")
                ||!intent.get("tool").isTextual()||!intent.get("keyword").isTextual())throw new IOException();
        String tool=intent.get("tool").asText(),word=intent.get("keyword").asText();
        if(!TOOLS.contains(tool)||word.length()>60||(!word.isBlank()&&!q.contains(word)))throw new IOException();
        String normalized=q.replaceAll("\\s+","");
        if(normalized.matches(".*(不要|别|停止|取消分析|只是问问|怎么操作).*(查询|推荐|报名|取消|确认|加入).*"))tool="unknown";
        if((normalized.contains("并且")||normalized.contains("同时")||normalized.contains("以及"))
                &&normalized.matches(".*(报名|取消|确认|加入).*(报名|取消|确认|加入).*"))tool="unknown";
        return new IntentChoice(tool,q.contains(word)&&word.length()<=60?word:"");
    }
    private static void error(HttpServletResponse res,int code,String s)throws IOException{res.setStatus(code);HttpSupport.output(res,Map.of("error",s));}
    public static void serve(HttpServletRequest req,HttpServletResponse res)throws IOException{
        res.setHeader("Cache-Control","private,no-store");
        if(!"POST".equals(req.getMethod())){error(res,405,"请提交一句活动需求");return;}
        boolean acquired=false;
        try{
            try(var c=db(req,"primary")){if(!Identity.identify(c,req).role().equals("student")){error(res,403,"需要学生身份");return;}}
            String q=Objects.toString(req.getParameter("q"),"").strip();
            if(Identity.CREDENTIAL.matcher(q).find()){error(res,400,"请勿向助手发送签到码或登录凭证");return;}
            if(q.isBlank()||q.length()>160){error(res,400,"问题限 1 至 160 字");return;}
            acquired=SLOTS.tryAcquire();if(!acquired){error(res,429,"模型忙，请使用快捷操作");return;}
            var schema=Map.of("type","object","properties",Map.of("tool",Map.of("type","string","enum",TOOLS),"keyword",Map.of("type","string")),"required",List.of("tool","keyword"),"additionalProperties",false);
            var body=Map.of("model",ModelService.model(),"stream",false,"format",schema,"system","你是校园活动意图分类器。tool为单一意图。mine是我的日程，waiting是我的候补，invites是待确认邀请。keyword只提取原话中连续出现的活动名、场馆或主题，未提供则为空。否定、假设、询问如何操作或不明确的写请求选unknown。只分类，不执行。","prompt",q,"options",Map.of("temperature",0,"num_predict",80));
            var r=CLIENT.send(HttpRequest.newBuilder(ModelService.generationEndpoint()).timeout(Duration.ofSeconds(45)).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(HttpSupport.json.writeValueAsString(body))).build(),HttpResponse.BodyHandlers.ofString());
            if(r.statusCode()!=200)throw new IOException();
            var model=HttpSupport.json.readTree(r.body());
            var response=model.path("response");
            if(!response.isTextual()||!model.path("done").asBoolean())throw new IOException();
            var intent=HttpSupport.json.readTree(response.asText());
            var choice=checkedIntent(q,intent);
            try(var c=db(req,"primary")){if(!Identity.identify(c,req).role().equals("student")){error(res,403,"学生身份已失效");return;}}
            HttpSupport.output(res,Map.of("tool",choice.tool(),"keyword",choice.keyword(),"model",model.path("model").asText()));
        }catch(Exception e){error(res,503,"本机模型暂时不可用，可使用快捷操作");}
        finally{if(acquired)SLOTS.release();}
    }
}
