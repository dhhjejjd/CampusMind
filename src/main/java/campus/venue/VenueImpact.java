package campus.venue;

import campus.IDs;
import campus.Identity;
import campus.Option;
import campus.User;
import campus.seats;
import campus.study.Pair;
import campus.community.Network;
import campus.community.PlanReview;
import campus.community.Stop;
import static campus.Api.*;
import static campus.Workflow.*;

import java.sql.Connection;
import java.sql.SQLException;
import java.util.*;
import static campus.Api.allow;
import static campus.Api.rows;
import static campus.Workflow.*;

/** Read-only impact estimate. Never reads private plans, calendars, chat or the location of a person. */
public final class VenueImpact {
    public static final int K=10, SHIFT=20*60, BUFFER_MIN=15, MAX_ROWS=50000;
    public static final class Changed extends IllegalArgumentException {}
    private record Option(String kind,String place,String venueId,long venueVersion,long seats,long starts,long ends,
                          List<String> blockers,List<String> warnings) {}
    private enum Risk { UNKNOWN, CONFLICT, CLEAR }
    private record Pair(PlanReview.Stop a,PlanReview.Stop b) {}

    public static Map<String,Object> compare(Connection c,int id,Identity.User u,long revision,String needs,long now,
                                      PlanReview.Network network)throws SQLException {
        boolean admin=u.role().equals("admin")&&u.scope().isEmpty()&&u.uid().equals(u.effective());
        boolean club=u.role().equals("club")&&!u.effective().isEmpty()&&
            (u.scope().isEmpty()?u.effective().equals(u.uid()):u.effective().equals(u.scope()));
        allow(admin||club);
        var events=rows(c,"SELECT id,owner,phase,revision,capacity,place,starts,ends FROM events WHERE id=?",id);
        allow(!events.isEmpty()&&(admin||u.effective().equals(events.get(0).get("owner"))));
        var e=events.get(0);
        if(number(e,"revision")!=revision)throw new Changed();
        require("live".equals(e.get("phase"))&&number(e,"ends")>now,"只能模拟尚未结束的已发布活动");
        require(needs.length()<=250,"设施要求过长");
        var notes=new ArrayList<String>();
        notes.add("估算只核对正式票与已签到票。"+(admin?"校方汇总已发布场次。":"只比较本社团主办的已发布场次。")+"未读取私人日程、候补、个人位置或其他出行方式。");
        notes.add("前后 4 小时内的相邻场次按步行每秒 1.2 米及 15 分钟缓冲核对。无相邻记录或路径不明记为未知，不能据此预测实际到场。");
        notes.add("延后 20 分钟只供推演，不会修改排期。换场须另行预览、提交并经校方批准。");
        var venues=rows(c,"SELECT id,name,version,seats,availability,equipment FROM campus_venues ORDER BY id");
        String initial=(String)e.get("place");
        var current=venues.stream().filter(v->v.get("name").equals(initial)).findFirst().orElse(null);
        boolean staffing=!rows(c,"SELECT 1 FROM event_shift WHERE event_id=? AND stage IN ('pending','accepted') LIMIT 1",id).isEmpty();
        boolean devices=!rows(c,"SELECT 1 FROM event_resource WHERE event_id=? AND kind='device' LIMIT 1",id).isEmpty();
        List<Option> options=new ArrayList<>(),alternatives=new ArrayList<>();
        options.add(option(c,e,current,"current",needs,staffing,devices,now,network));
        for(var v:venues)if(!initial.equals(v.get("name"))&&!VenueDirectory.RETIRED.contains(v.get("name")))
            alternatives.add(option(c,e,v,"venue",needs,staffing,devices,now,network));
        alternatives.stream().sorted(Comparator.comparingInt((Option o)->o.blockers().size())
            .thenComparingInt(o->o.warnings().size()).thenComparingLong(Option::seats).thenComparing(Option::venueId))
            .limit(2).forEach(options::add);
        if(alternatives.size()<2)notes.add("可比选的场馆不足两个，未补造场馆。");
        options.add(option(c,e,current,"delay",needs,staffing,devices,now,network));
        var impacts=new ArrayList<Map<String,Object>>();
        if(!u.scope().isEmpty())notes.add("受委托身份只能模拟场地与排期，不提供跨活动票据交集。");
        else impacts=aggregate(c,id,admin?null:u.uid(),options,network,notes);
        var result=new ArrayList<Map<String,Object>>();
        for(int i=0;i<options.size();i++){
            var x=options.get(i);
            Map<String,Object> row=new LinkedHashMap<>();
            row.put("kind",x.kind());row.put("place",x.place());
            row.put("venueId",x.venueId());row.put("venueVersion",x.venueVersion());
            row.put("starts",x.starts());row.put("ends",x.ends());
            row.put("capacity",number(e,"capacity"));row.put("seats",x.seats());
            row.put("blockers",x.blockers());row.put("warnings",x.warnings());
            row.put("canPreview",club&&x.kind().equals("venue")&&x.blockers().isEmpty());
            row.put("impact",impacts.isEmpty()?null:impacts.get(i));
            result.add(row);
        }
        return Map.of("eventId",id,"revision",revision,"checkedAt",now,"scope",admin?"campus":"owned",
                "threshold",K,"scenarios",result,"notes",notes);
    }

    private static Option option(Connection c,Map<String,Object> e,Map<String,Object> v,String kind,String needs,
                            boolean staffing,boolean devices,long now,PlanReview.Network network)throws SQLException {
        int id=(int)number(e,"id");
        int shift=kind.equals("delay")?SHIFT:0;
        long from=number(e,"starts")+shift,to=number(e,"ends")+shift;
        var reasons=new ArrayList<String>();
        var warnings=new ArrayList<String>();
        String place=v==null?(String)e.get("place"):(String)v.get("name");
        if(v==null||VenueDirectory.RETIRED.contains(place))reasons.add("场馆档案不可用");
        else{
            if(!"open".equals(v.get("availability")))reasons.add("场馆维护中");
            if(number(e,"capacity")>number(v,"seats"))reasons.add("核定座位不足");
            var missing=VenueDirectory.tags(needs);
            missing.removeAll(VenueDirectory.tags((String)v.get("equipment")));
            if(!missing.isEmpty())reasons.add("场馆设施不满足所选要求");
        }
        // Same availability rule as the write path, but do not expose the other event's title or time.
        try{conflict(c,id,place,from,to);}
        catch(IllegalArgumentException ex){reasons.add(ex.getMessage().startsWith("场地冲突")?"场地时段冲突":ex.getMessage());}
        if(shift!=0 && now>=number(e,"starts"))reasons.add("已开始，不可整体延后");
        if(shift!=0 && staffing && !rows(c,"""
            SELECT 1 FROM event_shift a JOIN event_shift b ON b.student=a.student AND b.event_id<>a.event_id
            WHERE a.event_id=? AND a.stage IN ('pending','accepted') AND b.stage IN ('pending','accepted')
            AND a.starts+? < b.ends AND a.ends+? > b.starts LIMIT 1
            """,id,shift,shift).isEmpty())reasons.add("同步顺延会与已有排班重叠");
        if(staffing&&!kind.equals("current"))warnings.add("已有排班，需重新确认岗位时间及到场条件");
        if(devices&&!kind.equals("current"))warnings.add("已核对共用设备时段，仍需确认现场搬运条件");
        if(kind.equals("venue")&&network.meters((String)e.get("place"),place,false)<0)
            warnings.add("原址与备选场馆之间缺少可核实路径");
        return new Option(kind,place,v==null?"":(String)v.get("id"),v==null?0:number(v,"version"),
                            v==null?0:number(v,"seats"),from,to,reasons,warnings);
    }

    // Return one vector per eligible ticket. Numeric ticket IDs remain in process and are not returned or logged.
    private static ArrayList<Map<String,Object>> aggregate(Connection c,int id,String owner,List<Option> options,
                                                  PlanReview.Network network,List<String> notes)throws SQLException {
        var result=new ArrayList<Map<String,Object>>();
        String sql="""
            SELECT t.id ticket,e.id,e.starts,e.ends,e.place FROM tickets t
            LEFT JOIN (tickets o JOIN events e ON e.id=o.event_id AND e.phase='live'
                AND o.state IN ('booked','in') AND e.ends>=? AND e.starts<=?
            """+(owner==null?"":" AND e.owner=? ")+"""
            ) ON o.student=t.student AND o.event_id<>t.event_id
            WHERE t.event_id=? AND t.state IN ('booked','in') LIMIT 50001
            """;
        long start=options.get(0).starts()-14400,end=options.get(0).ends()+SHIFT+14400;
        var neighbors=new HashMap<Long,List<PlanReview.Stop>>();
        var raw=owner==null?rows(c,sql,start,end,id):rows(c,sql,start,end,owner,id);
        if(raw.size()>MAX_ROWS){notes.add("可比记录超过计算范围，本次没有发布部分结果。");return result;}
        for(var r:raw){
            var list=neighbors.computeIfAbsent(number(r,"ticket"),k->new ArrayList<>());
            if(r.get("id")!=null)list.add(new PlanReview.Stop((int)number(r,"id"),"",(String)r.get("place"),number(r,"starts"),number(r,"ends")));
        }
        var vectors=new HashMap<List<Risk>,Integer>();
        var cache=new HashMap<Pair,Risk>();
        for(var list:neighbors.values()){
            var vector=new ArrayList<Risk>();
            for(var scenario:options){
                var target=new PlanReview.Stop(id,"",scenario.place(),scenario.starts(),scenario.ends());
                vector.add(estimate(list,target,network,cache));
            }
            vectors.merge(vector,1,Integer::sum);
        }
        // Suppress the entire comparison if ANY group formed across all columns is too small.
        if(neighbors.size()<K||vectors.values().stream().anyMatch(n->n<K)){
            notes.add("样本或任一跨方案分组不足 10 人。为防止反推，所有人数一并隐藏。");
            return result;
        }
        for(int i=0;i<options.size();i++){
            int assessed=0,conflicts=0,added=0,resolved=0,paired=0;
            for(var entry:vectors.entrySet()){
                int n=entry.getValue();
                var before=entry.getKey().get(0);
                var after=entry.getKey().get(i);
                if(after!=Risk.UNKNOWN)assessed+=n;
                if(after==Risk.CONFLICT)conflicts+=n;
                if(before==Risk.UNKNOWN||after==Risk.UNKNOWN)continue;
                paired+=n;
                if(before==Risk.CLEAR&&after==Risk.CONFLICT)added+=n;
                if(before==Risk.CONFLICT&&after==Risk.CLEAR)resolved+=n;
            }
            var m=new LinkedHashMap<String,Object>();
            m.put("sample",neighbors.size());m.put("assessed",assessed);m.put("unknown",neighbors.size()-assessed);
            m.put("conflicts",assessed==0?null:conflicts);
            m.put("newConflicts",paired==0?null:added);m.put("resolved",paired==0?null:resolved);
            m.put("paired",paired);result.add(m);
        }
        notes.add("新增与化解仅比较两种方案均可判断的人。人数为估计，同一人在同一方案只计算一次。");
        return result;
    }
    private static Risk estimate(List<PlanReview.Stop> list,PlanReview.Stop target,PlanReview.Network network,
                                  Map<Pair,Risk> cache){
        long last=Long.MIN_VALUE,first=Long.MAX_VALUE;
        for(var s:list){
            if(s.starts()<target.ends()&&s.ends()>target.starts())return Risk.CONFLICT;
            if(s.ends()<=target.starts() && target.starts()-s.ends()<=14400)last=Math.max(last,s.ends());
            if(s.starts()>=target.ends() && s.starts()-target.ends()<=14400)first=Math.min(first,s.starts());
        }
        // Equal-time bookings at different places cannot determine the point of departure or arrival.
        PlanReview.Stop prev=null,next=null;
        boolean tiedPrev=false,tiedNext=false;
        for(var s:list){
            if(s.ends()==last){
                if(prev!=null&&!prev.place().equals(s.place()))tiedPrev=true;
                prev=s;
            }
            if(s.starts()==first){
                if(next!=null&&!next.place().equals(s.place()))tiedNext=true;
                next=s;
            }
        }
        Risk a=tiedPrev?Risk.UNKNOWN:prev==null?null:classify(new Pair(prev,target),network,cache);
        Risk b=tiedNext?Risk.UNKNOWN:next==null?null:classify(new Pair(target,next),network,cache);
        if(a==Risk.CONFLICT||b==Risk.CONFLICT)return Risk.CONFLICT;
        if(a==Risk.UNKNOWN||b==Risk.UNKNOWN||(a==null&&b==null))return Risk.UNKNOWN;
        return Risk.CLEAR;
    }
    private static Risk classify(Pair pair, PlanReview.Network network,Map<Pair,Risk> cache){
        return cache.computeIfAbsent(pair,p->{
            var why=PlanReview.transfer(p.a(),p.b(),BUFFER_MIN,false,network);
            return why==null?Risk.CLEAR:why.equals("跨馆路线待核实")?Risk.UNKNOWN:Risk.CONFLICT;
        });
    }
}
