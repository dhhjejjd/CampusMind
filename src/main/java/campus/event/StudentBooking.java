package campus.event;

import campus.access.Identity;
import campus.booking.Attendance;
import campus.booking.Workflow;
import campus.catalog.PublicCatalog;
import campus.infra.EnrollmentCheck;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.Connection;
import java.util.*;
import java.util.regex.*;
import static campus.booking.Workflow.event;
import static campus.booking.Workflow.expire;
import static campus.booking.Workflow.occupied;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.rows;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.require;

public final class StudentBooking {
    private static final Pattern JOIN=Pattern.compile("^(?:(?:请|麻烦)?(?:帮我|替我|给我|我要|我想|请)?)报名(?:参加)?\\s*(?:第([一二两三四五六1-6])(?:场|个|项)?|[#＃]([1-9][0-9]{0,8})|这场|这一场|刚才那场)?(?:[，, ]*(?:只要正式席位|不要候补|不候补))?[。！! ]*$");
    public static boolean requested(String q){return JOIN.matcher(q).matches();}
    public record Preview(int event,long revision,long until,List<Map<String,Object>> facts,String message){}
    private static Preview unavailable(String message){return new Preview(0,0,0,List.of(),message);}
    private static boolean overlaps(Connection c,String uid,Map<String,Object> e)throws Exception{
        return !rows(c,"SELECT t.id FROM tickets t JOIN events other ON other.id=t.event_id WHERE t.student=? AND other.id<>? AND other.phase='live' AND (t.state IN ('booked','in') OR (t.state='offered' AND t.expires>?)) AND other.starts<? AND other.ends>? LIMIT 1",uid,e.get("id"),now(),e.get("ends"),e.get("starts")).isEmpty();
    }
    public static Preview preview(Connection c,String uid,String q,List<Map<String,Object>> history)throws Exception{
        var m=JOIN.matcher(q);if(!m.matches())throw new IllegalArgumentException("报名表达不明确");
        int id;
        if(m.group(2)!=null)id=Integer.parseInt(m.group(2));
        else {
            if(history.isEmpty())return unavailable("先查找活动，再选择具体场次预览报名。");
            var last=(JsonNode)history.get(history.size()-1).get("facts");
            int pos=m.group(1)!=null?StudentRecommendations.ordinal(m.group(1)):last.size()==1?1:0;
            if(pos<1||pos>last.size())return unavailable("请指定上轮列表中的一场，例如“帮我报名第二场”。");
            id=last.get(pos-1).path("id").asInt();
        }
        var found=rows(c,"SELECT e.id,e.title,e.place,e.starts,e.ends,e.deadline,e.capacity,e.revision FROM events e WHERE e.id=? AND "+PublicCatalog.PUBLISHED,id);
        if(found.isEmpty())return unavailable("该场次当前不可报名。");
        var e=found.get(0);long current=now(),deadline=number(e,"deadline");
        if(current<Attendance.rule(c,e).register()||current>=deadline)return unavailable("当前不在该场次的报名时间内。");
        if(!rows(c,"SELECT id FROM tickets WHERE event_id=? AND student=?",id,uid).isEmpty())return unavailable("你已有该场次的报名记录，请在我的行程查看。");
        if(overlaps(c,uid,e))return unavailable("这场活动与已有行程重叠，请先核对我的行程。");
        if(occupied(c,id)>=number(e,"capacity"))return unavailable("正式席位已满，本次未报名。");
        var fact=Map.<String,Object>of("id",id,"title",e.get("title"),"place",e.get("place"),"starts",StudentRecommendations.stamp(number(e,"starts")),"ends",StudentRecommendations.stamp(number(e,"ends")));
        return new Preview(id,number(e,"revision"),Math.min(deadline,current+120),List.of(fact),"请核对场次。点击确认后才办理正式席位，名额用完时不加入候补。");
    }
    public static Map<String,Object> view(int id,long expires,String status,long ticket){
        if(status.equals("pending")&&now()>=expires)status="expired";
        return Map.of("event",id,"expires",expires,"status",status,"ticket",ticket);
    }
    public static Map<String,Object> set(Connection c,String thread,int seq,Map<String,Object> row,String status,long ticket)throws Exception{
        change(c,"UPDATE student_chat_booking SET status=?,ticket_ref=? WHERE thread_id=? AND seq=?",status,ticket,thread,seq);
        return view((int)number(row,"event_id"),number(row,"expires"),status,ticket);
    }
    public static Map<String,Object> confirm(Connection c,HttpServletRequest r,Identity.User u,int id,boolean dismiss)throws Exception{
        allow(u.role().equals("student"));String thread=UUID.fromString(field(r,"thread",36)).toString();int seq=Integer.parseInt(field(r,"seq",12));
        var records=rows(c,"SELECT * FROM student_chat_booking WHERE thread_id=? AND seq=? AND owner_uid=? AND event_id=? FOR UPDATE",thread,seq,u.uid(),id);
        allow(!records.isEmpty());var b=records.get(0);
        var state=view(id,number(b,"expires"),b.get("status").toString(),number(b,"ticket_ref"));
        if(!"pending".equals(state.get("status")))return state;
        if(dismiss)return set(c,thread,seq,b,"dismissed",0);
        rows(c,"SELECT uid FROM identities WHERE uid=? FOR UPDATE",u.uid());
        var e=event(c,id);
        if(now()>=number(b,"expires"))return set(c,thread,seq,b,"expired",0);
        if(number(e,"revision")!=number(b,"event_revision")||!"live".equals(e.get("phase"))||now()>=number(e,"deadline")||now()<Attendance.rule(c,e).register())return set(c,thread,seq,b,"changed",0);
        if(!rows(c,"SELECT id FROM tickets WHERE event_id=? AND student=?",id,u.uid()).isEmpty())return set(c,thread,seq,b,"already",0);
        if(overlaps(c,u.uid(),e))return set(c,thread,seq,b,"conflict",0);
        EnrollmentCheck.requireEligible(u.uid());
        expire(c,e);
        if(occupied(c,id)>=number(e,"capacity"))return set(c,thread,seq,b,"full",0);
        if(now()>=number(b,"expires"))return set(c,thread,seq,b,"expired",0);
        r.setAttribute("studentChatFormalSeat",true);
        Workflow.apply(c,r,"/join",u.uid(),id);
        var ticket=rows(c,"SELECT id,state FROM tickets WHERE event_id=? AND student=?",id,u.uid()).get(0);
        require("booked".equals(ticket.get("state")),"正式席位状态未确认");
        change(c,"INSERT INTO audit_log(event_id,actor,action,at_time) VALUES(?,?,?,?)",id,u.uid(),"/join",now());
        Identity.audit(c,r,u,"/join",String.valueOf(id),"ok","校园助手：本人确认正式席位");
        change(c,"INSERT INTO outbox(event_id,action) VALUES(?,'/join')",id);
        r.setAttribute("chatBookingCreated",true);
        return set(c,thread,seq,b,"booked",number(ticket,"id"));
    }
}
