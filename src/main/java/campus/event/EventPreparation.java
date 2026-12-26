package campus.event;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import campus.infra.Values;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.util.*;
import static campus.booking.Workflow.validate;
import static campus.infra.Jdbc.db;

public final class EventPreparation {
    private static void bounded(JsonNode node,String key,int max,boolean required){
        var value=node.path(key);
        if(!value.isTextual()||value.asText().length()>max||(required&&value.asText().isBlank()))throw new IllegalArgumentException("检查字段 "+key);
    }
    private static void validate(JsonNode p){
        if(p==null||!p.isObject()||p.size()!=5)throw new IllegalArgumentException("策划字段不完整");
        bounded(p,"goal",240,true); bounded(p,"agenda",1500,false);bounded(p,"materials",700,false);
        if(!p.path("people").isInt()||p.get("people").asInt()<1||p.get("people").asInt()>10000)throw new IllegalArgumentException("人数范围为 1 至 10000");
        var tasks=p.path("tasks");if(!tasks.isArray()||tasks.size()>40)throw new IllegalArgumentException("最多保存 40 项任务");
        for(var t:tasks){
            if(!t.isObject()||t.size()!=5)throw new IllegalArgumentException("任务字段不完整");
            bounded(t,"name",120,true);bounded(t,"owner",64,false);bounded(t,"due",10,false);
            if(!t.get("due").asText().isEmpty())try{java.time.LocalDate.parse(t.get("due").asText());}catch(Exception ex){throw new IllegalArgumentException("任务日期无效");}
            if(!Set.of("常规","紧急").contains(t.path("priority").asText())||!t.path("done").isBoolean())throw new IllegalArgumentException("任务状态无效");
        }
    }
    private static void error(HttpServletResponse res,int status,String message)throws IOException{res.setStatus(status);HttpSupport.output(res,Map.of("error",message));}
    public static void serve(HttpServletRequest req,HttpServletResponse res)throws IOException{
        res.setHeader("Cache-Control","private,no-store");req.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(req,"primary")){
            int id=Integer.parseInt(req.getParameter("id"));c.setTransactionIsolation(java.sql.Connection.TRANSACTION_READ_COMMITTED);c.setAutoCommit(false);var user=Identity.identify(c,req);
            boolean write=req.getMethod().equals("POST");
            if(!write&&!req.getMethod().equals("GET")){error(res,405,"方法不支持");return;}
            if(user.uid().isEmpty()){error(res,401,"请登录");return;}
            var ev=Jdbc.rows(c,"SELECT owner,phase FROM events WHERE id=?"+(write?" FOR UPDATE":""),id);
            if(ev.isEmpty()){error(res,404,"场次不存在");return;}
            boolean own=user.role().equals("club")&&user.effective().equals(ev.get(0).get("owner"));
            boolean school=user.role().equals("admin")&&(user.scope().isEmpty()||user.scope().equals(Integer.toString(id)));
            if(!own&&(write||!school)){error(res,403,"当前身份无此权限");return;}
            var versions=Jdbc.rows(c,"SELECT revision,payload,edited_at FROM event_preparation WHERE event_id=? ORDER BY revision DESC LIMIT 2",id);
            int rev=versions.isEmpty()?0:((Number)versions.get(0).get("revision")).intValue();
            if(!write){HttpSupport.output(res,Map.of("revision",rev,"versions",versions,"editable",own));return;}
            String key=UUID.fromString(Objects.toString(req.getHeader("Idempotency-Key"),"")).toString();
            byte[] bytes=req.getInputStream().readNBytes(32001);if(bytes.length>32000){error(res,413,"方案过大");return;}
            var node=HttpSupport.json.readTree(bytes);validate(node);String value=HttpSupport.json.writeValueAsString(node);
            var replay=Jdbc.rows(c,"SELECT revision,payload FROM event_preparation WHERE event_id=? AND command_key=?",id,key);
            if(!replay.isEmpty()){if(!value.equals(replay.get(0).get("payload"))){error(res,409,"请求编号已用于另一份修改");return;}HttpSupport.output(res,Map.of("revision",replay.get(0).get("revision"),"replayed",true));return;}
            if(Integer.parseInt(req.getParameter("revision"))!=rev){error(res,409,"方案已有新版，请保留修改并重新加载比较。");return;}
            Jdbc.change(c,"INSERT INTO event_preparation(event_id,revision,command_key,payload,edited_at) VALUES(?,?,?,?,?)",id,rev+1,key,value,Values.now());
            Identity.audit(c,req,user,"preparation-save",String.valueOf(id),"ok","revision="+(rev+1));c.commit();HttpSupport.output(res,Map.of("revision",rev+1));
        }catch(SecurityException ex){error(res,403,"当前身份无此权限");}catch(IllegalArgumentException|com.fasterxml.jackson.core.JsonProcessingException ex){error(res,400,"请检查输入或请求编号");}catch(Exception ex){req.getServletContext().log("preparation failed",ex);error(res,503,"暂时无法读取或保存方案");}
    }
}
