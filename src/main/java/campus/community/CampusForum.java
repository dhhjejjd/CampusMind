package campus.community;

import campus.access.Identity;
import campus.schedule.VenueCapacity;
import jakarta.servlet.http.*;
import java.util.*;
import static campus.booking.Workflow.conflict;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.json;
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

public final class CampusForum{
    public static boolean ready;
    public static synchronized void schema(java.sql.Connection c,HttpServletRequest r)throws Exception{
        if(!LOCAL||ready)return;try(var in=r.getServletContext().getResourceAsStream("/WEB-INF/forum.sql")){for(String s:new String(in.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8).split(";"))if(!s.isBlank())change(c,s);}ready=true;
    }
    public static void serve(HttpServletRequest r,HttpServletResponse res)throws java.io.IOException{
        res.setHeader("Cache-Control","private,no-store");r.setCharacterEncoding("UTF-8");r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            int event=Integer.parseInt(field(r,"event",12));var u=Identity.identify(c,r);allow(!u.uid().isEmpty()&&(u.scope().isEmpty()||u.role().equals("club")));boolean write="POST".equals(r.getMethod());if(!write&&!"GET".equals(r.getMethod())){res.setStatus(405);return;}
            schema(c,r);c.setAutoCommit(false);if(write)scheduleLock(c);
            var es=rows(c,"SELECT owner,phase,starts,ends FROM events WHERE id=?",event);require(!es.isEmpty(),"场次不存在");var ev=es.get(0);
            boolean host=u.role().equals("club")&&u.effective().equals(ev.get("owner"));allow(host||(u.scope().isEmpty()&&Set.of("live","ended").contains(ev.get("phase"))));
            var calls=rows(c,"SELECT * FROM forum_call WHERE event_id=?",event);String me=u.uid();
            if(!write){
                var mine=rows(c,"SELECT id,title,abstract_text,stage,revision,feedback FROM forum_paper WHERE event_id=? AND author=?",event,me);
                var reviews=rows(c,"SELECT id,title,abstract_text,stage,revision,internal_note,feedback FROM forum_paper WHERE event_id=? AND reviewer=?",event,me);
                var managed=host?rows(c,"SELECT * FROM forum_paper WHERE event_id=? AND stage NOT IN ('draft','withdrawn')",event):List.of();
                var revisions=rows(c,"SELECT v.* FROM forum_revision v JOIN forum_paper p ON p.id=v.paper_id WHERE p.event_id=? AND p.author=? ORDER BY v.revision DESC",event,me);
                var published=rows(c,"SELECT version_no,payload,published_at FROM forum_snapshot WHERE event_id=? ORDER BY version_no DESC LIMIT 2",event);
                output(res,Map.of("host",host,"calls",calls,"mine",mine,"reviews",reviews,"managed",managed,"published",published,"versions",revisions));return;
            }
            String op=field(r,"action",16);
            if(op.equals("open")){
                allow(host);long deadline=param(r,"deadline",0);require(calls.isEmpty()&&deadline>now()&&deadline<=number(ev,"starts"),"征集已存在或截止时间无效");
                change(c,"INSERT INTO forum_call(event_id,topic,deadline,requirements) VALUES(?,?,?,?)",event,field(r,"topic",160),deadline,field(r,"requirements",350));
            }else{
                require(!calls.isEmpty(),"尚未开放征集");var conf=calls.get(0);
                if(op.equals("release")){
                    allow(host);long rev=number(conf,"version_no");if(rev!=param(r,"version",-1)){res.setStatus(409);output(res,Map.of("error","公开日程已更新"));return;}
                    var accepted=rows(c,"SELECT id,title,place,starts,ends,buffer_min,author FROM forum_paper WHERE event_id=? AND stage='accepted' ORDER BY starts,id",event);require(!accepted.isEmpty(),"尚无录取议题");
                    var publicRows=new ArrayList<Map<String,Object>>();
                    for(int i=0;i<accepted.size();i++){
                        var q=accepted.get(i);require(q.get("starts")!=null,"仍有录取议题待排期");long b=number(q,"buffer_min")*60,from=number(q,"starts")-b,to=number(q,"ends")+b;
                        require(from>=number(ev,"starts")&&to<=number(ev,"ends"),"含准备与清场的时段超出主活动");conflict(c,event,q.get("place").toString(),from,to);
                        for(int j=0;j<i;j++){var other=accepted.get(j);long pad=number(other,"buffer_min")*60;
                            require(!(from<number(other,"ends")+pad&&number(other,"starts")-pad<to&&(other.get("place").equals(q.get("place"))||other.get("author").equals(q.get("author")))),"讲者或场馆时段冲突");}
                        var publicRow=new LinkedHashMap<String,Object>(q);publicRow.remove("author");publicRows.add(publicRow);
                    }
                    String payload=json.writeValueAsString(publicRows);var last=rows(c,"SELECT payload FROM forum_snapshot WHERE event_id=? AND version_no=?",event,rev);
                    require(last.isEmpty()||!payload.equals(last.get(0).get("payload")),"日程没有变化");
                    change(c,"INSERT INTO forum_snapshot VALUES(?,?,?,?)",event,rev+1,payload,now());change(c,"UPDATE forum_call SET version_no=? WHERE event_id=?",rev+1,event);
                    var oldById=new HashMap<String,com.fasterxml.jackson.databind.JsonNode>();if(!last.isEmpty())for(var node:json.readTree(last.get(0).get("payload").toString()))oldById.put(node.path("id").asText(),node);
                    var notified=new HashSet<String>();for(int i=0;i<accepted.size();i++){var paper=accepted.get(i);if(!json.writeValueAsString(publicRows.get(i)).equals(json.writeValueAsString(oldById.get(paper.get("id"))))&&notified.add(paper.get("author").toString()))change(c,"INSERT INTO notices(event_id,student,body) VALUES(?,?,?)",event,paper.get("author"),"你的论坛议题排期已发布或更新，请查看第 "+(rev+1)+" 版日程。");}
                }else{
                    String id=UUID.fromString(field(r,"id",36)).toString();var ps=rows(c,"SELECT * FROM forum_paper WHERE event_id=? AND id=?",event,id);
                    var p=ps.isEmpty()?Map.<String,Object>of():ps.get(0);long rev=ps.isEmpty()?0:number(p,"revision");
                    if(rev!=param(r,"revision",-1)){res.setStatus(409);output(res,Map.of("error","投稿已更新，请重新查看"));return;}
                    if(Set.of("draft","submit","withdraw").contains(op)){
                        allow(u.role().equals("student")&&(ps.isEmpty()||p.get("author").equals(me)));require(number(conf,"deadline")>now(),"征集已截止");
                        require(ps.isEmpty()||Set.of("draft","submitted","withdrawn","returned").contains(p.get("stage")),"已经进入评审，暂不可改动");
                        String title=field(r,"title",160),summary=field(r,"abstract",1500),stage=op.equals("submit")?"submitted":op.equals("draft")?"draft":"withdrawn";
                        if(ps.isEmpty()){require(!op.equals("withdraw"),"无投稿可撤回");change(c,"INSERT INTO forum_paper(id,event_id,author,title,abstract_text,stage,revision) VALUES(?,?,?,?,?,?,1)",id,event,me,title,summary,stage);}
                        else change(c,"UPDATE forum_paper SET title=?,abstract_text=?,stage=?,revision=revision+1 WHERE id=?",title,summary,stage,id);
                    }else{
                        require(!ps.isEmpty(),"投稿不存在");if(op.equals("review")||op.equals("recuse"))allow(me.equals(p.get("reviewer"))&&!me.equals(p.get("author")));else allow(host);
                        switch(op){
                            case "assign"->{String reviewer=field(r,"reviewer",64);require(p.get("stage").equals("submitted")&&!reviewer.equals(p.get("author"))&&!rows(c,"SELECT 1 FROM identities WHERE uid=? AND status='active' AND base_role='student'",reviewer).isEmpty(),"请选择有效的非作者评审者");change(c,"UPDATE forum_paper SET reviewer=?,stage='reviewing',revision=revision+1 WHERE id=?",reviewer,id);}
                            case "recuse"->{require(p.get("stage").equals("reviewing"),"当前不可回避");change(c,"UPDATE forum_paper SET reviewer=NULL,stage='submitted',revision=revision+1 WHERE id=?",id);}
                            case "review"->{require(p.get("stage").equals("reviewing"),"当前不在评审中");change(c,"UPDATE forum_paper SET internal_note=?,feedback=?,stage='reviewed',revision=revision+1 WHERE id=?",field(r,"internal",500),field(r,"feedback",500),id);}
                            case "accept","return"->{require(p.get("stage").equals("reviewed"),"需先完成人工评审");change(c,"UPDATE forum_paper SET stage=?,revision=revision+1 WHERE id=?",op.equals("accept")?"accepted":"returned",id);}
                            case "schedule"->{require(p.get("stage").equals("accepted"),"仅录取议题可排期");long from=param(r,"starts",0),to=param(r,"ends",0),pad=param(r,"buffer",0);require(from<to&&pad>=0&&pad<=120&&from>=number(ev,"starts")&&to<=number(ev,"ends"),"时段须在活动内，缓冲须为0至120分钟");VenueCapacity.validateCapacity(c,field(r,"place",120),1);change(c,"UPDATE forum_paper SET place=?,starts=?,ends=?,buffer_min=?,revision=revision+1 WHERE id=?",field(r,"place",120),from,to,pad,id);}
                            default->throw new IllegalArgumentException("未知操作");
                        }
                    }
                    change(c,"INSERT INTO forum_revision SELECT id,revision,title,abstract_text,stage FROM forum_paper WHERE id=?",id);
                }
            }
            Identity.audit(c,r,u,"forum."+op,String.valueOf(event),"ok","议题征集与排期");c.commit();output(res,Map.of("ok",true));
        }catch(SecurityException ex){res.setStatus(403);output(res,Map.of("error","无权操作此议题"));}
        catch(IllegalArgumentException ex){res.setStatus(400);output(res,Map.of("error",Objects.toString(ex.getMessage(),"输入错误")));}
        catch(Exception ex){log.error("forum failed",ex);res.setStatus(500);output(res,Map.of("error","议题服务暂不可用"));}
    }
}
