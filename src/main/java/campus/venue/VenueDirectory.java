package campus.venue;

import campus.access.Accounts;
import campus.community.MoveAnswer;
import campus.schedule.VenueCapacity;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.*;
import java.util.*;
import static campus.booking.Workflow.conflict;
import static campus.booking.Workflow.event;
import static campus.booking.Workflow.occupied;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.query;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;

public final class VenueDirectory {
    public static final Set<String> RETIRED = VenueCapacity.RETIRED;
    public static String text(HttpServletRequest req,String key){
        String value=Objects.toString(req.getParameter(key),"").strip();
        require(value.length()<=250,"字段过长");return value;
    }
    public static Set<String> tags(String input){
        var parts=new TreeSet<String>();
        for(String s:input.split("[,，、]"))if(!s.isBlank())parts.add(s.strip().toLowerCase(Locale.ROOT));
        return parts;
    }
    public static Object save(Connection c,HttpServletRequest req,String who)throws SQLException{
        allow(Accounts.role(who).equals("admin"));scheduleLock(c);
        String id=text(req,"venue"),name=field(req,"name",120),status=field(req,"availability",16);
        require(!RETIRED.contains(name),"该场馆名称已停用");
        require(Set.of("open","maintenance").contains(status),"场馆状态无效");
        long seats=param(req,"seats",0);require(seats>0 && seats<=100000,"请填写有效核定容量");
        var equipment=String.join(",",tags(text(req,"equipment")));var directions=text(req,"directions");
        if(id.isEmpty()){
            require(rows(c,"SELECT id FROM campus_venues WHERE name=?",name).isEmpty(),"场馆名称已存在");
            id=UUID.randomUUID().toString();
            change(c,"INSERT INTO campus_venues VALUES(?,?,?,?,?,?,1)",id,name,seats,equipment,status,directions);
        }else{
            try(var p=query(c,"UPDATE campus_venues SET seats=?,equipment=?,availability=?,directions=?,version=version+1 WHERE id=? AND name=? AND version=?",seats,equipment,status,directions,id,name,param(req,"version",0))){
                require(p.executeUpdate()==1,"场馆版本已变化或名称不匹配，请重新载入");
            }
        }
        return Map.of("id",id);
    }
    // EventQueries holds a repeatable-read, read-only transaction. MySQL rejects
    // FOR UPDATE there. Only the two view paths use this snapshot.
    private static Map<String,Object> snapshot(Connection c,int id)throws SQLException{
        var events=rows(c,"SELECT * FROM events WHERE id=?",id);
        require(!events.isEmpty(),"场次不存在");
        return events.get(0);
    }
    private static Map<String,Object> authorized(Map<String,Object> e,String who){
        allow(who.equals(e.get("owner"))||Accounts.role(who).equals("admin"));
        require("live".equals(e.get("phase")) && number(e,"ends")>now(),"仅支持已发布且未结束的活动");return e;
    }
    public static List<String> reasons(Connection c,Map<String,Object> e,Map<String,Object> v,String needs)throws SQLException{
        var result=new ArrayList<String>();
        if(e.get("place").equals(v.get("name")))result.add("当前场馆");
        if(!"open".equals(v.get("availability")))result.add("场馆维护中");
        if(number(v,"seats")<number(e,"capacity"))result.add("核定容量低于活动开放容量");
        var missing=tags(needs);missing.removeAll(tags(v.get("equipment").toString()));
        if(!missing.isEmpty())result.add("设备或无障碍资料待核实："+String.join("、",missing));
        try{conflict(c,(int)number(e,"id"),v.get("name").toString(),number(e,"starts"),number(e,"ends"));}catch(IllegalArgumentException ex){result.add(ex.getMessage());}
        return result;
    }
    public static void validateCapacity(Connection c,String place,long capacity)throws SQLException{
        VenueCapacity.validateCapacity(c,place,capacity);
    }
    public static Object compare(Connection c,HttpServletRequest req,int id,String who)throws SQLException{
        var e=authorized(snapshot(c,id),who);var list=rows(c,"SELECT * FROM campus_venues ORDER BY name");
        for(var v:list)v.put("reasons",reasons(c,e,v,text(req,"needs")));return list;
    }
    public static long affected(Connection c,int id)throws SQLException{
        return number(rows(c,"SELECT COUNT(*) n FROM tickets WHERE event_id=?",id).get(0),"n");
    }
    public static Map<String,Object> venue(Connection c,String id)throws SQLException{
        var list=rows(c,"SELECT * FROM campus_venues WHERE id=?",id);require(!list.isEmpty(),"场馆不存在");return list.get(0);
    }
    public static Object preview(Connection c,HttpServletRequest req,int id,String who)throws SQLException{
        scheduleLock(c);var e=authorized(event(c,id),who);allow(who.equals(e.get("owner")));
        var v=venue(c,field(req,"venue",36));
        // A legacy preview has neither version. Never accept a partial simulation snapshot.
        if(req.getParameter("revision")!=null || req.getParameter("venueVersion")!=null){
            if(number(e,"revision")!=param(req,"revision",-1) || number(v,"version")!=param(req,"venueVersion",-1))
                throw new VenueImpact.Changed();
        }
        return preview(c,id,who,e,v,text(req,"needs"));
    }
    public static Map<String,Object> preview(Connection c,int id,String who,Map<String,Object> e,Map<String,Object> v,String needs)throws SQLException{
        var reasons=reasons(c,e,v,needs);
        require(reasons.isEmpty(),String.join("；",reasons));
        long held=occupied(c,id),affected=affected(c,id),expires=now()+300;String token=UUID.randomUUID().toString();
        change(c,"DELETE FROM move_previews WHERE batch IS NULL AND expires<?",now());
        change(c,"INSERT INTO move_previews(id,event_id,actor,event_version,venue_id,venue_version,needs,affected,held,expires) VALUES(?,?,?,?,?,?,?,?,?,?)",token,id,who,e.get("revision"),v.get("id"),v.get("version"),needs,affected,held,expires);
        return Map.of("preview",token,"place",v.get("name"),"affected",affected,"held",held,"expires",expires);
    }
    public static void check(Connection c,Map<String,Object> e,Map<String,Object> p)throws SQLException{
        var v=venue(c,p.get("venue_id").toString());var reasons=reasons(c,e,v,p.get("needs").toString());
        require(reasons.isEmpty(),String.join("；",reasons));
        require(number(p,"event_version")==number(e,"revision") && number(p,"venue_version")==number(v,"version"),"场馆或活动资料已变化，请重新预览");
        int id=(int)number(e,"id");require(affected(c,id)==number(p,"affected") && occupied(c,id)==number(p,"held"),"受影响人数已变化，请重新预览");
    }
    public static void submit(Connection c,HttpServletRequest req,String who,int id)throws SQLException{
        scheduleLock(c);var e=authorized(event(c,id),who);allow(who.equals(e.get("owner")));
        submit(c,who,id,e,field(req,"preview",36));
    }
    public static void submit(Connection c,String who,int id,Map<String,Object> e,String preview)throws SQLException{
        var list=rows(c,"SELECT * FROM move_previews WHERE id=? AND actor=? AND event_id=? FOR UPDATE",preview,who,id);
        require(!list.isEmpty(),"预览不存在");var p=list.get(0);if(p.get("batch")!=null)return;
        require(number(p,"expires")>=now(),"预览已过期");check(c,e,p);
        String name=venue(c,p.get("venue_id").toString()).get("name").toString();
        var existing=rows(c,"SELECT id FROM venue_changes WHERE event_id=? AND revision=? AND new_place=?",id,e.get("revision"),name);
        String batch;
        if(existing.isEmpty()){
            batch=UUID.randomUUID().toString();change(c,"INSERT INTO venue_changes VALUES(?,?,?,?,?,?,?,?)",batch,id,e.get("revision"),e.get("place"),name,"pending",who,now());
        }else{batch=existing.get(0).get("id").toString();change(c,"DELETE FROM move_previews WHERE batch=?",batch);}
        change(c,"UPDATE move_previews SET batch=? WHERE id=?",batch,p.get("id"));
    }
    public static Object roster(Connection c,int id,String batch,String who)throws SQLException{
        var e=snapshot(c,id);allow(who.equals(e.get("owner"))||Accounts.role(who).equals("admin"));
        return MoveAnswer.roster(c,id,batch);
    }
}
