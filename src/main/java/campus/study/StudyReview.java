package campus.study;

import campus.access.Identity;
import campus.study.StudyInput.Changed;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.Connection;
import java.util.*;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static campus.infra.Values.number;
import static campus.infra.Values.require;
import static campus.study.StudyInput.fields;
import static campus.study.StudyInput.uuid;

/** Reviewers see a fresh case id and teaching material, never the author's id, attempt or choice. */
public final class StudyReview {
    private StudyReview() {}
    public static final Set<String> STAFF=Set.of("review","resolve","moderate");
    public static final Set<String> HINTS=Set.of("hints","contribute","retract");

    private static void check(boolean valid,String message){
        if(!valid)throw new Changed(message);
    }

    public static Map<String,Object> receipt(Connection c,HttpServletRequest r,String uid,String booking,
            String action,String window,boolean canHear) throws Exception {
        boolean solo=window.equals("solo");
        var data=new LinkedHashMap<String,Object>();
        data.put("present",false);data.put("canHear",canHear);data.put("heard",false);
        data.put("self","none");data.put("solved",null);
        if(solo){allow(!Set.of("receipt","checkin").contains(action));return data;}
        // The owner identity and the accepted booking have already been locked.
        if(action.equals("checkin")||action.equals("receipt")){
            boolean sign=action.equals("checkin");
            check(window.equals("open")||(!sign&&window.equals("ended")),"请核对互助时段");
            if(rows(c,"SELECT booking FROM study_receipt WHERE booking=?",booking).isEmpty())
                change(c,"INSERT INTO study_receipt(booking,student) VALUES(?,?)",booking,uid);
            long at=PeerStudy.serverTime(c);
            if(sign){
                change(c,"UPDATE study_receipt SET checked_at=? WHERE booking=? AND student=? AND checked_at IS NULL",at,booking,uid);
            }else{
                String heard=field(r,"heard",1),self=field(r,"self",8);
                require(Set.of("0","1").contains(heard)&&Set.of("clear","unsure").contains(self),"回执无效");
                check(canHear||heard.equals("0"),"本场还没有讲解提示");
                change(c,"UPDATE study_receipt SET heard=?,assessment=?,replied_at=? WHERE booking=? AND student=?",
                    Integer.parseInt(heard),self,at,booking,uid);
            }
        }
        var found=rows(c,"SELECT checked_at,heard,assessment FROM study_receipt WHERE booking=? AND student=?",booking,uid);
        if(!found.isEmpty()){
            var row=found.get(0);
            data.put("present",row.get("checked_at")!=null);
            data.put("heard",row.get("heard")!=null&&number(row,"heard")==1);
            if(row.get("assessment")!=null)data.put("self",row.get("assessment"));
        }
        return data;
    }

    public static void appeal(Connection c,HttpServletRequest r,Map<String,Object> probe,long at)throws Exception{
        allow(probe.get("id").equals(uuid(r,"id")));
        String round=field(r,"round",1),index=field(r,"index",1),reason=field(r,"reason",12);
        require(Set.of("1","2").contains(round)&&Set.of("0","1").contains(index)
            &&Set.of("wrong","ambiguous","unclear").contains(reason),"复核选项无效");
        check(probe.get(round.equals("1")?"first_at":"next_at")!=null,"提交该轮答案后才能申请复核");
        int n=Integer.parseInt(round),i=Integer.parseInt(index);
        var old=rows(c,"SELECT reason FROM study_appeal WHERE probe_id=? AND round_no=? AND item_no=?",probe.get("id"),n,i);
        if(!old.isEmpty()){
            check(old.get(0).get("reason").equals(reason),"本题已经申请复核");return;
        }
        change(c,"INSERT INTO study_appeal(id,probe_id,round_no,item_no,reason,state,created) VALUES(?,?,?,?,?,'pending',?)",
            UUID.randomUUID().toString(),probe.get("id"),n,i,reason,at);
    }

    public static List<Map<String,Object>> appeals(Connection c,Object id)throws Exception{
        var result=new ArrayList<Map<String,Object>>();
        for(var row:rows(c,"SELECT round_no,item_no,reason,state FROM study_appeal WHERE probe_id=? ORDER BY round_no,item_no",id))
            result.add(Map.of("round",row.get("round_no"),"index",row.get("item_no"),"reason",row.get("reason"),"state",row.get("state")));
        return result;
    }

    // Versioned phrase choices only. Free text, question fragments and contact details are not accepted.
    public static List<String> choices(String topic){
        return switch(topic){
            case "boundary" -> List.of("把交接那一刻单独圈出来。","给每段时间的起点和终点画不同的记号。","试着找一整分钟，让两件事同时发生。");
            case "containment" -> List.of("先画长的时段，再在同一条线上标短的时段。","用两种颜色标出各自占用的时间。","试试把较短的那段平移到另一侧。");
            case "travel" -> List.of("把路程当作第三件需要安排的事。","先列出最早能出发的时刻。","分别算出可用时间和赶路所需时间。");
            case "literature" -> List.of("先用只含一个词的例子检验条件。","把括号里的部分暂时当作一个整体。","逐条对照标签，再合并结果。");
            case "other" -> List.of("先把不确定的那一步单独写出来。","换一个简单的例子再试。","想想怎样独立检查你的结论。");
            default -> throw new IllegalArgumentException();
        };
    }

    public static Object hints(Connection c,HttpServletRequest r,String uid,String action)throws Exception{
        switch(action){
            case "hints" -> fields(r,"action","topic");
            case "contribute" -> fields(r,"action","topic","id","choice","consent");
            case "retract" -> fields(r,"action","topic","id");
            default -> throw new IllegalArgumentException();
        }
        String topic=field(r,"topic",32);
        var options=choices(topic);
        if(!action.equals("hints")){
            String id=uuid(r,"id");
            var existing=rows(c,"SELECT student,topic,choice_no,state FROM study_hint WHERE id=? FOR UPDATE",id);
            long at=PeerStudy.serverTime(c);
            if(action.equals("contribute")){
                String value=field(r,"choice",1);
                require("1".equals(r.getParameter("consent"))&&value.matches("[0-2]"),"请确认授权");
                int choice=Integer.parseInt(value);
                if(existing.isEmpty()){
                    String active=Identity.sha(uid+":"+topic);
                    check(rows(c,"SELECT id FROM study_hint WHERE active_key=?",active).isEmpty(),"请先撤回已有投稿");
                    change(c,"INSERT INTO study_hint(id,review_id,student,topic,choice_no,state,authorized,active_key) VALUES(?,?,?,?,?,'pending',?,?)",
                        id,UUID.randomUUID().toString(),uid,topic,choice,at,active);
                }else{
                    var prior=existing.get(0);
                    allow(uid.equals(prior.get("student")));
                    check(topic.equals(prior.get("topic"))&&choice==number(prior,"choice_no")
                        &&!"withdrawn".equals(prior.get("state")),"投稿已变更，不能重复提交");
                }
            }else{
                allow(!existing.isEmpty()&&uid.equals(existing.get(0).get("student"))&&topic.equals(existing.get(0).get("topic")));
                change(c,"UPDATE study_hint SET state='withdrawn',active_key=NULL,withdrawn=? WHERE id=? AND withdrawn IS NULL",at,id);
            }
        }
        var mine=new ArrayList<Map<String,Object>>();
        for(var row:rows(c,"SELECT id,choice_no,state FROM study_hint WHERE student=? AND topic=? "
                +"ORDER BY CASE WHEN withdrawn IS NULL THEN 0 ELSE 1 END,authorized DESC,id LIMIT 20",uid,topic))
            mine.add(Map.of("id",row.get("id"),"state",row.get("state"),"text",options.get((int)number(row,"choice_no"))));
        var library=new ArrayList<String>();
        for(var row:rows(c,"SELECT DISTINCT choice_no FROM study_hint WHERE topic=? AND state='approved' AND withdrawn IS NULL AND reviewed IS NOT NULL ORDER BY choice_no",topic))
            library.add(options.get((int)number(row,"choice_no")));
        return Map.of("choices",options,"mine",mine,"library",library);
    }

    public static Object review(Connection c,HttpServletRequest r,Identity.User user,String action)throws Exception{
        if(action.equals("review"))fields(r,"action");
        else{
            boolean hint=action.equals("moderate");
            if(hint)fields(r,"action","id","decision","checked");
            else fields(r,"action","id","decision");
            String id=uuid(r,"id"),decision=field(r,"decision",12);
            long at=PeerStudy.serverTime(c);
            if(hint){
                require(Set.of("approved","rejected").contains(decision)&&"1".equals(r.getParameter("checked")),"请人工复核");
                var found=rows(c,"SELECT state FROM study_hint WHERE review_id=? AND student<>? AND withdrawn IS NULL FOR UPDATE",id,user.uid());
                check(!found.isEmpty()&&"pending".equals(found.get(0).get("state")),"提示状态已变更");
                change(c,"UPDATE study_hint SET state=?,reviewed=? WHERE review_id=?",decision,at,id);
            }else{
                require(Set.of("confirmed","dismissed").contains(decision),"结果无效");
                var found=rows(c,"SELECT a.state FROM study_appeal a JOIN study_probe p ON p.id=a.probe_id WHERE a.id=? AND p.student<>? FOR UPDATE",id,user.uid());
                check(!found.isEmpty()&&"pending".equals(found.get(0).get("state")),"申诉状态已变更");
                change(c,"UPDATE study_appeal SET state=?,resolved=? WHERE id=?",decision,at,id);
            }
            Identity.audit(c,r,user,"study."+action,id,"ok",decision);
        }
        var cases=new ArrayList<Map<String,Object>>();
        for(var row:rows(c,"SELECT a.id,a.round_no,a.item_no,a.reason,p.topic,p.edition,p.initial_seed,p.follow_seed "
                +"FROM study_appeal a JOIN study_probe p ON p.id=a.probe_id WHERE a.state='pending' AND p.student<>? ORDER BY a.created,a.id LIMIT 50",user.uid())){
            var item=StudyPair.bank(row,(int)number(row,"round_no")).get((int)number(row,"item_no"));
            cases.add(Map.of("id",row.get("id"),"topic",row.get("topic"),"reason",row.get("reason"),"prompt",item.prompt(),
                "options",item.options(),"answer",item.answer(),"why",item.why()));
        }
        var hints=new ArrayList<Map<String,Object>>();
        for(var row:rows(c,"SELECT review_id,topic,choice_no FROM study_hint WHERE state='pending' AND withdrawn IS NULL AND student<>? ORDER BY authorized,review_id LIMIT 50",user.uid())){
            String topic=row.get("topic").toString();
            hints.add(Map.of("id",row.get("review_id"),"topic",topic,"text",choices(topic).get((int)number(row,"choice_no"))));
        }
        return Map.of("cases",cases,"hints",hints);
    }
}
