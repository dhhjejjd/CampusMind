package campus.venue;

import campus.access.Identity;
import jakarta.servlet.http.*;
import java.util.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.RuntimeSettings.log;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;

public final class StaffShift{
    public static final String DDL="CREATE TABLE IF NOT EXISTS event_shift(id CHAR(36) PRIMARY KEY,event_id INT NOT NULL,student VARCHAR(64) NOT NULL,duty VARCHAR(80) NOT NULL,starts BIGINT NOT NULL,ends BIGINT NOT NULL,stage VARCHAR(16) NOT NULL,revision INT NOT NULL,FOREIGN KEY(event_id) REFERENCES events(id))";
    public static void serve(HttpServletRequest r,HttpServletResponse res)throws java.io.IOException{
        res.setHeader("Cache-Control","private,no-store");r.setCharacterEncoding("UTF-8");r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            var u=Identity.identify(c,r);allow(Set.of("student","club","admin").contains(u.role())&&(u.scope().isEmpty()||u.role().equals("club")));
            if(LOCAL)change(c,DDL);c.setAutoCommit(false);boolean write="POST".equals(r.getMethod());if(!write&&!"GET".equals(r.getMethod())){res.setStatus(405);return;}
            if(write)scheduleLock(c);
            if(!write&&u.role().equals("student")){output(res,rows(c,"SELECT s.id,s.event_id,s.duty,s.starts,s.ends,s.stage,s.revision,e.title,e.phase FROM event_shift s JOIN events e ON e.id=s.event_id WHERE s.student=? ORDER BY s.starts",u.uid()));return;}
            int event=Integer.parseInt(field(r,"event",12));var es=rows(c,"SELECT owner,starts,ends,phase FROM events WHERE id=?",event);require(!es.isEmpty(),"无此场次");var e=es.get(0);boolean owner=u.role().equals("club")&&u.effective().equals(e.get("owner"));
            if(!write){allow(owner||u.role().equals("admin"));output(res,rows(c,"SELECT id,student,duty,starts,ends,stage,revision FROM event_shift WHERE event_id=? ORDER BY starts",event));return;}
            String op=field(r,"action",12),id=UUID.fromString(field(r,"id",36)).toString();
            if(op.equals("invite")){
                allow(owner);require("live".equals(e.get("phase")),"仅已发布活动能邀请岗位");long start=param(r,"starts",0),end=param(r,"ends",0);
                require(start>=number(e,"starts")&&end<=number(e,"ends")&&start<end&&start>now(),"岗位须在未来活动时段内");String student=field(r,"student",64);
                require(!rows(c,"SELECT 1 FROM identities WHERE uid=? AND base_role='student' AND status='active'",student).isEmpty(),"无有效学生账号");
                require(rows(c,"SELECT 1 FROM event_resource WHERE event_id<>? AND kind='duty' AND resource_key=? AND starts<? AND ends>?",event,student,end,start).isEmpty(),"Staff member already scheduled");
                require(rows(c,"SELECT 1 FROM event_shift WHERE event_id=? AND student=? AND stage IN ('pending','accepted') AND starts<? AND ends>?",event,student,end,start).isEmpty(),"已有重叠岗位意向");
                change(c,"INSERT INTO event_shift VALUES(?,?,?,?,?,?,'pending',1)",id,event,student,field(r,"duty",80),start,end);
                change(c,"INSERT INTO notices(event_id,student,body) VALUES(?,?,?)",event,student,"你收到活动岗位邀请，请在“我的行程”中查看岗位。");
            }else{
                var s=rows(c,"SELECT * FROM event_shift WHERE event_id=? AND id=?",event,id);require(!s.isEmpty(),"岗位不存在");var shift=s.get(0);
                allow(shift.get("student").equals(u.uid())&&u.role().equals("student"));
                if(number(shift,"revision")!=param(r,"revision",0)){res.setStatus(409);output(res,Map.of("error","岗位状态已变化"));return;}
                String stage=shift.get("stage").toString();if(op.equals("accept")){
                    require("pending".equals(stage)&&"live".equals(e.get("phase"))&&number(shift,"starts")>now(),"岗位邀请已失效");
                    require(rows(c,"SELECT 1 FROM event_shift s JOIN events e ON e.id=s.event_id WHERE s.student=? AND s.stage='accepted' AND e.phase='live' AND s.starts<? AND s.ends>?",u.uid(),shift.get("ends"),shift.get("starts")).isEmpty(),"已确认其他重叠岗位");
                    require(rows(c,"SELECT 1 FROM tickets t JOIN events e ON e.id=t.event_id WHERE t.student=? AND e.phase='live' AND t.state IN ('booked','in','offered') AND e.starts<? AND e.ends>?",u.uid(),shift.get("ends"),shift.get("starts")).isEmpty(),"与你的报名或预留冲突");
                }else require((op.equals("decline")&&stage.equals("pending"))||(op.equals("leave")&&stage.equals("accepted")),"当前状态不能执行此操作");
                change(c,"UPDATE event_shift SET stage=?,revision=revision+1 WHERE id=?",op.equals("accept")?"accepted":op.equals("leave")?"left":"declined",id);
            }
            Identity.audit(c,r,u,"shift."+op,String.valueOf(event),"ok","岗位操作");c.commit();output(res,Map.of("ok",true));
        }catch(SecurityException ex){res.setStatus(403);output(res,Map.of("error","无本岗位操作权限"));}
        catch(IllegalArgumentException ex){res.setStatus(400);output(res,Map.of("error",Objects.toString(ex.getMessage(),"输入无效")));}
        catch(Exception ex){log.error("shift failed",ex);res.setStatus(500);output(res,Map.of("error","岗位暂不可用"));}
    }
}
