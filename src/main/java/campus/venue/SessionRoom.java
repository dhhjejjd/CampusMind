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
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.RuntimeSettings.log;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;

public final class SessionRoom {
    private static boolean ready;
    public static synchronized void schema(java.sql.Connection c,HttpServletRequest r)throws Exception{
        if(!LOCAL||ready)return;
        try(var in=r.getServletContext().getResourceAsStream("/WEB-INF/room.sql")){
            for(String s:new String(in.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8).split(";"))if(!s.isBlank())change(c,s);
        }ready=true;
    }
    public static void serve(HttpServletRequest r,HttpServletResponse res)throws java.io.IOException{
        res.setHeader("Cache-Control","no-store");r.setCharacterEncoding("UTF-8");r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            int id=Integer.parseInt(field(r,"event",12));boolean write="POST".equals(r.getMethod());if(!write&&!"GET".equals(r.getMethod())){res.setStatus(405);return;}
            var u=Identity.identify(c,r);schema(c,r);c.setAutoCommit(false);
            var found=rows(c,"SELECT owner,phase,ends FROM events WHERE id=?"+(write?" FOR UPDATE":""),id);require(!found.isEmpty(),"无此场次");var ev=found.get(0);
            boolean host=(u.role().equals("club")&&u.effective().equals(ev.get("owner")))||(u.role().equals("admin")&&(u.scope().isBlank()||u.scope().equals(String.valueOf(id))));
            boolean publicEvent=Set.of("live","ended").contains(ev.get("phase"));allow(host||publicEvent);
            boolean inside=u.role().equals("student")&&!rows(c,"SELECT 1 FROM tickets WHERE event_id=? AND student=? AND state='in'",id,u.uid()).isEmpty();
            boolean interactive="live".equals(ev.get("phase"))&&now()<number(ev,"ends");
            if(!write){
                boolean projected="1".equals(r.getParameter("projection"));var data=new LinkedHashMap<String,Object>();
                boolean moderate=host&&!projected;
                String audience=moderate?"stage<>'withdrawn'":projected?"stage IN ('public','answered')":"(stage IN ('public','answered') OR (stage='pending' AND author=?))";
                String sql="SELECT id,question,stage,response_text,(SELECT COUNT(*) FROM room_votes v WHERE v.question_id=q.id) AS votes FROM room_questions q WHERE event_id=? AND "+audience+" ORDER BY votes DESC,created_at";
                data.put("questions",moderate||projected?rows(c,sql,id):rows(c,sql,id,u.uid()));data.put("host",moderate);data.put("inside",inside&&!projected);
                data.put("interactive",interactive);var polls=rows(c,"SELECT p.prompt,p.choice_a,p.choice_b,p.stage,(SELECT COUNT(*) FROM room_ballots b WHERE b.event_id=p.event_id AND b.choice_no=1) AS a_count,(SELECT COUNT(*) FROM room_ballots b WHERE b.event_id=p.event_id AND b.choice_no=2) AS b_count FROM room_polls p WHERE event_id=?",id);
                if(!interactive)for(var poll:polls)poll.put("stage","ended");
                data.put("poll",polls);
                output(res,data);return;
            }
            allow(host||inside);String op=field(r,"action",16);
            if(Set.of("ask","upvote","ballot").contains(op)){allow(inside);require(interactive,"互动已结束");}
            else if(!op.equals("withdraw"))allow(host);
            if(op.equals("ask")){
                require(rows(c,"SELECT id FROM room_questions WHERE event_id=? AND author=? AND created_at>? LIMIT 1",id,u.uid(),now()-15).isEmpty(),"请稍后再提问");
                change(c,"INSERT INTO room_questions VALUES(?,?,?,?,'pending','',?)",UUID.randomUUID().toString(),id,u.uid(),field(r,"body",350),now());
            }else if(Set.of("publish","answer","withdraw","upvote").contains(op)){
                String qid=field(r,"question",36);var qs=rows(c,"SELECT author,stage FROM room_questions WHERE event_id=? AND id=?",id,qid);require(!qs.isEmpty(),"问题不存在");var q=qs.get(0);
                switch(op){
                    case "publish"->{require("pending".equals(q.get("stage")),"仅待审问题可公开");change(c,"UPDATE room_questions SET stage='public' WHERE id=?",qid);}
                    case "answer"->{require("public".equals(q.get("stage")),"仅可答复已公开问题");change(c,"UPDATE room_questions SET stage='answered',response_text=? WHERE id=?",field(r,"body",500),qid);}
                    case "withdraw"->{allow(u.uid().equals(q.get("author")));require("pending".equals(q.get("stage")),"仅可撤回自己的待审问题");change(c,"UPDATE room_questions SET stage='withdrawn' WHERE id=?",qid);}
                    case "upvote"->{require("public".equals(q.get("stage")),"仅可赞同已公开问题");if(rows(c,"SELECT 1 FROM room_votes WHERE question_id=? AND student=?",qid,u.uid()).isEmpty())change(c,"INSERT INTO room_votes VALUES(?,?)",qid,u.uid());}
                }
            }else if(op.equals("poll")){
                require(interactive,"当前场次不能开启投票");String a=field(r,"a",100),b=field(r,"b",100);require(!a.equals(b),"两个选项须不同");
                require(rows(c,"SELECT 1 FROM room_polls WHERE event_id=?",id).isEmpty(),"已有投票");change(c,"INSERT INTO room_polls VALUES(?,?,?,?,'open')",id,field(r,"prompt",250),a,b);
            }else if(op.equals("ballot")||op.equals("endpoll")){
                require(!rows(c,"SELECT 1 FROM room_polls WHERE event_id=? AND stage='open'",id).isEmpty(),"投票未开放");
                if(op.equals("endpoll"))change(c,"UPDATE room_polls SET stage='ended' WHERE event_id=?",id);
                else{long v=param(r,"choice",0);require(v==1||v==2,"选项无效");change(c,"DELETE FROM room_ballots WHERE event_id=? AND student=?",id,u.uid());change(c,"INSERT INTO room_ballots VALUES(?,?,?)",id,u.uid(),v);}
            }else throw new IllegalArgumentException("未知操作");
            Identity.audit(c,r,u,"room."+op,String.valueOf(id),"ok","场次互动");c.commit();output(res,Map.of("ok",true));
        }catch(SecurityException ex){res.setStatus(403);output(res,Map.of("error","此操作需要主持权限或已签到的学生身份"));}
        catch(IllegalArgumentException ex){res.setStatus(400);output(res,Map.of("error",Objects.toString(ex.getMessage(),"参数错误")));}
        catch(Exception ex){log.error("room failed",ex);res.setStatus(500);output(res,Map.of("error","现场互动暂不可用"));}
    }
}
