package campus.event;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.sql.Connection;
import java.util.*;

public final class EventHelp {
    public static final Set<String> CATEGORIES=Set.of("报名","票据","场馆","其他");
    public static final Set<String> ACTIONS=Set.of("open","message","internal","resolve","reopen","close");
    public static void fail(HttpServletResponse res,int status,String msg)throws IOException {
        res.setStatus(status);Api.output(res,Map.of("error",msg));
    }
    public static void serve(HttpServletRequest req,HttpServletResponse res)throws IOException {
        res.setHeader("Cache-Control","private,no-store");
        req.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=Api.db("primary")){
            int event=Integer.parseInt(req.getParameter("event"));
            boolean write="POST".equals(req.getMethod());
            if(!write&&!"GET".equals(req.getMethod())){fail(res,405,"请求方法无效");return;}
            c.setTransactionIsolation(Connection.TRANSACTION_READ_COMMITTED);
            c.setAutoCommit(false);
            var user=Identity.identify(c,req);
            if(user.uid().isEmpty()){fail(res,401,"请登录");return;}
            boolean staff=user.role().equals("admin")&&(user.scope().isEmpty()||user.scope().equals(String.valueOf(event)));
            if(!staff&&!user.role().equals("student")){fail(res,403,"当前身份无权访问");return;}
            var ev=Api.rows(c,"SELECT phase FROM events WHERE id=?"+(write?" FOR UPDATE":""),event);
            String target=Objects.toString(req.getParameter("requester"),"");
            if(!staff&&!target.isEmpty()&&!target.equals(user.uid())){fail(res,403,"只能查看本人的问题");return;}
            if(!staff)target=user.uid();
            if(ev.isEmpty()||(!staff&&!"live".equals(ev.get(0).get("phase"))&&Api.rows(c,"SELECT 1 FROM tickets WHERE event_id=? AND student=?",event,target).isEmpty()&&Api.rows(c,"SELECT 1 FROM event_help WHERE event_id=? AND requester=?",event,target).isEmpty())){fail(res,404,"场次不可用");return;}
            if(staff&&target.isEmpty()&&!write){
                Api.output(res,Map.of("cases",Api.rows(c,"SELECT requester,category,MAX(created_at) AS updated FROM event_help WHERE event_id=? GROUP BY requester,category ORDER BY updated DESC,requester",event)));return;
            }
            if(target.isBlank()||target.length()>120){fail(res,400,"请选择问题");return;}
            var last=Api.rows(c,"SELECT revision,stage,category FROM event_help WHERE event_id=? AND requester=? ORDER BY revision DESC LIMIT 1",event,target);
            int rev=last.isEmpty()?0:((Number)last.get(0).get("revision")).intValue();
            String stage=rev==0?"new":last.get(0).get("stage").toString();
            if(!write){
                var items=Api.rows(c,"SELECT kind,category,stage,note,created_at FROM event_help WHERE event_id=? AND requester=?"+(staff?"":" AND kind<>'internal'")+" ORDER BY revision",event,target);
                Api.output(res,Map.of("revision",rev,"stage",stage,"items",items));return;
            }
            String action=Objects.toString(req.getParameter("action"),"");
            String note=Objects.toString(req.getParameter("note"),"").strip();
            String cat=rev==0?Objects.toString(req.getParameter("category"),""):last.get(0).get("category").toString();
            String key=UUID.fromString(Objects.toString(req.getHeader("Idempotency-Key"),"")).toString();
            if(!ACTIONS.contains(action)||!CATEGORIES.contains(cat)||note.isEmpty()||note.length()>1000){fail(res,400,"请检查分类并填写 1 至 1000 字的说明");return;}
            if((staff&&Set.of("open","reopen").contains(action))||(!staff&&Set.of("resolve","internal","close").contains(action))){fail(res,403,"操作权限不足");return;}
            var prior=Api.rows(c,"SELECT actor,requester,kind,note,revision,category FROM event_help WHERE event_id=? AND request_key=?",event,key);
            if(!prior.isEmpty()){
                var row=prior.get(0);
                if(!user.uid().equals(row.get("actor"))||!target.equals(row.get("requester"))||!action.equals(row.get("kind"))||!note.equals(row.get("note"))||("open".equals(action)&&!Objects.equals(req.getParameter("category"),row.get("category")))){fail(res,409,"提交编号已使用");return;}
                Api.output(res,Map.of("revision",row.get("revision"),"replayed",true));return;
            }
            if(Integer.parseInt(req.getParameter("revision"))!=rev){fail(res,409,"已有更新，请刷新记录再提交");return;}
            boolean allowed=switch(action){case "open"->stage.equals("new");case "reopen","close"->stage.equals("resolved");default->stage.equals("open");};
            if(!allowed){fail(res,409,"当前状态不允许此操作");return;}
            String next=switch(action){case "resolve"->"resolved";case "close"->"closed";default->"open";};
            Api.change(c,"INSERT INTO event_help(event_id,requester,revision,request_key,actor,kind,category,stage,note,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",event,target,rev+1,key,user.uid(),action,cat,next,note,Workflow.now());
            Identity.audit(c,req,user,"help-"+action,Integer.toString(event),"ok","revision="+(rev+1));
            c.commit();Api.output(res,Map.of("revision",rev+1,"stage",next));
        }catch(IllegalArgumentException e){fail(res,400,"输入或提交编号无效");}
        catch(SecurityException e){fail(res,403,"权限不足");}
        catch(Exception e){req.getServletContext().log("help operation unavailable",e);fail(res,503,"工单服务暂时不可用");}
    }
}
