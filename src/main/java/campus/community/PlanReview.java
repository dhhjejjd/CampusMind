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

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.ServletContext;
import java.sql.Connection;
import java.util.*;
import static campus.Api.*;
import static campus.Workflow.number;

/** Read-only advisory checks. The plan includes neither reservations nor admission rights. */
public final class PlanReview {
    public record Stop(int id,String title,String place,long starts,long ends){}
    public record Edge(long node,double distance,boolean steps){}
    public record Cost(long node,double distance){}

    // Keep the packaged walking network in this webapp's class loader, never visitor data.
    public static final class Network {
        private final Map<String,Long> anchors=new HashMap<>(), offsets=new HashMap<>();
        private final Map<Long,List<Edge>> roads=new HashMap<>();
        public Network(JsonNode map){
            for(var poi:map.path("pois"))if(poi.path("anchor").asLong()>0){
                anchors.put(poi.path("name").asText(),poi.path("anchor").asLong());
                offsets.put(poi.path("name").asText(),poi.path("gap").asLong());
            }
            var points=map.path("points");
            for(var line:map.path("roads")){
                long a=line.get(0).asLong(),b=line.get(1).asLong();
                boolean steps="steps".equals(line.get(2).asText());
                var x=points.get(Long.toString(a));
                var y=points.get(Long.toString(b));
                double meters=Math.hypot(x.get(0).asDouble()-y.get(0).asDouble(),x.get(1).asDouble()-y.get(1).asDouble());
                roads.computeIfAbsent(a,k->new ArrayList<>()).add(new Edge(b,meters,steps));
                roads.computeIfAbsent(b,k->new ArrayList<>()).add(new Edge(a,meters,steps));
            }
        }
        public long meters(String from,String to,boolean avoid){
            if(from.equals(to))return 0;
            Long a=anchors.get(from),b=anchors.get(to);
            if(a==null||b==null||a.equals(b))return -1;
            var frontier=new PriorityQueue<>(Comparator.comparingDouble(Cost::distance));
            var best=new HashMap<Long,Double>();
            frontier.add(new Cost(a,0));
            best.put(a,0.0);
            while(!frontier.isEmpty()){
                var point=frontier.poll();
                if(point.distance()>best.get(point.node()))continue;
                if(point.node()==b)return Math.round(point.distance())+offsets.get(from)+offsets.get(to);
                for(var edge:roads.getOrDefault(point.node(),List.of())){
                    if(avoid&&edge.steps())continue;
                    double next=point.distance()+edge.distance();
                    if(next<best.getOrDefault(edge.node(),Double.POSITIVE_INFINITY)){
                        best.put(edge.node(),next);
                        frontier.add(new Cost(edge.node(),next));
                    }
                }
            }
            return -1;
        }
    }
    private static volatile Network network;
    public static Network network(ServletContext context){
        if(network==null)synchronized(PlanReview.class){
            if(network==null)try(var stream=context.getResourceAsStream("/assets/campus-geo.json")){
                network=new Network(json.readTree(Objects.requireNonNull(stream)));
            }catch(Exception e){
                log.warn("Walking network unavailable; cross-venue paths will be marked unknown");
                network=new Network(json.createObjectNode());
            }
        }
        return network;
    }
    public static String transfer(Stop a,Stop b,int gap,boolean avoid,Network routes){
        long span=b.starts()-a.ends();
        if(span<0)return "时间冲突";
        // Chinese civil days. A short transfer across midnight still needs enough time.
        if(span>=4*3600 && Math.floorDiv(a.ends()+28800,86400)!=Math.floorDiv(b.starts()+28800,86400))return null;
        long meters=routes.meters(a.place(),b.place(),avoid);
        if(meters<0)return "跨馆路线待核实";
        long seconds=(long)Math.ceil(meters/1.2)+gap*60L;
        if(seconds<=span)return null;
        return "步行与缓冲不足（约需 "+((seconds+59)/60)+" 分钟，间隔 "+(span/60)+" 分钟）";
    }
    public static void add(Connection c,String uid,List<JsonNode> saved,boolean eligible,int gap,boolean avoid,long now,
                    Map<String,Object> response,ServletContext context)throws Exception{
        Map<Integer,List<String>> risks=new LinkedHashMap<>();
        Map<Integer,Long> versions=new LinkedHashMap<>();
        response.put("risks",risks);
        response.put("liveVersions",versions);
        response.put("reviewedAt",now);
        if(saved.isEmpty())return;
        Map<Integer,JsonNode> prior=new LinkedHashMap<>();
        for(var e:saved){
            int id=e.path("id").asInt();
            prior.put(id,e);
            risks.put(id,new ArrayList<>(List.of("已关闭或不可见")));
            versions.put(id,0L);
        }
        var params=new ArrayList<Object>();
        params.add(uid);
        params.addAll(prior.keySet());
        params.add(now);
        params.add(now);
        String placeholders=String.join(",",Collections.nCopies(prior.size(),"?"));
        // Read just the saved IDs plus this student's active, mandatory stops.
        String sql="""
            SELECT e.id,e.title,e.place,e.starts,e.ends,e.deadline,e.capacity,e.revision,t.state,t.expires,
              COALESCE(a.register_at,0) register_at,
              (SELECT COUNT(*) FROM tickets b WHERE b.event_id=e.id AND b.state IN ('booked','in','offered')) occupied,
              (SELECT COUNT(*) FROM tickets w WHERE w.event_id=e.id AND w.state='waiting') waiting
            FROM events e LEFT JOIN tickets t ON t.event_id=e.id AND t.student=?
              LEFT JOIN attendance_rule a ON a.event_id=e.id
            WHERE e.phase='live' AND (e.id IN (%s) OR (e.ends>? AND
              (t.state IN ('booked','in') OR (t.state='offered' AND t.expires>?))))
            ORDER BY e.starts,e.id
            """.formatted(placeholders);
        var events=rows(c,sql,params.toArray());
        var shifts=rows(c,"SELECT s.starts,s.ends FROM event_shift s JOIN events e ON e.id=s.event_id WHERE s.student=? AND s.stage='accepted' AND e.phase='live' AND s.ends>?",uid,now);
        List<Stop> timeline=new ArrayList<>();
        for(var event:events){
            int id=(int)number(event,"id");
            var stop=new Stop(id,(String)event.get("title"),(String)event.get("place"),number(event,"starts"),number(event,"ends"));
            String ticket=Objects.toString(event.get("state"),"");
            boolean required=ticket.equals("booked")||ticket.equals("in")||(ticket.equals("offered")&&number(event,"expires")>now);
            if(!prior.containsKey(id)){if(required)timeline.add(stop);continue;}
            var old=prior.get(id);
            var why=risks.get(id);
            why.clear();
            versions.put(id,number(event,"revision"));
            if(stop.ends()<=now){why.add("已结束");continue;}
            if(old.path("starts").asLong()!=stop.starts()||old.path("ends").asLong()!=stop.ends())why.add("时间已调整");
            else if(!old.path("place").asText().equals(stop.place()))why.add("地点已调整");
            else if(number(event,"revision")!=old.path("revision").asLong()||!old.path("title").asText().equals(stop.title()))why.add("场次已更新");
            if(required)timeline.add(stop);
            else if(!ticket.isEmpty())why.add(ticket.equals("waiting")?"候补中":"请核对票夹");
            else if(!eligible)why.add("请核对参与资格");
            else if(stop.starts()<=now)why.add("已开始");
            else if(now>=number(event,"deadline"))why.add("报名已截止");
            else if(now>=number(event,"register_at")){
                if(number(event,"waiting")>0)why.add("需排队候补");
                else if(number(event,"capacity")<=number(event,"occupied"))why.add("暂无余位");
                else timeline.add(stop);
            }
            if(shifts.stream().anyMatch(d->number(d,"starts")<stop.ends()&&stop.starts()<number(d,"ends")))
                why.add("与已接受岗位冲突");
        }
        for(int i=1;i<timeline.size();i++){
            var b=timeline.get(i);
            for(int j=0;j<i;j++){
                var a=timeline.get(j);
                if(!prior.containsKey(a.id())&&!prior.containsKey(b.id()))continue;
                if(j!=i-1&&a.ends()<=b.starts())continue;
                String label=transfer(a,b,gap,avoid,network(context));
                if(label==null)continue;
                if(prior.containsKey(a.id()))risks.get(a.id()).add(label+" · "+b.title());
                if(prior.containsKey(b.id()))risks.get(b.id()).add(label+" · "+a.title());
            }
        }
    }
}
