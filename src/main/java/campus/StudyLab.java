package campus;

import campus.access.Identity;
import campus.study.PeerStudy;
import campus.study.StudyBank;
import campus.study.StudyInput.Changed;
import campus.study.StudyPair;
import campus.study.StudyReview;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.sql.Connection;
import java.util.*;
import org.springframework.web.bind.annotation.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.log;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;
import static campus.study.StudyInput.TOPICS;
import static campus.study.StudyInput.fields;
import static campus.study.StudyInput.schema;
import static campus.study.StudyInput.student;
import static campus.study.StudyInput.uuid;

/** Two independent first attempts, separated by a fixed delay. Guided prompts contain no test items. */
@RestController
public final class StudyLab {
    public static final int OPEN=20*3600, CLOSE=28*3600, EDITION=2;
    public static String stage(Long first, Long next, long at){
        if(first==null)return "ready";
        if(next!=null)return "complete";
        if(at<first+OPEN)return "waiting";
        return at<first+CLOSE?"ready":"missed";
    }
    private static final List<String> REPLIES=List.of("我想先自己试一下","可以再举个例子吗？","这一步我明白了","我还不能确定，换个角度讲吧");
    private static void check(boolean ok,String text){if(!ok)throw new Changed(text);}
    public static void erase(Connection c,String uid)throws Exception {
        try(var tables=c.getMetaData().getTables(c.getCatalog(),null,"study_probe",null)){
            if(!tables.next())return;
        }
        for(String table:List.of("study_receipt","study_hint")){
            try(var tables=c.getMetaData().getTables(c.getCatalog(),null,table,null)){
                if(tables.next())change(c,"DELETE FROM "+table+" WHERE student=?",uid);
            }
        }
        change(c,"DELETE FROM study_probe WHERE student=?",uid);
        change(c,"DELETE FROM peer_line WHERE booking IN (SELECT b.id FROM peer_booking b JOIN peer_slot s ON b.slot=s.id JOIN peer_skill k ON s.skill=k.id WHERE k.mentor=? OR b.learner=?)",uid,uid);
    }

    private static Identity.User actor(Connection c,HttpServletRequest r,String action)throws Exception{
        if(!StudyReview.STAFF.contains(action))return student(c,r);
        var u=Identity.identify(c,r);
        allow(u.role().equals("admin")&&u.uid().equals(u.effective())&&u.scope().isEmpty()&&r.getHeader("X-Campus-Grant")==null);
        return u;
    }

    @PostMapping({"/compat/study-lab", "/api/study-lab"})
    public void handle(HttpServletRequest r,HttpServletResponse out)throws IOException {
        r.setCharacterEncoding("UTF-8");
        r.setAttribute("trace",UUID.randomUUID().toString());
        out.setHeader("Cache-Control","private, no-store");
        try(var c=db(r,"primary")){
            require(r.getQueryString()==null,"不支持链接提交");
            c.setTransactionIsolation(Connection.TRANSACTION_READ_COMMITTED);
            String action=field(r,"action",12);
            var user=actor(c,r,action);
            schema(c,r);
            c.setAutoCommit(false);
            Object result;
            try{
                String uid=user.uid();
                rows(c,"SELECT uid FROM identities WHERE uid=? FOR UPDATE",uid);
                allow(user.equals(actor(c,r,action)));
                if(StudyReview.STAFF.contains(action))result=StudyReview.review(c,r,user,action);
                else if(StudyReview.HINTS.contains(action))result=StudyReview.hints(c,r,uid,action);
                else result=snapshot(c,r,user);
                c.commit();
            }catch(Exception e){c.rollback();throw e;}
            output(out,result);
        }catch(Changed ex){error(out,409,ex.getMessage());}
        catch(java.sql.SQLIntegrityConstraintViolationException ex){error(out,409,"状态已变化，请刷新");}
        catch(SecurityException ex){error(out,403,"当前没有查看权限");}
        catch(IllegalArgumentException ex){error(out,400,"请核对练习和选项");}
        catch(Exception ex){log.error("study lab {} {}",r.getAttribute("trace"),ex.getClass().getSimpleName());error(out,500,"暂时无法核对结果，请刷新");}
    }
    private static void error(HttpServletResponse out,int status,String message)throws IOException{
        out.setStatus(status);output(out,Map.of("error",message));
    }

    private static Object snapshot(Connection c,HttpServletRequest r,Identity.User user)throws Exception {
        String uid=user.uid(),action=field(r,"action",12);
        boolean solo=r.getParameter("booking")==null;
        String scope=solo?"topic":"booking";
        boolean details=Set.of("receipt","checkin","appeal").contains(action);
        var names=new ArrayList<>(List.of("action",scope));
        if(!details&&"1".equals(r.getParameter("details"))){names.add("details");details=true;}
        switch(action){
            case "say" -> names.addAll(List.of("id","choice"));
            case "answer" -> names.addAll(List.of("id","round","a","b"));
            case "receipt" -> names.addAll(List.of("heard","self"));
            case "appeal" -> names.addAll(List.of("id","round","index","reason"));
            case "checkin","read","finish" -> {}
            default -> throw new IllegalArgumentException();
        }
        fields(r,names.toArray(String[]::new));
        String topic,context;
        boolean mentor=false;
        long starts=0;
        if(solo){
            topic=field(r,"topic",32);
            require(TOPICS.contains(topic)&&!"other".equals(topic),"暂无试题");
            context="solo:"+topic;
        }else{
            context=uuid(r,"booking");
            var valid=rows(c,"SELECT s.starts,k.mentor,k.topic,b.learner FROM peer_booking b JOIN peer_slot s ON s.id=b.slot JOIN peer_skill k ON k.id=s.skill WHERE b.id=? AND b.state='accepted' AND s.closed=0 AND k.state='approved' AND (b.learner=? OR k.mentor=?) FOR UPDATE",context,uid,uid);
            allow(!valid.isEmpty());
            var row=valid.get(0);
            topic=row.get("topic").toString();
            mentor=uid.equals(row.get("mentor"));
            starts=number(row,"starts");
        }
        long at=PeerStudy.serverTime(c);
        String window=solo?"solo":at<starts?"before":at<starts+900?"open":"ended";
        String side=mentor?"mentor":"student";
        var prompts=StudyBank.prompts(topic);
        var options=mentor?prompts:REPLIES;
        var result=new LinkedHashMap<String,Object>();
        result.put("now",at);result.put("topic",topic);result.put("window",window);
        result.put("starts",starts);result.put("mentor",mentor);
        result.put("prompts",mentor?prompts:List.of());
        result.put("options","open".equals(window)?options:List.of());
        var messages=new ArrayList<Map<String,Object>>();
        if(action.equals("say")){
            allow(!solo);
            check(window.equals("open"),"不在互助时间内");
            if(!mentor)check(rows(c,"SELECT id FROM study_probe WHERE student=? AND context_id=?",uid,context).isEmpty(),"已进入独立检测");
            String id=uuid(r,"id");
            long choice=param(r,"choice",-1);
            require(choice>=0&&choice<options.size(),"选项无效");
            var existing=rows(c,"SELECT booking,speaker,choice_no FROM peer_line WHERE id=?",id);
            if(existing.isEmpty()){
                long count=number(rows(c,"SELECT COUNT(*) AS total FROM peer_line WHERE booking=?",context).get(0),"total");
                check(count<60,"本场已达到白板上限");
                change(c,"INSERT INTO peer_line VALUES(?,?,?,?,?,?)",id,context,side,choice,at,count+1);
            }else{
                var old=existing.get(0);
                check(context.equals(old.get("booking"))&&side.equals(old.get("speaker"))&&choice==number(old,"choice_no"),"信息已变化");
            }
        }
        if(!solo)for(var m:rows(c,"SELECT speaker,choice_no,at_time FROM peer_line WHERE booking=? ORDER BY ordinal_no",context)){
            String who=m.get("speaker").toString();
            messages.add(Map.of("side",who,"text",(who.equals("mentor")?prompts:REPLIES).get((int)number(m,"choice_no")),"at",number(m,"at_time")));
        }
        result.put("lines",messages);
        if(mentor)allow(!Set.of("checkin","receipt","appeal").contains(action));
        Map<String,Object> receipt=null;
        if(details&&!mentor){
            receipt=StudyReview.receipt(c,r,uid,context,action,window,
                messages.stream().anyMatch(line->"mentor".equals(line.get("side"))));
            result.put("receipt",receipt);
        }
        if(mentor||topic.equals("other")){
            allow(!Set.of("finish","answer","appeal").contains(action));return result;
        }
        if(action.equals("finish"))check(!solo&&window.equals("open"),"请在互助时段内确认");
        boolean create=solo||window.equals("ended")||action.equals("finish");
        var found=rows(c,"SELECT * FROM study_probe WHERE student=? AND context_id=? FOR UPDATE",uid,context);
        if(found.isEmpty()){
            check(!Set.of("answer","appeal").contains(action),"请先读取本人的练习");
            if(!create)return result;
            String id=UUID.randomUUID().toString();
            change(c,"INSERT INTO study_probe(id,student,context_id,topic,edition,created,initial_seed,follow_seed) VALUES(?,?,?,?,?,?,?,?)",id,uid,context,topic,EDITION,at,UUID.randomUUID().toString(),UUID.randomUUID().toString());
            found=rows(c,"SELECT * FROM study_probe WHERE id=?",id);
        }
        var probe=found.get(0);
        check(number(probe,"edition")==EDITION||number(probe,"edition")==1,"本次题版已停用");
        if(action.equals("appeal"))StudyReview.appeal(c,r,probe,at);
        if(action.equals("answer")){
            allow(probe.get("id").equals(uuid(r,"id")));
            long round=param(r,"round",-1),a=param(r,"a",-1),b=param(r,"b",-1);
            require(round==1||round==2,"轮次无效");
            var bank=bank(probe,(int)round);
            require(a>=0&&a<bank.get(0).options().size()&&b>=0&&b<bank.get(1).options().size(),"选项无效");
            String prefix=round==1?"first":"next";
            if(probe.get(prefix+"_at")!=null){
                check(a==number(probe,prefix+"_a")&&b==number(probe,prefix+"_b"),"已经锁定首答，请刷新核对");
            }else{
                Long first=time(probe,"first_at");
                check(round==1||first!=null&&stage(first,null,at).equals("ready"),"复测尚未开放或已结束");
                change(c,"UPDATE study_probe SET "+prefix+"_at=?,"+prefix+"_a=?,"+prefix+"_b=? WHERE id=? AND "+prefix+"_at IS NULL",at,a,b,probe.get("id"));
                Identity.audit(c,r,user,"study.answer",probe.get("id").toString(),"ok","已提交首答");
                probe=rows(c,"SELECT * FROM study_probe WHERE id=?",probe.get("id")).get(0);
            }
        }
        var test=view(probe,at);
        if(details){
            receipt.put("solved",test.get("firstScore"));
            test.put("appeals",StudyReview.appeals(c,probe.get("id")));
            test.put("changes","complete".equals(test.get("stage"))?StudyPair.changes(probe):List.of());
        }
        result.put("options",List.of());
        if("ready".equals(test.get("stage")))result.put("lines",List.of());
        result.put("test",test);
        return result;
    }
    public static List<StudyBank.Item> bank(Map<String,Object> row,int round){
        return StudyPair.bank(row,round);
    }
    private static Long time(Map<String,Object> row,String key){return row.get(key)==null?null:number(row,key);}
    private static Map<String,Object> score(Map<String,Object> row,List<StudyBank.Item> items,String phase){
        int a=(int)number(row,phase+"_a"),b=(int)number(row,phase+"_b");
        var correct=items.stream().map(StudyBank.Item::answer).toList();
        return Map.of("answers",List.of(a,b),"correct",correct,"why",items.stream().map(StudyBank.Item::why).toList(),
                "score",(a==correct.get(0)?1:0)+(b==correct.get(1)?1:0));
    }
    public static Map<String,Object> view(Map<String,Object> row,long at){
        Long first=time(row,"first_at"),next=time(row,"next_at");
        String state=stage(first,next,at);
        String id=row.get("id").toString(),topic=row.get("topic").toString();
        int round=first==null||state.equals("waiting")?1:2;
        var test=new LinkedHashMap<String,Object>();
        test.put("id",id);test.put("stage",state);test.put("round",round);
        test.put("opens",first==null?0:first+OPEN);test.put("closes",first==null?0:first+CLOSE);
        if(first!=null)test.put("firstScore",score(row,bank(row,1),"first").get("score"));
        if(state.equals("missed")){test.put("questions",List.of());return test;}
        var items=bank(row,round);
        test.put("questions",items.stream().map(q->Map.of("prompt",q.prompt(),"options",q.options())).toList());
        if(state.equals("complete")||state.equals("waiting"))test.put("result",score(row,items,round==1?"first":"next"));
        return test;
    }
}
