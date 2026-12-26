package campus.community;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;
import java.util.*;
import jakarta.servlet.http.*;
import static campus.Api.*;
public final class WishFollow {
    public static void serve(HttpServletRequest r,HttpServletResponse res)throws java.io.IOException{
        res.setHeader("Cache-Control","private,no-store");r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db("primary")){
            var u=Identity.identify(c,r);allow(u.role().equals("student")&&u.scope().isEmpty());
            if(LOCAL)change(c,"CREATE TABLE IF NOT EXISTS wish_follow(wish_id CHAR(36) NOT NULL, student VARCHAR(64) NOT NULL, PRIMARY KEY(wish_id,student), FOREIGN KEY(wish_id) REFERENCES campus_wish(id))");
            if("GET".equals(r.getMethod())){output(res,rows(c,"SELECT wish_id FROM wish_follow WHERE student=?",u.uid()));return;}
            if(!"POST".equals(r.getMethod())){res.setStatus(405);return;}
            String id=UUID.fromString(field(r,"id",36)).toString(),op=field(r,"op",12);
            Workflow.require(Set.of("follow","unfollow").contains(op),"未知关注操作");c.setAutoCommit(false);
            var w=rows(c,"SELECT closed FROM campus_wish WHERE id=? FOR UPDATE",id);Workflow.require(!w.isEmpty(),"需求不存在");
            if(op.equals("follow")){
                Workflow.require(Workflow.number(w.get(0),"closed")==0,"需求已关闭");
                if(rows(c,"SELECT 1 FROM wish_follow WHERE wish_id=? AND student=?",id,u.uid()).isEmpty())change(c,"INSERT INTO wish_follow VALUES(?,?)",id,u.uid());
            }else change(c,"DELETE FROM wish_follow WHERE wish_id=? AND student=?",id,u.uid());
            Identity.audit(c,r,u,"wish."+op,id,"ok","个人关注");c.commit();output(res,Map.of("following",op.equals("follow")));
        }catch(SecurityException ex){res.setStatus(403);output(res,Map.of("error","请以学生身份访问"));}
        catch(IllegalArgumentException ex){res.setStatus(400);output(res,Map.of("error","请核对操作和需求状态"));}
        catch(Exception ex){log.error("wish follow failed",ex);res.setStatus(500);output(res,Map.of("error","关注暂不可用"));}
    }
}
