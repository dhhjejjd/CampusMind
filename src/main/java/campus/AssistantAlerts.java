package campus;

import campus.access.Identity;
import campus.catalog.PublicCatalog;
import campus.event.StudentRecommendations;
import campus.infra.Jdbc;
import jakarta.servlet.http.*;
import java.sql.Connection;
import java.time.*;
import java.util.*;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.RuntimeSettings.log;

public final class AssistantAlerts {
    public static final String RULE="CREATE TABLE IF NOT EXISTS assistant_alert(owner_uid VARCHAR(64) PRIMARY KEY,lead_min INT NOT NULL,topic VARCHAR(16) NOT NULL,week_day INT NOT NULL,at_hour INT NOT NULL,quiet INT NOT NULL,paused INT NOT NULL,revision INT NOT NULL)";
    public static final String SENT="CREATE TABLE IF NOT EXISTS assistant_delivery(owner_uid VARCHAR(64) NOT NULL,delivery_key VARCHAR(100) NOT NULL,event_id INT NOT NULL,sent_at BIGINT NOT NULL,PRIMARY KEY(owner_uid,delivery_key))";
    public static void init(Connection c)throws Exception{change(c,RULE);change(c,SENT);}
    public static int n(Map<String,Object> x,String k){return ((Number)x.get(k)).intValue();}
    public static int value(HttpServletRequest r,String k,int min,int max){
        int x=Integer.parseInt(r.getParameter(k));
        if(x<min||x>max)throw new IllegalArgumentException();
        return x;
    }
    public static final String SELECT="SELECT * FROM assistant_alert WHERE owner_uid=?";
    public static void serve(HttpServletRequest r,HttpServletResponse out)throws java.io.IOException{
        out.setHeader("Cache-Control","private,no-store");
        r.setCharacterEncoding("UTF-8");
        r.setAttribute("trace",UUID.randomUUID().toString());
        try(var c=db(r,"primary")){
            var u=Identity.identify(c,r);
            if(!"student".equals(u.role())||!u.scope().isEmpty()||r.getHeader("X-Campus-Grant")!=null)throw new SecurityException();
            String uid=u.uid();
            if(LOCAL)init(c);
            if("POST".equals(r.getMethod())){
                int rev=value(r,"revision",0,Integer.MAX_VALUE),lead=value(r,"lead_min",0,120),day=value(r,"week_day",0,7),hour=value(r,"at_hour",8,21),quiet=value(r,"quiet",0,1),paused=value(r,"paused",0,1);
                String topic=Objects.toString(r.getParameter("topic"),"");
                if(!Set.of(0,15,30,60,120).contains(lead)||!StudentRecommendations.Preference.read(topic,"0","0").interest().equals(topic))throw new IllegalArgumentException();
                c.setAutoCommit(false);
                try{
                    rows(c,"SELECT uid FROM identities WHERE uid=? FOR UPDATE",uid);
                    var old=rows(c,SELECT+" FOR UPDATE",uid);
                    if(rev!=(old.isEmpty()?0:n(old.get(0),"revision"))){
                        c.rollback();out.setStatus(409);output(out,Map.of("error","提醒已在其他设备更新，请重新打开"));return;
                    }
                    if(old.isEmpty())change(c,"INSERT INTO assistant_alert(owner_uid,lead_min,topic,week_day,at_hour,quiet,paused,revision) VALUES(?,?,?,?,?,?,?,1)",uid,lead,topic,day,hour,quiet,paused);
                    else change(c,"UPDATE assistant_alert SET lead_min=?,topic=?,week_day=?,at_hour=?,quiet=?,paused=?,revision=revision+1 WHERE owner_uid=?",lead,topic,day,hour,quiet,paused,uid);
                    Identity.audit(c,r,u,"alerts.save",uid,"ok","更新站内提醒");
                    c.commit();
                }catch(Exception e){c.rollback();throw e;}
            }else if(!"GET".equals(r.getMethod())){out.setStatus(405);return;}
            var config=rows(c,SELECT,uid);
            output(out,Map.of("settings",config.isEmpty()?Map.of("revision",0):config.get(0),"recent",rows(c,"SELECT MIN(d.delivery_key) delivery_key,d.event_id,d.sent_at,e.title,COUNT(*) AS reasons FROM assistant_delivery d JOIN events e ON e.id=d.event_id WHERE d.owner_uid=? GROUP BY d.event_id,d.sent_at,e.title ORDER BY d.sent_at DESC,d.event_id DESC LIMIT 8",uid)));
        }catch(SecurityException e){out.setStatus(403);output(out,Map.of("error","请使用本人学生账号"));}
        catch(IllegalArgumentException e){out.setStatus(400);output(out,Map.of("error","请核对提醒参数"));}
        catch(Exception e){out.setStatus(503);output(out,Map.of("error","提醒设置暂不可用"));}
    }
    public static boolean send(Connection c,String uid,String key,Map<String,Object> event,String body,long now)throws Exception{
        if(!rows(c,"SELECT event_id FROM assistant_delivery WHERE owner_uid=? AND delivery_key=?",uid,key).isEmpty())return false;
        int id=n(event,"id");
        change(c,"INSERT INTO assistant_delivery(owner_uid,delivery_key,event_id,sent_at) VALUES(?,?,?,?)",uid,key,id,now);
        change(c,"INSERT INTO notices(event_id,student,body) VALUES(?,?,?)",id,uid,body);
        return true;
    }
    public static void execute(Connection c,String uid,long now)throws Exception{
        var config=rows(c,SELECT+" FOR UPDATE",uid);
        if(config.isEmpty())return;
        var rule=config.get(0);
        var clock=Instant.ofEpochSecond(now).atZone(StudentRecommendations.ZONE);
        int hour=clock.getHour();
        if(n(rule,"paused")==1||n(rule,"quiet")==1&&(hour<8||hour>=22))return;
        int lead=n(rule,"lead_min");
        if(lead>0){
            var upcoming=rows(c,"SELECT e.id,e.starts,e.place FROM events e JOIN tickets t ON t.event_id=e.id WHERE t.student=? AND t.state='booked' AND "+PublicCatalog.PUBLISHED+" AND e.starts>? AND e.starts<=?",uid,now,now+lead*60L);
            for(var e:upcoming){
                long start=((Number)e.get("starts")).longValue();
                send(c,uid,"before:"+e.get("id")+":"+start,e,"行前提醒 · "+StudentRecommendations.stamp(start)+" 开始，地点："+e.get("place")+"。请查看最新票据。",now);
            }
        }
        String topic=rule.get("topic").toString();
        String weekKey="week:"+clock.toLocalDate();
        boolean week=n(rule,"week_day")==clock.getDayOfWeek().getValue()&&hour>=n(rule,"at_hour")&&rows(c,"SELECT event_id FROM assistant_delivery WHERE owner_uid=? AND delivery_key=?",uid,weekKey).isEmpty();
        if(!week&&topic.isEmpty())return;
        var pref=StudentRecommendations.Preference.read(topic,"0","0");
        String sql="SELECT e.id,e.title,e.starts,e.place FROM events e WHERE "+PublicCatalog.PUBLISHED+" AND e.starts>? AND e.deadline>? AND NOT EXISTS(SELECT 1 FROM attendance_rule a WHERE a.event_id=e.id AND a.register_at>?) AND NOT EXISTS(SELECT 1 FROM tickets t WHERE t.student=? AND t.event_id=e.id) AND e.capacity>(SELECT COUNT(*) FROM tickets p WHERE p.event_id=e.id AND p.state IN ('booked','offered','in')) AND NOT EXISTS(SELECT 1 FROM tickets t JOIN events x ON x.id=t.event_id WHERE t.student=? AND (t.state='booked' OR t.state='in' OR (t.state='offered' AND t.expires>?)) AND x.phase='live' AND x.starts<e.ends AND x.ends>e.starts) ORDER BY e.starts,e.id";
        var candidates=rows(c,sql,now,now,now,uid,uid,now);
        Map<String,Object> weekly=null;
        int added=0;var sent=new HashSet<Integer>();
        for(var e:candidates){
            long start=((Number)e.get("starts")).longValue();
            boolean match=pref.likes(e.get("title").toString());
            if(week&&start<now+604800&&(weekly==null||match&&!pref.likes(weekly.get("title").toString())))weekly=e;
            if(match&&added<3&&send(c,uid,"topic:"+e.get("id"),e,"主题订阅 · "+topic+" · "+StudentRecommendations.stamp(start)+"，当前有余位。",now)){added++;sent.add(n(e,"id"));}
        }
        if(weekly!=null&&sent.contains(n(weekly,"id")))change(c,"INSERT INTO assistant_delivery(owner_uid,delivery_key,event_id,sent_at) VALUES(?,?,?,?)",uid,weekKey,n(weekly,"id"),now);
        else if(weekly!=null)send(c,uid,weekKey,weekly,"每周推荐 · "+StudentRecommendations.stamp(((Number)weekly.get("starts")).longValue())+"，与已确认及预留活动无重叠。",now);
    }
    public static void tick(Jdbc database){
        try(var c=database.open("primary")){
            var users=rows(c,"SELECT owner_uid FROM assistant_alert WHERE paused=0 AND (lead_min>0 OR week_day>0 OR topic<>'')");
            c.setAutoCommit(false);
            for(var user:users){
                try{execute(c,user.get("owner_uid").toString(),Instant.now().getEpochSecond());c.commit();}
                catch(Exception e){c.rollback();log.warn("alert dispatch deferred: {}",e.getClass().getSimpleName());}
            }
        }catch(Exception e){log.warn("alert worker unavailable: {}",e.getClass().getSimpleName());}
    }
}
