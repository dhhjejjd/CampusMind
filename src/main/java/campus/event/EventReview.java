package campus.event;

import campus.access.Identity;
import jakarta.servlet.http.*;
import java.util.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.RuntimeSettings.log;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;

public final class EventReview{
    public static final String DDL="CREATE TABLE IF NOT EXISTS event_improvement(event_id INT NOT NULL,revision INT NOT NULL,owner VARCHAR(64) NOT NULL,proposal VARCHAR(450) NOT NULL,outcome VARCHAR(450) NOT NULL,created_at BIGINT NOT NULL,PRIMARY KEY(event_id,revision),FOREIGN KEY(event_id) REFERENCES events(id))";
    public static void serve(HttpServletRequest r,HttpServletResponse res)throws java.io.IOException{
        res.setHeader("Cache-Control","private,no-store");r.setCharacterEncoding("UTF-8");r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            int event=Integer.parseInt(field(r,"event",12));var u=Identity.identify(c,r);boolean write="POST".equals(r.getMethod());if(!write&&!"GET".equals(r.getMethod())){res.setStatus(405);return;}
            if(LOCAL)change(c,DDL);c.setAutoCommit(false);
            var es=rows(c,"SELECT owner,title FROM events WHERE id=?"+(write?" FOR UPDATE":""),event);require(!es.isEmpty(),"无此场次");var e=es.get(0);
            allow(u.role().equals("club")&&u.effective().equals(e.get("owner"))||u.role().equals("admin")&&(u.scope().isEmpty()||u.scope().equals(String.valueOf(event))));
            var history=rows(c,"SELECT revision,owner,proposal,outcome,created_at FROM event_improvement WHERE event_id=? ORDER BY revision DESC",event);long rev=history.isEmpty()?0:number(history.get(0),"revision");
            if(write){
                if(rev!=param(r,"revision",-1)){res.setStatus(409);output(res,Map.of("error","复盘已有更新，请重新核对"));return;}
                String proposal=field(r,"proposal",450),outcome=Objects.toString(r.getParameter("outcome"),"").strip();require(outcome.length()<=450,"后续结果过长");
                change(c,"INSERT INTO event_improvement VALUES(?,?,?,?,?,?)",event,rev+1,u.uid(),proposal,outcome,now());
                Identity.audit(c,r,u,"review.adopt",""+event,"ok","记录改进及后续观察");c.commit();output(res,Map.of("revision",rev+1));return;
            }
            var tickets=rows(c,"SELECT state,COUNT(*) AS n FROM tickets WHERE event_id=? GROUP BY state",event);
            long booked=0,attended=0,waiting=0;for(var row:tickets){long n=number(row,"n");switch(row.get("state").toString()){case "booked"->booked=n;case "in"->attended=n;case "waiting"->waiting=n;}}
            long questions=number(rows(c,"SELECT COUNT(*) AS n FROM room_questions WHERE event_id=? AND stage IN ('answered','public')",event).get(0),"n"),answered=number(rows(c,"SELECT COUNT(*) AS n FROM room_questions WHERE event_id=? AND stage='answered'",event).get(0),"n");
            var timeline=rows(c,"SELECT action,at_time FROM auth_audit WHERE resource_id=? AND action IN ('room.publish','room.answer','room.poll','room.endpoll','room.minutes.publish','review.adopt') ORDER BY at_time",String.valueOf(event));
            output(res,Map.of("event",event,"updated",now(),"checked",attended,"confirmed",booked+attended,"waiting",waiting,"publicQuestions",questions,"answered",answered,"timeline",timeline,"history",history,"revision",rev));
        }catch(SecurityException ex){res.setStatus(403);output(res,Map.of("error","无本场复盘权限"));}
        catch(IllegalArgumentException ex){res.setStatus(400);output(res,Map.of("error",Objects.toString(ex.getMessage(),"输入无效")));}
        catch(Exception ex){log.error("review failed",ex);res.setStatus(500);output(res,Map.of("error","复盘暂不可用"));}
    }
}
