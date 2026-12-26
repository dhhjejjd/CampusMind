package campus.community;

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

public final class Buddies {
    public static boolean ready;
    public static synchronized void schema(java.sql.Connection c,HttpServletRequest r)throws Exception{
        if(!LOCAL||ready)return;
        try(var in=r.getServletContext().getResourceAsStream("/WEB-INF/buddies.sql")){for(String s:new String(in.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8).split(";"))if(!s.isBlank())change(c,s);}ready=true;
    }
    public static List<String> reasons(Map<String,Object> mine,Map<String,Object> other){
        List<String> result=new ArrayList<>();
        if(Math.max(number(mine,"starts"),number(other,"starts"))>=Math.min(number(mine,"ends"),number(other,"ends"))||Math.min(number(mine,"ends"),number(other,"ends"))<=now())return result;
        if(mine.get("topic").equals(other.get("topic")))result.add("共同主题："+mine.get("topic"));
        if(mine.get("seek_skill").equals(other.get("offer_skill")))result.add("对方愿意提供你想学习的"+mine.get("seek_skill"));
        if(mine.get("offer_skill").equals(other.get("seek_skill")))result.add("你能提供对方需要的"+mine.get("offer_skill"));
        if(!result.isEmpty())result.add("双方主动填写的时间有交集");return result;
    }
    public static boolean blocked(java.sql.Connection c,String a,String b)throws Exception{
        return !rows(c,"SELECT 1 FROM buddy_block WHERE (student=? AND other=?) OR (student=? AND other=?)",a,b,b,a).isEmpty();
    }
    public static void serve(HttpServletRequest r,HttpServletResponse res)throws java.io.IOException{
        res.setHeader("Cache-Control","private,no-store");r.setCharacterEncoding("UTF-8");r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            var u=Identity.identify(c,r);allow(u.role().equals("student")&&u.scope().isEmpty());String me=u.uid();schema(c,r);c.setAutoCommit(false);
            boolean write="POST".equals(r.getMethod());if(!write&&!"GET".equals(r.getMethod())){res.setStatus(405);return;}
            if(write)scheduleLock(c);
            var mine=rows(c,"SELECT * FROM buddy_profile WHERE student=?",me);var prof=mine.isEmpty()?Map.<String,Object>of():mine.get(0);boolean active=!prof.isEmpty()&&number(prof,"active")==1;
            if(!write){
                var matches=new ArrayList<Map<String,Object>>();
                if(active)for(var other:rows(c,"SELECT * FROM buddy_profile WHERE active=1 AND student<>? AND starts<? AND ends>? AND ends>?",me,prof.get("ends"),prof.get("starts"),now())){
                    if(blocked(c,me,other.get("student").toString()))continue;var why=reasons(prof,other);if(why.isEmpty())continue;
                    matches.add(Map.of("id",other.get("public_id"),"alias",other.get("alias_name"),"topic",other.get("topic"),"reasons",why));
                }
                matches.sort((a,b)->Integer.compare(((List<?>)b.get("reasons")).size(),((List<?>)a.get("reasons")).size()));
                var invites=new ArrayList<Map<String,Object>>();
                for(var record:rows(c,"SELECT id,sender,recipient,stage FROM buddy_invite WHERE sender=? OR recipient=? ORDER BY created_at DESC",me,me)){
                    boolean outgoing=me.equals(record.get("sender"));String peer=record.get(outgoing?"recipient":"sender").toString();if(blocked(c,me,peer))continue;
                    var publicData=rows(c,"SELECT alias_name,public_id FROM buddy_profile WHERE student=?",peer);if(publicData.isEmpty())continue;
                    var obj=new HashMap<String,Object>(publicData.get(0));obj.put("id",record.get("id"));obj.put("stage",record.get("stage"));obj.put("outgoing",outgoing);
                    if("accepted".equals(record.get("stage")))obj.put("tasks",rows(c,"SELECT id,body,done,CASE WHEN assignee=? THEN 1 ELSE 0 END AS mine FROM buddy_task WHERE team=?",me,record.get("id")));
                    invites.add(obj);
                }
                output(res,Map.of("active",active,"mine",prof,"matches",matches,"invites",invites));return;
            }
            String op=field(r,"action",16);
            if(op.equals("profile")){
                long start=param(r,"starts",0),end=param(r,"ends",0);require(start<end&&end>now(),"请填写有效时段");
                Object[] data={field(r,"alias",40),field(r,"topic",60),field(r,"offer",80),field(r,"seek",80),start,end,me};
                if(mine.isEmpty())change(c,"INSERT INTO buddy_profile(alias_name,topic,offer_skill,seek_skill,starts,ends,student,active,public_id) VALUES(?,?,?,?,?,?,?,1,?)",data[0],data[1],data[2],data[3],data[4],data[5],me,UUID.randomUUID().toString());
                else change(c,"UPDATE buddy_profile SET alias_name=?,topic=?,offer_skill=?,seek_skill=?,starts=?,ends=?,active=1 WHERE student=?",data);
            }else if(op.equals("disable")){
                change(c,"UPDATE buddy_profile SET active=0 WHERE student=?",me);change(c,"UPDATE buddy_invite SET stage='withdrawn' WHERE stage='pending' AND (sender=? OR recipient=?)",me,me);
            }else if(Set.of("invite","block","report").contains(op)){
                var other=rows(c,"SELECT * FROM buddy_profile WHERE public_id=?",field(r,"peer",36));require(!other.isEmpty(),"对象不可用");var o=other.get(0);String peer=o.get("student").toString();allow(!peer.equals(me));
                if(op.equals("invite")){
                    allow(active&&number(o,"active")==1&&!blocked(c,me,peer)&&!reasons(prof,o).isEmpty());
                    require(rows(c,"SELECT COUNT(*) AS n FROM buddy_invite WHERE sender=? AND created_at>?",me,now()-3600).stream().allMatch(x->number(x,"n")<5),"每小时最多五次邀请");
                    require(rows(c,"SELECT 1 FROM buddy_invite WHERE (sender=? AND recipient=?) OR (sender=? AND recipient=?)",me,peer,peer,me).isEmpty(),"双方已有邀请记录");
                    change(c,"INSERT INTO buddy_invite VALUES(?,?,?,'pending',?)",UUID.randomUUID().toString(),me,peer,now());
                }else if(op.equals("block")){
                    if(!blocked(c,me,peer))change(c,"INSERT INTO buddy_block VALUES(?,?)",me,peer);
                    change(c,"UPDATE buddy_invite SET stage='closed' WHERE (sender=? AND recipient=?) OR (sender=? AND recipient=?)",me,peer,peer,me);
                }else change(c,"INSERT INTO buddy_report VALUES(?,?,?,?,?)",UUID.randomUUID().toString(),me,peer,field(r,"body",350),now());
            }else{
                var inv=rows(c,"SELECT * FROM buddy_invite WHERE id=?",field(r,"team",36));require(!inv.isEmpty(),"邀请不存在");var i=inv.get(0);String id=i.get("id").toString();
                boolean sender=me.equals(i.get("sender"));allow(sender||me.equals(i.get("recipient")));String peer=i.get(sender?"recipient":"sender").toString();allow(!blocked(c,me,peer));
                if(Set.of("accept","decline","withdraw").contains(op)){
                    allow(op.equals("withdraw")==sender);require("pending".equals(i.get("stage")),"邀请已处理");if(op.equals("accept"))allow(active);
                    change(c,"UPDATE buddy_invite SET stage=? WHERE id=?",op.equals("accept")?"accepted":op.equals("decline")?"declined":"withdrawn",id);
                }else{
                    require("accepted".equals(i.get("stage")),"协作空间未开放");
                    switch(op){case "leave"->change(c,"UPDATE buddy_invite SET stage='closed' WHERE id=?",id);
                    case "task"->change(c,"INSERT INTO buddy_task VALUES(?,?,?,?,0)",UUID.randomUUID().toString(),id,field(r,"body",160),"peer".equals(r.getParameter("assign"))?peer:me);
                    case "finish"->{String task=field(r,"task",36);allow(!rows(c,"SELECT 1 FROM buddy_task WHERE team=? AND id=? AND assignee=?",id,task,me).isEmpty());change(c,"UPDATE buddy_task SET done=1 WHERE id=?",task);}
                    default->throw new IllegalArgumentException("未知操作");}
                }
            }
            Identity.audit(c,r,u,"buddy."+op,me,"ok","技能互助");c.commit();output(res,Map.of("ok",true));
        }catch(SecurityException ex){res.setStatus(403);output(res,Map.of("error","当前状态或身份无权操作"));}
        catch(IllegalArgumentException ex){res.setStatus(400);output(res,Map.of("error",Objects.toString(ex.getMessage(),"输入无效")));}
        catch(Exception ex){log.error("buddies failed",ex);res.setStatus(500);output(res,Map.of("error","技能互助暂不可用"));}
    }
}
