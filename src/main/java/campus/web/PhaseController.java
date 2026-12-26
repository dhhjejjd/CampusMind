package campus.web;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import com.baomidou.dynamic.datasource.annotation.DS;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.util.*;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@RestController @RequestMapping("/api/v2/events/{event}")
public class PhaseController {
    public record Room(@NotBlank @Size(max=120) String venue,@Min(0) @Max(3) int floor,@Size(max=64) @NotNull String room,@Min(1) int revision){}
    @PutMapping("/room") Result<?> room(@PathVariable int event,@AuthenticationPrincipal Identity.User u,@Valid @RequestBody Room room){service.room(event,u,room);return Result.success(true);}
    public record Team(@NotBlank @Size(max=80) String name,@Min(2) @Max(6) int capacity){}
    public record Resource(@Pattern(regexp="device|duty") @NotNull String kind,@NotBlank @Size(max=120) String key){}
    public record Schedule(@Positive long starts,@Positive long ends,@NotBlank @Size(max=120) String venue,@NotNull @Size(max=48) List<@NotNull @Valid Resource> resources,@Min(1) int revision){}
    public record Poll(@NotBlank @Size(max=350) String prompt,@NotNull @Pattern(regexp="multi|rank|open") String kind,@NotNull @Size(max=12) List<@NotBlank @Size(max=100) String> choices,@Pattern(regexp="survey|live") String window){}
    public record Answer(@NotNull @Size(max=12) List<@NotBlank @Size(max=500) String> values){}
    private final PhaseService service;
    public PhaseController(PhaseService service){this.service=service;}
    @PostMapping("/teams") Result<?> team(@PathVariable int event,@AuthenticationPrincipal Identity.User u,@Valid @RequestBody Team t){return Result.success(service.team(event,u,t));}
    @PostMapping("/teams/{id}/{action:join|leave|finalize|disband}") Result<?> membership(@PathVariable int event,@PathVariable UUID id,@PathVariable String action,@AuthenticationPrincipal Identity.User u){return Result.success(service.member(event,id,u,action));}
    @PutMapping("/schedule") Result<?> schedule(@PathVariable int event,@AuthenticationPrincipal Identity.User u,@Valid @RequestBody Schedule s){service.schedule(event,u,s);return Result.success(true);}
    @PostMapping("/polls") Result<?> poll(@PathVariable int event,@AuthenticationPrincipal Identity.User u,@Valid @RequestBody Poll p){return Result.success(service.poll(event,u,p));}
    @PutMapping("/polls/{id}/answer") Result<?> answer(@PathVariable int event,@PathVariable UUID id,@AuthenticationPrincipal Identity.User u,@Valid @RequestBody Answer a){service.answer(event,u,id,a);return Result.success(true);}
    @PostMapping("/polls/{id}/{action:pin|unpin|merge|close}") Result<?> moderate(@PathVariable int event,@PathVariable UUID id,@PathVariable String action,@RequestParam(required=false) UUID target,@AuthenticationPrincipal Identity.User u){service.moderate(event,u,id,action,target);return Result.success(true);}
    @GetMapping Result<?> overview(@PathVariable int event,@AuthenticationPrincipal Identity.User u){return Result.success(service.overview(event,u));}
}
@Service @DS("primary") @Transactional
class PhaseService {
    private final JdbcTemplate db;
    PhaseService(JdbcTemplate db){this.db=db;}
    static void check(boolean ok){if(!ok)throw new ResponseStatusException(HttpStatus.CONFLICT,"状态已变化或资源冲突");}
    private Map<String,Object> event(int id){
        var events=db.queryForList("SELECT * FROM events WHERE id=? FOR UPDATE",id);
        if(events.isEmpty())throw new ResponseStatusException(HttpStatus.NOT_FOUND,"场次不存在");
        return events.get(0);
    }
    private boolean host(Identity.User u,Map<String,Object> e){
        return u.role().equals("club")&&u.effective().equals(e.get("owner")) ||
            u.role().equals("admin")&&(u.scope().isEmpty()||u.scope().equals(e.get("id").toString()));
    }
    private static final String VALID_TICKET="state IN ('booked','in')";
    private void participant(Identity.User u,Map<String,Object> e){
        Api.allow(u.role().equals("student")&&"live".equals(e.get("phase")) &&
            count("SELECT COUNT(*) FROM tickets WHERE event_id=? AND student=? AND "+VALID_TICKET,e.get("id"),u.uid())==1);
    }
    private int count(String sql,Object... args){return db.queryForObject(sql,Integer.class,args);}
    private void changed(int event,String operation){
        db.update("INSERT INTO outbox(event_id,action) VALUES(?,?)",event,operation);
    }
    public UUID team(int event,Identity.User u,PhaseController.Team t){
        var current=event(event);
        participant(u,current);
        check(Workflow.now()<Workflow.number(current,"ends"));
        UUID id=UUID.randomUUID();
        db.update("INSERT INTO project_team VALUES(?,?,?,?,?,'forming',1)",id.toString(),event,t.name(),u.uid(),t.capacity());
        db.update("INSERT INTO project_member VALUES(?,?,?)",event,u.uid(),id.toString());changed(event,"team-create");return id;
    }
    public int member(int event,UUID id,Identity.User u,String op){
        var current=event(event);
        participant(u,current);
        check(Workflow.now()<Workflow.number(current,"ends"));
        String team=id.toString();
        var list=db.queryForList("SELECT * FROM project_team WHERE id=? AND event_id=? FOR UPDATE",team,event);
        check(!list.isEmpty());var t=list.get(0);
        if(op.equals("disband")){
            Api.allow(u.uid().equals(t.get("leader")));
            db.update("INSERT INTO notices(event_id,student,body) SELECT event_id,student,'队长已解散队伍，可重新组队。' FROM project_member WHERE team=?",team);
            db.update("DELETE FROM project_team WHERE id=?",team);
            changed(event,"team-disband");
            return 0;
        }
        check("forming".equals(t.get("stage")));
        int members=count("SELECT COUNT(*) FROM project_member WHERE team=?",team);
        switch(op){
            case "join" -> {if(count("SELECT COUNT(*) FROM project_member WHERE team=? AND student=?",team,u.uid())>0)return members;
                check(members<((Number)t.get("capacity")).intValue());db.update("INSERT INTO project_member VALUES(?,?,?)",event,u.uid(),team);members++;}
            case "leave" -> {check(!u.uid().equals(t.get("leader")));members-=db.update("DELETE FROM project_member WHERE team=? AND student=?",team,u.uid());}
            case "finalize" -> {Api.allow(u.uid().equals(t.get("leader")));check(members>=2&&members<=((Number)t.get("capacity")).intValue());
                check(count("SELECT COUNT(*) FROM project_member m JOIN tickets t ON t.student=m.student AND t.event_id=m.event_id WHERE m.team=? AND t."+VALID_TICKET,team)==members);
                db.update("UPDATE project_team SET stage='ready' WHERE id=?",team);}
            default -> throw new IllegalArgumentException();
        }
        db.update("UPDATE project_team SET revision=revision+1 WHERE id=?",team);changed(event,"team-change");return members;
    }
    public void room(int id,Identity.User u,PhaseController.Room input){
        var e=event(id);
        Api.allow(host(u,e));
        check(e.get("place").equals(input.venue()) && ((Number)e.get("revision")).intValue()==input.revision());
        check(!Set.of("ended","cancelled").contains(e.get("phase")));
        check(count("SELECT COUNT(*) FROM campus_venues WHERE name=? AND name IN ('图书馆总馆','图书馆东馆','讲堂群','南教楼','文理楼','逸夫实验楼')",input.venue())==1);
        db.update("DELETE FROM event_room WHERE event_id=?",id);
        if(input.floor()>0)db.update("INSERT INTO event_room(event_id,venue,floor_no,room_name) VALUES(?,?,?,?)",id,input.venue(),input.floor(),input.room().strip());
        db.update("UPDATE events SET revision=revision+1 WHERE id=?",id);
        changed(id,"room");
    }
    public void schedule(int id,Identity.User u,PhaseController.Schedule s){
        db.queryForObject("SELECT id FROM calendar_lock WHERE id=1 FOR UPDATE",Integer.class);var e=event(id);
        Api.allow(host(u,e));check(s.starts()<s.ends() && !"ended".equals(e.get("phase")) && !"cancelled".equals(e.get("phase")));
        if("live".equals(e.get("phase"))){Api.allow(u.role().equals("admin"));check(e.get("place").equals(s.venue()));}
        check(((Number)e.get("deadline")).longValue()<=s.starts());
        check(count("SELECT COUNT(*) FROM campus_venues WHERE name=? AND availability='open' AND seats>=?",s.venue(),e.get("capacity"))==1);
        check(count("SELECT COUNT(*) FROM events WHERE id<>? AND phase='live' AND place=? AND starts<? AND ends>?",id,s.venue(),s.ends(),s.starts())==0);
        check(new HashSet<>(s.resources()).size()==s.resources().size());
        var resources=new ArrayList<>(s.resources());resources.add(new PhaseController.Resource("venue",s.venue()));
        for(var resource:resources)if(resource.kind().equals("duty"))check(count("SELECT COUNT(*) FROM event_shift WHERE event_id<>? AND student=? AND stage IN ('pending','accepted') AND starts<? AND ends>?",id,resource.key(),s.ends(),s.starts())==0);
        for(var resource:resources)check(count("SELECT COUNT(*) FROM event_resource WHERE event_id<>? AND kind=? AND resource_key=? AND starts<? AND ends>?",id,resource.kind(),resource.key(),s.ends(),s.starts())==0);
        check(db.update("UPDATE events SET revision=revision+1,starts=?,ends=?,place=? WHERE id=? AND revision=?",s.starts(),s.ends(),s.venue(),id,s.revision())==1);
        if(!e.get("place").equals(s.venue()))db.update("DELETE FROM event_room WHERE event_id=?",id);
        db.update("DELETE FROM event_resource WHERE event_id=?",id);
        for(var resource:resources)db.update("INSERT INTO event_resource VALUES(?,?,?,?,?)",id,resource.kind(),resource.key(),s.starts(),s.ends());
        changed(id,"schedule");
    }
    private String encode(Object v){try{return Api.json.writeValueAsString(v);}catch(Exception e){throw new IllegalArgumentException();}}
    private List<String> choices(Map<String,Object> p){
        try{return Api.json.readerForListOf(String.class).readValue(p.get("choices").toString());}catch(Exception e){throw new IllegalStateException(e);}
    }
    public UUID poll(int event,Identity.User u,PhaseController.Poll p){
        var ev=event(event);
        Api.allow(host(u,ev));
        check(!Set.of("ended","cancelled").contains(ev.get("phase")) && Workflow.now()<Workflow.number(ev,"ends"));
        check(p.kind().equals("open")?p.choices().isEmpty():p.choices().size()>=2);
        check(new HashSet<>(p.choices()).size()==p.choices().size());UUID id=UUID.randomUUID();
        db.update("INSERT INTO interaction VALUES(?,?,?,?,?,0,NULL)",id.toString(),event,p.prompt(),p.kind()+("survey".equals(p.window())?":pre":""),encode(p.choices()));changed(event,"poll-create");return id;
    }
    private Map<String,Object> poll(int event,UUID id){
        var list=db.queryForList("SELECT * FROM interaction WHERE event_id=? AND id=?",event,id.toString());check(!list.isEmpty());return list.get(0);
    }
    // Existing bare kinds are live questions. The suffix fits the original VARCHAR(12).
    private String window(Map<String,Object> poll){
        String kind=poll.get("kind").toString();
        return kind.endsWith(":pre")?"survey":kind.endsWith(":off")?"closed":"live";
    }
    private boolean accepting(Map<String,Object> ev,Map<String,Object> poll,boolean checkedIn){
        long now=Workflow.now(),starts=Workflow.number(ev,"starts");
        if(!"live".equals(ev.get("phase")) || now>=Workflow.number(ev,"ends"))return false;
        return switch(window(poll)){
            case "survey" -> now<starts;
            case "live" -> checkedIn && now>=starts;
            default -> false;
        };
    }
    private boolean arrived(int id,String uid){
        return count("SELECT COUNT(*) FROM tickets WHERE event_id=? AND student=? AND state='in'",id,uid)==1;
    }
    public void answer(int event,Identity.User u,UUID id,PhaseController.Answer a){
        var current=event(event);
        participant(u,current);
        check(Workflow.now()<Workflow.number(current,"ends"));
        var p=poll(event,id);check(p.get("merged_into")==null);
        if(!accepting(current,p,arrived(event,u.uid())))
            throw new ResponseStatusException(HttpStatus.CONFLICT,"答题窗口未开放、已关闭或尚未签到");
        var values=a.values();check(!values.isEmpty()&&new HashSet<>(values).size()==values.size());var options=choices(p);
        if(p.get("kind").toString().startsWith("open"))check(values.size()==1);
        else{check(options.containsAll(values));if(p.get("kind").toString().startsWith("rank"))check(options.size()==values.size());}
        db.update("DELETE FROM interaction_answer WHERE poll=? AND student=?",id.toString(),u.uid());
        db.update("INSERT INTO interaction_answer VALUES(?,?,?)",id.toString(),u.uid(),encode(values));changed(event,"poll-answer");
    }
    public void moderate(int event,Identity.User u,UUID id,String op,UUID target){
        Api.allow(host(u,event(event)));var source=poll(event,id);check(source.get("merged_into")==null);
        if(op.equals("close")){
            String kind=source.get("kind").toString().split(":")[0];
            db.update("UPDATE interaction SET kind=? WHERE id=?",kind+":off",id.toString());
        }else if(op.equals("merge")){
            check(target!=null&&!id.equals(target));var dest=poll(event,target);
            check(dest.get("merged_into")==null && source.get("kind").equals(dest.get("kind")) && choices(source).equals(choices(dest)));
            db.update("UPDATE interaction SET merged_into=?,pinned=0 WHERE id=? OR merged_into=?",target.toString(),id.toString(),id.toString());
        }else db.update("UPDATE interaction SET pinned=? WHERE id=?",op.equals("pin")?1:0,id.toString());
        changed(event,"poll-moderate");
    }
    @Transactional(readOnly=true,isolation=org.springframework.transaction.annotation.Isolation.REPEATABLE_READ)
    public Map<String,Object> overview(int event,Identity.User u){
        var events=db.queryForList("SELECT * FROM events WHERE id=?",event);
        if(events.isEmpty())throw new ResponseStatusException(HttpStatus.NOT_FOUND,"场次不存在");
        var ev=events.get(0);if(!host(u,ev))participant(u,ev);
        var polls=db.queryForList("SELECT id,prompt,kind,choices,pinned FROM interaction WHERE event_id=? AND merged_into IS NULL ORDER BY pinned DESC,id",event);
        boolean organizer=host(u,ev),checkedIn=arrived(event,u.uid());
        var groups=new HashMap<String,List<Map<String,Object>>>();
        var rows=db.queryForList("""
            SELECT COALESCE(i.merged_into,i.id) target_id,a.student,a.answer_text
            FROM interaction_answer a JOIN interaction i ON i.id=a.poll
            WHERE i.event_id=? ORDER BY CASE WHEN i.merged_into IS NULL THEN 0 ELSE 1 END,i.id
            """,event);
        for(var row:rows)groups.computeIfAbsent(row.get("target_id").toString(),key->new ArrayList<>()).add(row);
        for(var poll:polls){
            poll.put("window",window(poll));
            poll.put("accepting",accepting(ev,poll,checkedIn));
            poll.put("kind",poll.get("kind").toString().split(":")[0]);
            poll.put("choices",choices(poll));
            var id=poll.get("id");
            var answers=groups.getOrDefault(id.toString(),List.of());
            var unique=new LinkedHashMap<String,String>();
            for(var row:answers)unique.putIfAbsent(row.get("student").toString(),row.get("answer_text").toString());
            poll.put("participants",unique.size());
            poll.put("submissions",answers.size());
            if(organizer&&!"open".equals(poll.get("kind"))){
                var totals=new LinkedHashMap<String,Integer>();
                for(Object option:(List<?>)poll.get("choices"))totals.put(option.toString(),0);
                for(String text:unique.values()){
                    var values=choices(Map.of("choices",text));
                    for(int i=0;i<values.size();i++){
                        int score="rank".equals(poll.get("kind"))?values.size()-i:1;
                        totals.merge(values.get(i),score,Integer::sum);
                    }
                }
                poll.put("totals",totals);
            }
            var counts=new LinkedHashMap<String,Integer>();
            unique.forEach((student,text)->{
                if(organizer||student.equals(u.uid()))counts.merge(text,1,Integer::sum);
            });
            poll.put("responses",counts.entrySet().stream().map(r->Map.of("answer_text",r.getKey(),"n",r.getValue())).toList());
        }
        return Map.of("host",host(u,ev),"polls",polls,"teams",db.queryForList("SELECT t.id,t.name,t.capacity,t.stage,MAX(CASE WHEN t.leader=? THEN 1 ELSE 0 END) captain,MAX(CASE WHEN m.student=? THEN 1 ELSE 0 END) mine,COUNT(m.student) members FROM project_team t LEFT JOIN project_member m ON m.team=t.id WHERE t.event_id=? GROUP BY t.id,t.name,t.capacity,t.stage ORDER BY t.name,t.id",u.uid(),u.uid(),event),
            "revision",ev.get("revision"),"starts",ev.get("starts"),"ends",ev.get("ends"),"venue",ev.get("place"),"resources",organizer?db.queryForList("SELECT kind,resource_key,starts,ends FROM event_resource WHERE event_id=?",event):List.of());
    }
}