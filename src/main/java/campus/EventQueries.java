package campus;

import campus.access.Accounts;
import campus.access.Identity;
import campus.booking.Attendance;
import campus.booking.TicketActions;
import campus.booking.Workflow;
import campus.catalog.PublicCatalog;
import campus.community.MoveAnswer;
import campus.community.PlanReview;
import campus.event.RosterExport;
import campus.infra.CampusRelay;
import campus.infra.RuntimeSettings;
import campus.infra.Values;
import campus.study.StudyMatch;
import campus.venue.RehearsalSnapshot;
import campus.venue.VenueAgent;
import campus.venue.VenueDirectory;
import campus.venue.VenueImpact;
import com.baomidou.dynamic.datasource.annotation.DS;
import com.google.common.base.Preconditions;
import jakarta.servlet.http.*;
import java.util.*;
import java.util.concurrent.ThreadLocalRandom;
import javax.sql.DataSource;
import org.apache.commons.lang3.StringUtils;
import org.springframework.jdbc.datasource.TransactionAwareDataSourceProxy;
import org.springframework.transaction.annotation.*;
import static campus.Api.registrationStates;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.json;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.RuntimeSettings.log;

@org.springframework.stereotype.Service
@DS("primary")
@Transactional(readOnly=true,isolation=Isolation.REPEATABLE_READ,rollbackFor=Exception.class)
public class EventQueries {
    private final CampusRelay relay;
    private final DataSource db;
    public EventQueries(CampusRelay relay,DataSource ds){
        this.relay=relay;
        this.db=new TransactionAwareDataSourceProxy(ds);
    }

    public void rehearsal(Identity.User principal,HttpServletRequest req,HttpServletResponse res)throws Exception{
        allow(req.getHeader("X-Campus-Grant")==null);
        int id=whole(req,"id",1,Integer.MAX_VALUE);
        int revision=whole(req,"revision",1,Integer.MAX_VALUE);
        int desks=whole(req,"desks",0,10000),extra=whole(req,"extra",0,10000);
        String previous=req.getParameter("snapshot");
        Values.require(previous==null || req.getParameterValues("snapshot").length==1 && previous.matches("[a-f0-9]{64}"),"预演信息无效");
        try(var c=db.getConnection()){
            var roster=RehearsalSnapshot.read(c,id,revision,principal,Values.now());
            if(previous!=null && !previous.equals(roster.snapshot()))
                throw RehearsalSnapshot.conflict("报名、组队或签到已变化，请重新预演。");
            res.setHeader("X-Read-Source","primary");
            output(res,RehearsalSnapshot.preview(roster,desks,extra));
        }
    }

    private static int whole(HttpServletRequest r,String key,int min,int max){
        String[] values=r.getParameterValues(key);
        Values.require(values!=null && values.length==1 && values[0].matches("[0-9]{1,10}"),"请填写工位数量");
        long n=Long.parseLong(values[0]);
        Values.require(n>=min && n<=max,"请检查数量范围");
        return (int)n;
    }

    public void venueImpact(int id,Identity.User principal,HttpServletRequest req,HttpServletResponse res)throws Exception{
        try(var c=db.getConnection()){
            var revision=Values.param(req,"revision",-1);
            Values.require(revision>0,"请带上当前活动版本");
            output(res,VenueImpact.compare(c,id,principal,revision,VenueDirectory.text(req,"needs"),
                Values.now(),PlanReview.network(req.getServletContext())));
        }
    }

    public void venueCompare(int id,Identity.User principal,HttpServletRequest req,HttpServletResponse res)throws Exception{
        String who=principal.effective();
        try(var c=db.getConnection()){
            output(res,VenueDirectory.compare(c,req,id,who));
        }
    }

    public void venueRoster(int id,Identity.User principal,HttpServletRequest req,HttpServletResponse res)throws Exception{
        String who=principal.effective();
        try(var c=db.getConnection()){
            output(res,VenueDirectory.roster(c,id,field(req,"batch",36),who));
        }
    }

    public void venueDirectory(int id,Identity.User principal,HttpServletRequest req,HttpServletResponse res)throws Exception{
        String who=principal.effective();
        try(var c=db.getConnection()){
            allow(Accounts.role(who).equals("admin"));output(res,rows(c,"SELECT * FROM campus_venues ORDER BY name"));
        }
    }

    public void board(int id,Identity.User principal,HttpServletRequest req,HttpServletResponse res)throws Exception{
        String who=principal.effective();
        try(var c=db.getConnection()){

            var data=new LinkedHashMap<String,Object>();
            data.put("events",rows(c,"SELECT e.id,e.title,e.place,v.id venue_id,(SELECT r.floor_no FROM event_room r WHERE r.event_id=e.id AND r.venue=e.place) floor_no,(SELECT r.room_name FROM event_room r WHERE r.event_id=e.id AND r.venue=e.place) room_name,e.starts,e.ends,e.deadline,e.capacity,e.revision,e.phase,COALESCE((SELECT register_at FROM attendance_rule WHERE event_id=e.id),0) register_at,COUNT(CASE WHEN t.state IN ('booked','in') THEN 1 END) booked,COUNT(CASE WHEN t.state='in' THEN 1 END) arrived,COUNT(CASE WHEN t.state='waiting' THEN 1 END) waiting,COUNT(CASE WHEN t.state='offered' THEN 1 END) offered FROM events e LEFT JOIN campus_venues v ON v.name=e.place LEFT JOIN tickets t ON t.event_id=e.id WHERE "+PublicCatalog.PUBLISHED+" GROUP BY e.id,v.id ORDER BY e.id"));
            data.put("venues",rows(c,"SELECT id,name FROM campus_venues ORDER BY name"));data.put("entries",rows(c,"SELECT h.venue_id,h.venue_name,COUNT(*) n"+PublicCatalog.VALID_ENTRIES+" GROUP BY h.venue_id,h.venue_name"));data.put("updated",System.currentTimeMillis());
            data.put("recent",rows(c,"SELECT h.venue_name place,h.at_time,COUNT(*) n"+PublicCatalog.VALID_ENTRIES+" GROUP BY h.venue_name,h.at_time ORDER BY h.at_time DESC LIMIT 24"));data.put("trend",rows(c,"SELECT FLOOR(h.at_time/300)*300 bucket,COUNT(*) n"+PublicCatalog.VALID_ENTRIES+" AND h.at_time>=? AND h.at_time<=? GROUP BY bucket ORDER BY bucket",(((long)data.get("updated")/1000)/300-11)*300,(long)data.get("updated")/1000));data.put("mode",LOCAL?"本机集成":"分布式");registrationStates(data);output(res,data);
        }
    }

    public void state(int id,Identity.User principal,HttpServletRequest req,HttpServletResponse res)throws Exception{
        String who=principal.effective();
        try(var c=db.getConnection()){
            allow(!who.isEmpty());var data=new LinkedHashMap<String,Object>();data.put("venues",rows(c,"SELECT id,name,seats,availability FROM campus_venues ORDER BY name"));data.put("events",rows(c,"SELECT e.*,(SELECT r.floor_no FROM event_room r WHERE r.event_id=e.id AND r.venue=e.place) floor_no,(SELECT r.room_name FROM event_room r WHERE r.event_id=e.id AND r.venue=e.place) room_name, CASE WHEN "+PublicCatalog.VISIBLE+" THEN 1 ELSE 0 END public_catalog, COALESCE((SELECT register_at FROM attendance_rule WHERE event_id=e.id),0) register_at, (SELECT COUNT(*) FROM tickets WHERE event_id=e.id AND state IN ('booked','in')) booked,(SELECT COUNT(*) FROM tickets WHERE event_id=e.id AND state='offered') offered,(SELECT COUNT(*) FROM tickets WHERE event_id=e.id AND state='in') arrived,(SELECT COUNT(*) FROM tickets WHERE event_id=e.id AND state='waiting') waiting FROM events e WHERE phase='live' OR ?='admin' OR owner=? OR EXISTS(SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student=?) ORDER BY id",Accounts.role(who),who,who));
            if (principal.role().equals("student") && principal.uid().equals(who) && principal.scope().isEmpty()) {
                for (var event : (List<Map<String,Object>>) data.get("events")) {
                    if (!"live".equals(event.get("phase"))) continue;
                    String topic = StudyMatch.peerTopic((String) event.get("title"));
                    if (!topic.isEmpty()) event.put("peer_topic", topic);
                }
            }
            if(RuntimeSettings.LOCAL&&!rows(c,"SELECT 1 FROM information_schema.tables WHERE table_name='sample183'").isEmpty()){
                var guide=new HashMap<Integer,Map<String,Object>>();
                for(var row:rows(c,"SELECT event_id,title,intro FROM sample183"))
                    guide.put(((Number)row.get("event_id")).intValue(),row);
                for(var event:(List<Map<String,Object>>)data.get("events")){
                    var sample=guide.get(((Number)event.get("id")).intValue());
                    if(sample!=null&&sample.get("title").equals(event.get("title")))event.put("sample_intro",sample.get("intro"));
                }
            }
            if(principal.role().equals("gate")){
              var accessible=new ArrayList<Map<String,Object>>();
              for(var e:(List<Map<String,Object>>)data.get("events"))if(Attendance.worker(principal,e)){
                var rule=Attendance.rule(c,e);
                e.put("can_checkin",!"closed".equals(rule.mode()));
                e.put("entrance",rule.entrance());
                e.put("gate_start",rule.start());
                e.put("gate_stop",rule.stop());
                accessible.add(e);
              }
              data.put("events",accessible);
            }
            if(Workflow.club(who)||Accounts.role(who).equals("admin")){
              data.put("changes",VenueAgent.batches(c,who));
              data.put("reviewNotes",rows(c,"SELECT n.event_id,n.body FROM notices n JOIN events e ON e.id=n.event_id WHERE e.phase IN ('rejected','pending') AND n.student=e.owner AND n.body LIKE '审批退回：%' AND (?='admin' OR e.owner=?) AND n.id=(SELECT MAX(n2.id) FROM notices n2 WHERE n2.event_id=e.id AND n2.student=e.owner AND n2.body LIKE '审批退回：%')",Accounts.role(who),who));
            }
            if(Accounts.role(who).equals("student") && principal.scope().isEmpty()
               && principal.uid().equals(who))MoveAnswer.state(c,who,data);
            data.put("notices",rows(c,"SELECT * FROM notices WHERE student=? ORDER BY id DESC LIMIT 100",who));
            data.put("audit",rows(c,"SELECT l.* FROM audit_log l JOIN events e ON e.id=l.event_id WHERE ?='admin' OR e.owner=? OR (e.gate_user=? AND l.action='/checkin') ORDER BY l.id DESC LIMIT 15",Accounts.role(who),who,who));
            data.put("summary",rows(c,"SELECT n.event_id,COUNT(*) notifications,SUM(n.seen) shown,SUM(n.is_read) viewed,SUM(n.ack) confirmed FROM notices n JOIN events e ON e.id=n.event_id WHERE ?='admin' OR e.owner=? GROUP BY n.event_id",Accounts.role(who),who));
            data.put("trend",rows(c,"SELECT FLOOR(at_time/300)*300 bucket,COUNT(*) n FROM entry_history WHERE at_time>=? GROUP BY bucket ORDER BY bucket",Values.now()-3600));

            long updated=System.currentTimeMillis();
            data.put("mine",TicketActions.mine(c,who,updated/1000,principal.role().equals("student")));
            data.put("updated",updated);data.put("mode",LOCAL?"本机集成":"分布式");registrationStates(data);output(res,data);
        }
    }

    public void detail(int id,Identity.User principal,HttpServletRequest req,HttpServletResponse res)throws Exception{
        String who=principal.effective();
        var cache=relay.cache; var hot=relay.hot;
        try(var c=db.getConnection()){
            boolean guest=who.isEmpty();if(hot.missing(id,guest))throw new IllegalArgumentException("Event unavailable");var version=rows(c,"SELECT revision FROM events e WHERE id=? AND phase='live'"+(who.isEmpty()?" AND "+PublicCatalog.VISIBLE:""),id);if(version.isEmpty())hot.absent(id,guest);Preconditions.checkArgument(!version.isEmpty(),"活动未发布");String key="event:"+id+":"+version.get(0).get("revision");Object hit=null;try{if(cache!=null)hit=cache.get(key);}catch(RuntimeException e){log.warn("cache unavailable");}
            hot.count(hit==null?"miss":"hit");res.setHeader("X-Cache",cache==null?"BYPASS":hit==null?"MISS":"HIT");if(hit==null){var details=rows(c,"SELECT title,place FROM events WHERE id=?",id);hit=json.writeValueAsString(details);try{if(cache!=null)cache.set(key,270+ThreadLocalRandom.current().nextInt(61),hit);}catch(RuntimeException ex){log.warn("cache write unavailable");}}res.setContentType("application/json;charset=UTF-8");res.getWriter().print(hit);
        }
    }

    public void export(int id,Identity.User principal,HttpServletRequest req,HttpServletResponse res)throws Exception{
        String who=principal.effective();
        try(var c=db.getConnection()){

            String purpose=StringUtils.defaultIfBlank(req.getParameter("purpose"),"roster");
            if(Set.of("roster","review","school-review").contains(purpose))req.setAttribute("exportPurpose",purpose);
            RosterExport.write(c,res,who,id,purpose);
            
        }
    }

    public void recommend(int id,Identity.User principal,HttpServletRequest req,HttpServletResponse res)throws Exception{
        String who=principal.effective();
        var graph=relay.graph;
        try(var c=db.getConnection()){
            allow(Accounts.role(who).equals("student"));
            if(rows(c,"SELECT uid FROM identities WHERE uid=? AND eligible=1 AND personalized=1 AND status='active'",who).isEmpty()){
                output(res,List.of());return;
            }
            if(graph==null)throw new IllegalStateException("Neo4j unavailable");
            try(var g=graph.session()){
                var candidates=g.run("MATCH (s:Student {id:$id})-[:JOINED]->(:Activity)<-[:JOINED]-(peer:Student)-[:JOINED]->(a:Activity) "
                    +"WHERE peer<>s AND NOT (s)-[:JOINED]->(a) RETURN a.id AS id,count(DISTINCT peer) AS peers ORDER BY peers DESC,id",
                    Map.of("id",who)).list(r->r.asMap());
                var visible=new ArrayList<Map<String,Object>>();
                long now=Values.now();
                for(var a:candidates){
                    var current=rows(c,PublicCatalog.RECOMMENDABLE,a.get("id"),now,now,who);
                    if(current.isEmpty())continue;
                    var event=current.get(0);
                    event.put("peers",a.get("peers"));
                    visible.add(event);
                    if(visible.size()==5)break;
                }
                output(res,visible);
            }
        }
    }
}
