package campus.booking;

import campus.access.Identity;
import jakarta.servlet.http.*;
import java.sql.*;
import java.util.*;
import static campus.booking.Workflow.event;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.field;
import static campus.infra.HttpSupport.output;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.db;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.param;
import static campus.infra.Values.require;

public final class Attendance {
    public record Rule(String mode,String entrance,long register,long show,long start,long stop,long revision){}
    // Environment namespaces also protect deployments that accidentally share a database.
    public static String digest(String code)throws Exception{
        return Identity.sha(System.getenv().getOrDefault("CAMPUS_ATTENDANCE_ENV",LOCAL?"portable":"distributed")+"|"+code);
    }
    public static boolean within(long t,long begin,long end){return t>=begin&&t<end;}
    public static long nextRotation(long t,long stop){return Math.min(stop,(t/30+1)*30);}
    public static Rule rule(Connection c, Map<String,Object> e)throws SQLException{
        var result=rows(c,"SELECT * FROM attendance_rule WHERE event_id=?",e.get("id"));
        long start=number(e,"starts"),end=number(e,"ends");
        if(result.isEmpty())return new Rule("personal","主入口",0,start,start,end,0);
        var r=result.get(0);
        return new Rule(r.get("mode_name").toString(),r.get("entrance").toString(),number(r,"register_at"),number(r,"show_at"),number(r,"start_at"),Math.min(end,number(r,"stop_at")),number(r,"version_no"));
    }
    public static boolean worker(Identity.User u,Map<String,Object> e){
        return u.role().equals("gate")&&(u.scope().isEmpty()?u.uid().equals(e.get("gate_user")):u.scope().equals(e.get("id").toString()));
    }
    public static void serve(HttpServletRequest req,HttpServletResponse res,String op,int id)throws Exception{
        require(req.getQueryString()==null,"签到参数须通过表单正文提交");
        res.setHeader("Referrer-Policy","no-referrer");
        try(var c=db(req,"primary")){
            c.setTransactionIsolation(Connection.TRANSACTION_READ_COMMITTED);c.setAutoCommit(false);
            try{
                var e=event(c,id);var u=Identity.identify(c,req);allow(!u.uid().isEmpty());
                var r=rule(c,e);long t=now();
                var out=new LinkedHashMap<String,Object>();
                out.put("serverTime",t);out.put("showAt",r.show);out.put("startAt",r.start);out.put("stopAt",r.stop);out.put("registerAt",r.register);
                out.put("mode",r.mode);out.put("entrance",r.entrance);
                boolean student=u.role().equals("student")&&u.scope().isEmpty(),gate=worker(u,e);
                boolean owner=u.role().equals("club")&&u.effective().equals(e.get("owner"))||u.role().equals("admin")&&(u.scope().isEmpty()||u.scope().equals(String.valueOf(id)));
                allow(student||gate||owner);
                if(op.equals("configure")){
                    allow(owner);String mode=field(req,"mode",16),door=field(req,"entrance",64);
                    require(Set.of("personal","public","closed").contains(mode),"签到方式无效");
                    long reg=param(req,"register",0),show=param(req,"show",-1),start=param(req,"start",-1),stop=param(req,"stop",-1);
                    require(reg>=0&&reg<=number(e,"deadline")&&reg<=show&&show<=start&&start<stop&&stop<=number(e,"ends"),"请核对报名、亮码、签到和活动结束的先后时间");
                    require(param(req,"revision",-1)==r.revision,"规则已变更，请重新载入");
                    change(c,"DELETE FROM attendance_rule WHERE event_id=?",id);
                    change(c,"INSERT INTO attendance_rule VALUES(?,?,?,?,?,?,?,?)",id,mode,door,reg,show,start,stop,r.revision+1);
                    Identity.audit(c,req,u,"attendance.configure",String.valueOf(id),"ok",mode+" "+door+" "+reg+"/"+show+"/"+start+"/"+stop);
                    change(c,"INSERT INTO outbox(event_id,action) VALUES(?,'attendance.configure')",id);
                    out.clear();out.put("status","saved");
                }else if(op.equals("status")){
                    out.put("revision",r.revision);out.put("phase",e.get("phase"));
                    if(student)out.put("receipt",rows(c,"SELECT id,checked_at FROM tickets WHERE student=? AND event_id=? AND state='in'",u.uid(),id));
                    if(gate||owner)out.put("entries",rows(c,"SELECT COALESCE(a.entrance,'历史入口未记录') entrance,COUNT(*) total FROM tickets t LEFT JOIN attendance_receipt a ON a.ticket_id=t.id WHERE t.event_id=? AND t.state='in' GROUP BY COALESCE(a.entrance,'历史入口未记录')",id));
                }else if(op.equals("lookup")||op.equals("correct")){
                    allow(gate||owner);String subject=field(req,"student",64);
                    var current=rows(c,"SELECT a.*,(SELECT COUNT(*) FROM attendance_correction h WHERE h.ticket_id=a.ticket_id) AS correction_version FROM attendance_receipt a WHERE a.event_id=? AND a.student=?",id,subject);
                    if(op.equals("lookup"))out.put("records",current);
                    else{
                        allow(u.role().equals("admin"));String reason=Identity.safePrompt(field(req,"reason",240));
                        require(!current.isEmpty(),"没有可更正的有效记录");var old=current.get(0);
                        require(number(old,"correction_version")==param(req,"version",0)&&number(old,"processed")==param(req,"processed",-1)&&number(old,"ticket_id")==param(req,"ticket",-1),"记录已变化，请重新查找");
                        Object ticket=old.get("ticket_id");
                        change(c,"INSERT INTO attendance_correction VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",UUID.randomUUID().toString(),id,subject,ticket,old.get("entrance"),old.get("operator_id"),old.get("method_name"),old.get("occurred"),old.get("processed"),old.get("reason"),u.uid(),t,reason);
                        change(c,"DELETE FROM attendance_receipt WHERE event_id=? AND student=?",id,subject);
                        change(c,"DELETE FROM entry_history WHERE ticket_id=?",ticket);
                        change(c,"UPDATE tickets SET state='booked',checked_at=0 WHERE id=? AND state='in'",ticket);
                        change(c,"DELETE FROM attendance_challenge WHERE event_id=?",id);
                        change(c,"INSERT INTO outbox(event_id,action) VALUES(?,'attendance.correct')",id);
                        out.put("status","corrected");
                    }
                }else{
                    boolean personal=r.mode.equals("personal");
                    require("live".equals(e.get("phase"))&&!r.mode.equals("closed")&&t<r.stop,"签到已关闭");
                    require(r.entrance.equals(req.getParameter("entrance")),"当前入口不适用");
                    if(op.equals("issue")){
                        allow(personal?student:gate);
                        var mine=personal?rows(c,"SELECT id FROM tickets WHERE event_id=? AND student=? AND state='booked'",id,u.uid()):List.<Map<String,Object>>of();
                        require(!personal||!mine.isEmpty(),"无有效票");
                        if(t<r.show){out.clear();out.put("serverTime",t);out.put("showAt",r.show);out.put("status","waiting");}
                        else{
                            long until=nextRotation(t,r.stop);String code=Identity.secret();
                            change(c,"DELETE FROM attendance_challenge WHERE event_id=? AND valid_until<=?",id,t);
                            change(c,"INSERT INTO attendance_challenge VALUES(?,?,?,?,?,?,?,?,?,?,?)",digest(code),id,r.mode,r.entrance,personal?mine.get(0).get("id"):0,u.uid(),Objects.toString(req.getHeader("X-Campus-Grant"),""),t,until,r.revision,e.get("revision"));
                            out.put("status","active");out.put("code",code);out.put("validFrom",t);out.put("validUntil",until);out.put("refreshAt",until);
                        }
                    }else{
                        require(op.equals("verify")||op.equals("manual"),"未知签到操作");boolean manual=op.equals("manual");
                        allow(manual?gate:personal?gate:student);require(t>=r.start,"签到尚未开始");
                        String actor=u.uid(),reason="",subject;long happened=t;
                        if(manual){reason=Identity.safePrompt(field(req,"reason",240));subject=field(req,"student",64);happened=param(req,"occurred",t);require(happened>=r.start&&happened<=t,"发生时间无效");}
                        else{
                            require(r.mode.equals(req.getParameter("mode")),"签到用途不符");
                            var found=rows(c,"SELECT * FROM attendance_challenge WHERE digest=? AND event_id=? AND mode_name=?",digest(field(req,"code",64)),id,r.mode);
                            require(!found.isEmpty(),"码已过期或场次、用途不符，请刷新");var ch=found.get(0);
                            require(within(t,number(ch,"valid_from"),number(ch,"valid_until"))&&r.revision==number(ch,"rule_revision")&&number(e,"revision")==number(ch,"event_revision"),"码已过期，请刷新");
                            require(r.entrance.equals(ch.get("entrance")),"当前入口不适用");
                            if(personal){subject=ch.get("issuer").toString();require(!rows(c,"SELECT id FROM tickets WHERE id=? AND event_id=? AND student=?",ch.get("ticket_id"),id,subject).isEmpty(),"无有效票");}
                            else{subject=u.uid();String issuer=ch.get("issuer").toString(),grant=ch.get("grant_id").toString();
                                require(!rows(c,"SELECT uid FROM identities WHERE uid=? AND status='active'",issuer).isEmpty(),"投屏授权已撤销");
                                if(grant.isEmpty())require(issuer.equals(e.get("gate_user"))&&!rows(c,"SELECT uid FROM identities WHERE uid=? AND base_role='gate'",issuer).isEmpty(),"投屏授权已撤销");
                                else require(!rows(c,"SELECT gid FROM role_grants WHERE gid=? AND uid=? AND scope_id=? AND role_name='gate' AND expires>?",grant,issuer,String.valueOf(id),t).isEmpty(),"投屏授权已撤销");
                            }
                        }
                        var tickets=rows(c,"SELECT id,state,checked_at FROM tickets WHERE event_id=? AND student=?",id,subject);
                        require(!tickets.isEmpty(),"无有效票");var ticket=tickets.get(0);
                        if("in".equals(ticket.get("state"))){out.put("status","already");out.put("processed",ticket.get("checked_at"));}
                        else{
                            require("booked".equals(ticket.get("state")),"无有效票");Object tid=ticket.get("id");
                            change(c,"INSERT INTO attendance_receipt VALUES(?,?,?,?,?,?,?,?,?)",id,subject,tid,r.entrance,actor,manual?"manual":r.mode,happened,t,reason);
                            change(c,"INSERT INTO entry_history(ticket_id,event_id,venue_name,venue_id,at_time) VALUES(?,?,?,(SELECT id FROM campus_venues WHERE name=?),?)",tid,id,e.get("place"),e.get("place"),t);
                            change(c,"UPDATE tickets SET state='in',checked_at=? WHERE id=?",t,tid);
                            change(c,"INSERT INTO audit_log(event_id,actor,action,at_time) VALUES(?,?,'/checkin',?)",id,actor,t);
                            change(c,"INSERT INTO outbox(event_id,action) VALUES(?,'/checkin')",id);
                            out.put("status","accepted");out.put("processed",t);
                        }
                        out.put("receiptId",ticket.get("id"));
                    }
                }
                c.commit();output(res,out);
            }catch(Exception ex){c.rollback();throw ex;}
        }
    }
}
