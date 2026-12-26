package campus;

import campus.infra.CampusTokens;
import campus.infra.SessionRegistry;
import campus.event.TicketActions;
import campus.venue.VenueDirectory;
import campus.study.PeerStudy;
import campus.community.PersonalCard;

import java.sql.*;
import java.util.*;
import java.security.*;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import jakarta.servlet.http.*;
import static campus.Api.*;
import static campus.Workflow.*;

public final class Identity {
    public static final SecureRandom RANDOM=new SecureRandom();
    public static final Base64.Encoder B64=Base64.getUrlEncoder().withoutPadding();
    public static String secret(){byte[] b=new byte[32];RANDOM.nextBytes(b);return B64.encodeToString(b);}
    public static String sha(String s)throws Exception{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(s.getBytes(java.nio.charset.StandardCharsets.UTF_8)));}
    public static byte[] derive(String s,byte[] salt)throws Exception{
        var spec=new PBEKeySpec(s.toCharArray(),salt,600000,256);
        try{return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();}finally{spec.clearPassword();}
    }
    public static String hash(String pw)throws Exception{
        require(pw.length()>=12 && pw.length()<=128,"密码长度应为12至128字符");byte[] salt=new byte[16];RANDOM.nextBytes(salt);
        return B64.encodeToString(salt)+"."+B64.encodeToString(derive(pw,salt));
    }
    public static boolean matches(String password,String encoded)throws Exception{
        String[] parts=encoded.split("\\.");return MessageDigest.isEqual(Base64.getUrlDecoder().decode(parts[1]),derive(password,Base64.getUrlDecoder().decode(parts[0])));
    }
    public record User(String uid,String role,String effective,String scope,String session){}
    public static final String AUTH_CACHE_ATTR=Identity.class.getName()+".verifiedAuth";
    private record CachedAuth(String authorization,String grant,User user){}
    public static final User PUBLIC=new User("","","","","");
    public static final ThreadLocal<User> active=new ThreadLocal<>();
    public static String role(String id){User u=active.get();return u!=null && !id.isEmpty() && id.equals(u.effective)?u.role:"";}
    public static User cached(HttpServletRequest r){
        if(r==null)return null;
        Object attr=r.getAttribute(AUTH_CACHE_ATTR);
        if(!(attr instanceof CachedAuth entry))return null;
        if(Objects.equals(entry.authorization(),r.getHeader("Authorization"))
            && Objects.equals(entry.grant(),r.getHeader("X-Campus-Grant"))){
            return entry.user();
        }
        return null;
    }
    public static User identify(Connection c,HttpServletRequest r)throws Exception{
        if(r!=null){
            User hit=cached(r);
            if(hit!=null)return hit;
        }
        String header=r==null?null:r.getHeader("Authorization");if(header==null)return PUBLIC;
        allow(header.startsWith("Bearer "));String bearer=header.substring(7);String subject=CampusTokens.verifiedSubject(bearer);String digest=sha(bearer);
        var found=rows(c,"SELECT i.uid,i.base_role FROM login_sessions s JOIN identities i ON i.uid=s.uid WHERE s.digest=? AND s.expires>? AND i.status='active'",digest,now());
        allow(!found.isEmpty());var row=found.get(0);String uid=row.get("uid").toString(),role=row.get("base_role").toString();
        allow(subject==null || (subject.equals(uid) && SessionRegistry.matches(digest,uid)));
        String gid=r.getHeader("X-Campus-Grant");
        User resolved;
        if(gid==null||gid.isBlank()){
            resolved=new User(uid,role,uid,"",digest);
        }else{
            var gs=rows(c,"SELECT role_name,scope_id FROM role_grants WHERE uid=? AND gid=? AND expires>?",uid,gid,now());allow(!gs.isEmpty());
            String delegated=gs.get(0).get("role_name").toString(),scope=gs.get(0).get("scope_id").toString();
            resolved=new User(uid,delegated,delegated.equals("club")?scope:uid,scope,digest);
        }
        r.setAttribute(AUTH_CACHE_ATTR,new CachedAuth(header,gid,resolved));
        return resolved;
    }
    public static void audit(Connection c,HttpServletRequest r,User u,String action,String resource,String result,String summary)throws Exception{
        change(c,"INSERT INTO auth_audit(at_time,actor,role_name,action,resource_id,result,request_id,node,summary) VALUES(?,?,?,?,?,?,?,?,?)",now(),u.uid,u.role,action,resource,result,r.getAttribute("trace"),System.getProperty("campus.node",System.getenv().getOrDefault("HOSTNAME","tomcat")),summary);
    }
    public static boolean gate(String who,Map<String,Object> e){
        User u=active.get();return u!=null&&u.role.equals("gate")&&(u.scope.isEmpty()?who.equals(e.get("gate_user")):u.scope.equals(e.get("id").toString()));
    }
    public static void limit(Connection c,String key)throws Exception{
        String k=sha(key);
        // Serialize creation of a new bucket as well as concurrent attempts on both nodes.
        scheduleLock(c);var found=rows(c,"SELECT attempts,since_time FROM auth_throttle WHERE bucket=?",k);
        if(found.isEmpty())change(c,"INSERT INTO auth_throttle VALUES(?,1,?)",k,now());
        else if(number(found.get(0),"since_time")+60<=now())change(c,"UPDATE auth_throttle SET attempts=1,since_time=? WHERE bucket=?",now(),k);
        else {require(number(found.get(0),"attempts")<15,"尝试次数过多，请稍后再试");change(c,"UPDATE auth_throttle SET attempts=attempts+1 WHERE bucket=?",k);}
    }
    public static final java.util.regex.Pattern CREDENTIAL=java.util.regex.Pattern.compile("(?:[A-Za-z0-9_-]+\\.){2}[A-Za-z0-9_-]+|[A-Za-z0-9_-]{43,}");
    public static String safePrompt(String text){return CREDENTIAL.matcher(text).replaceAll("[已移除凭证]");}
    public static String timed(Connection c,String kind,String subject,int event,long revision,long ticket,long until)throws Exception{
        String code=secret();
        change(c,"DELETE FROM campus_time_action WHERE kind=? AND subject_id=? AND event_id=?",kind,subject,event);
        change(c,"INSERT INTO campus_time_action VALUES(?,?,?,?,?,?,?)",sha(code),kind,subject,event,revision,ticket,until);
        return code;
    }
    public static void consume(Connection c,String code,String kind,String subject,int event,long revision,long ticket)throws Exception{
        try(var q=query(c,"DELETE FROM campus_time_action WHERE digest=? AND kind=? AND subject_id=? AND event_id=? AND revision=? AND ticket_id=? AND expires>?",sha(code),kind,subject,event,revision,ticket,now())){
            require(q.executeUpdate()==1,"操作已过期、已使用或状态已变，请重新发起");
        }
    }
    public static Object handle(Connection c,HttpServletRequest r,String op,User u)throws Exception{
        boolean get=r.getMethod().equals("GET");
        if(op.equals("reviewHistory")||op.equals("forgetReview")){
            allow(!u.uid.isBlank()&&u.scope.isEmpty()&&u.uid.equals(u.effective)&&Set.of("club","admin").contains(u.role));
            String kind="recent_"+u.role;
            if(op.equals("reviewHistory")){
                allow(get);
                String owner=u.role.equals("club")?" AND e.owner=a.subject_id":"";
                return rows(c,"SELECT a.event_id AS id,a.revision AS checked_revision,a.expires FROM campus_time_action a JOIN events e ON e.id=a.event_id WHERE a.subject_id=? AND a.kind=? AND a.expires>?"+owner+" ORDER BY a.expires DESC,a.event_id DESC LIMIT 30",u.uid,kind,now());
            }
            allow(r.getMethod().equals("POST"));
            int id=Integer.parseInt(field(r,"id",12));
            try(var q=query(c,"DELETE FROM campus_time_action WHERE subject_id=? AND kind=? AND event_id=? AND expires=? AND revision=?",u.uid,kind,id,param(r,"expires",-1),param(r,"revision",-1))){
                require(q.executeUpdate()==1,"记录已变化，请重新打开列表");
            }
            return Map.of("ok",true);
        }
        if(get){
            allow(!u.uid.isEmpty());
            if(op.equals("card")){
                allow(u.scope.isEmpty()&&u.uid.equals(u.effective)&&r.getHeader("X-Campus-Grant")==null);
                allow(u.uid.equals(r.getParameter("account")));
                return PersonalCard.read(c,u.uid);
            }
            if(op.equals("me"))return Map.of("user",u.uid,"effective",u.effective,"role",u.role,"profile",rows(c,"SELECT display_name,personalized FROM identities WHERE uid=?",u.uid).get(0),"grants",rows(c,"SELECT gid,role_name,scope_id,expires FROM role_grants WHERE uid=? AND expires>?",u.uid,now()));
            if(op.equals("users")){allow(u.role.equals("system"));return rows(c,"SELECT uid,base_role,status FROM identities WHERE uid>? ORDER BY uid LIMIT 100",Objects.toString(r.getParameter("after"),""));}
            if(op.equals("grants")){allow(u.role.equals("system"));return rows(c,"SELECT gid,uid,role_name,scope_id,expires FROM role_grants WHERE uid=?",field(r,"user",32));}
            if(op.equals("audit")){allow(Set.of("system","auditor").contains(u.role));audit(c,r,u,op,"audit","ok","查询审计");String action=Objects.toString(r.getParameter("action"),"");return rows(c,"SELECT * FROM auth_audit WHERE seq<? AND (?='' OR action=?) ORDER BY seq DESC LIMIT 100",param(r,"before",Long.MAX_VALUE),action,action);}
            throw new IllegalArgumentException("未知查询");
        }
        allow(r.getMethod().equals("POST"));
        if(op.equals("refresh")){
            allow(!u.uid.isEmpty());
            var claims=com.nimbusds.jwt.SignedJWT.parse(r.getHeader("Authorization").substring(7)).getJWTClaimsSet();
            Long origin=claims.getLongClaim("origin");if(origin==null)origin=claims.getIssueTime().toInstant().getEpochSecond();
            allow(origin+86400>now());
            if(claims.getExpirationTime().getTime()>System.currentTimeMillis()+305000)
                return Map.of("token",r.getHeader("Authorization").substring(7));
            try(var del=query(c,"DELETE FROM login_sessions WHERE digest=? AND expires>?",u.session,now())){allow(del.executeUpdate()==1);}
            String fresh=CampusTokens.issue(u.uid,origin);
            SessionRegistry.issue(sha(fresh),u.uid);change(c,"INSERT INTO login_sessions VALUES(?,?,?)",sha(fresh),u.uid,Math.min(now()+28800,origin+86400));
            return Map.of("token",fresh);
        }
        if(op.equals("discardReview")){
            allow(Set.of("club","admin").contains(u.role));
            change(c,"DELETE FROM campus_time_action WHERE subject_id=? AND digest=? AND kind IN ('submit','approve')",u.uid,sha(field(r,"intent",64)));
            return Map.of("ok",true);
        }
        if(op.equals("prepareReview")){
            String action=field(r,"action",12);
            allow(u.scope.isEmpty()&&u.uid.equals(u.effective)&&
                ((action.equals("submit")&&u.role.equals("club"))||(action.equals("approve")&&u.role.equals("admin"))));
            int id=Integer.parseInt(field(r,"id",12));
            scheduleLock(c);
            var e=event(c,id);
            if(action.equals("submit"))allow(u.uid.equals(e.get("owner")));
            require(action.equals("submit")?Set.of("draft","rejected").contains(e.get("phase")):"pending".equals(e.get("phase")),"申请状态已更新，请重新选择");
            long rev=number(e,"revision");
            require(rev==param(r,"revision",-1),"申请内容已变化，请刷新列表");
            require(number(e,"deadline")>now()&&number(e,"starts")>now(),"请先调整报名截止时间和活动时间");
            VenueDirectory.validateCapacity(c,e.get("place").toString(),number(e,"capacity"));
            conflict(c,id,e.get("place").toString(),number(e,"starts"),number(e,"ends"));
            long start=now(),until=Math.min(start+120,number(e,"deadline"));
            var view=new LinkedHashMap<String,Object>();
            for(String k:List.of("id","owner","title","place","starts","ends","deadline","capacity","revision","phase"))view.put(k,e.get(k));
            // Separate namespace, no recoverable credential. Only event/version/expiry are read back.
            String recent="recent_"+u.role;
            change(c,"DELETE FROM campus_time_action WHERE kind=? AND subject_id=? AND expires<=?",recent,u.uid,start);
            timed(c,recent,u.uid,id,rev,0,start+7*86400);
            return Map.of("event",view,"issued",start,"expires",until,"code",timed(c,action,u.uid,id,rev,0,until));
        }
        if(op.equals("discardAction")){
            allow(u.role.equals("student"));change(c,"DELETE FROM campus_time_action WHERE subject_id=? AND digest=? AND kind IN ('join','cancel','confirm')",u.uid,sha(field(r,"intent",64)));return Map.of("ok",true);
        }
        if(op.equals("prepareAction")){
            allow(u.role.equals("student"));int event=Integer.parseInt(field(r,"id",12));var e=event(c,event);
            String action=field(r,"action",12);require(Set.of("join","cancel","confirm").contains(action),"不支持的助手操作");
            long until=now()+120;
            if(!action.equals("join")){
                var ticket=TicketActions.lock(c,u.uid,event,r,action.equals("confirm"));
                until=Math.min(until,ticket.ends());
                if(ticket.state().equals("offered"))until=Math.min(until,ticket.expires());
                return Map.of("code",timed(c,action,u.uid,event,ticket.intentRevision(),ticket.ticketId(),until),"expires",until);
            }
            require("live".equals(e.get("phase"))&&rows(c,"SELECT id FROM tickets WHERE student=? AND event_id=?",u.uid,event).isEmpty(),"场次或票据已变更");
            return Map.of("code",timed(c,action,u.uid,event,number(e,"revision"),0,until),"expires",until);
        }
        if(Set.of("issueInvite","issueReset","revokeLink").contains(op)){
            allow(u.role.equals("system"));String target=field(r,"user",32);
            require(target.matches("[A-Za-z0-9_-]{2,32}"),"账号格式不正确");scheduleLock(c);
            audit(c,r,u,op,target,"ok","账户时效操作");
            if(op.equals("revokeLink")){change(c,"DELETE FROM campus_time_action WHERE subject_id=? AND kind IN ('invite','reset')",target);return Map.of("ok",true);}
            boolean invite=op.equals("issueInvite");var users=rows(c,"SELECT status,base_role FROM identities WHERE uid=?",target);
            require(invite?users.isEmpty()&&!Accounts.all.containsKey(target):!users.isEmpty()&&"active".equals(users.get(0).get("status"))&&"student".equals(users.get(0).get("base_role")),"目标不适用");
            long end=now()+(invite?86400:600);return Map.of("code",timed(c,invite?"invite":"reset",target,0,0,0,end),"expires",end);
        }
        if(Set.of("login","register","recover").contains(op)){
            String id=field(r,"user",32);require(id.matches("[A-Za-z0-9_-]{2,32}")&&!id.equals("screen"),"账号格式不正确");
            r.setAttribute("claimedUser",id);limit(c,op+":"+r.getRemoteAddr()+":"+id);if(!op.equals("login"))limit(c,op+":"+r.getRemoteAddr());c.commit();
            scheduleLock(c);var found=rows(c,"SELECT * FROM identities WHERE uid=? FOR UPDATE",id);
            if(op.equals("register")){
                require(found.isEmpty()&&!Accounts.all.containsKey(id),"账号不可用");
                if(r.getParameter("invite")!=null||!rows(c,"SELECT digest FROM campus_time_action WHERE kind='invite' AND subject_id=?",id).isEmpty())consume(c,Objects.toString(r.getParameter("invite"),""),"invite",id,0,0,0);String code=secret();
                change(c,"INSERT INTO identities(uid,pw,recovery,base_role,display_name,status) VALUES(?,?,?,'student',?,'active')",id,hash(field(r,"password",128)),sha(code),id);
                audit(c,r,new User(id,"student",id,"",""),op,id,"ok","基础学生身份");return Map.of("recovery",code);
            }
            if(found.isEmpty())throw new SecurityException();
            var row=found.get(0);allow("active".equals(row.get("status")));
            if(op.equals("recover")){
                if(r.getParameter("reset")!=null)consume(c,field(r,"reset",64),"reset",id,0,0,0);
                else allow(sha(field(r,"recovery",128)).equals(row.get("recovery")));
                change(c,"DELETE FROM campus_time_action WHERE subject_id=? AND kind='reset'",id);String code=secret();
                change(c,"UPDATE identities SET pw=?,recovery=? WHERE uid=?",hash(field(r,"password",128)),sha(code),id);change(c,"DELETE FROM login_sessions WHERE uid=?",id);
                audit(c,r,new User(id,"",id,"",""),op,id,"ok","重置并撤销会话");return Map.of("recovery",code);
            }
            allow(matches(field(r,"password",128),row.get("pw").toString()));change(c,"DELETE FROM auth_throttle WHERE bucket=?",sha(op+":"+r.getRemoteAddr()+":"+id));String token=CampusTokens.issue(id);SessionRegistry.issue(sha(token),id);
            change(c,"INSERT INTO login_sessions VALUES(?,?,?)",sha(token),id,now()+28800);
            audit(c,r,new User(id,row.get("base_role").toString(),id,"",""),op,id,"ok","签发会话");
            return Map.of("token",token,"user",id,"role",row.get("base_role"),"expiresIn",28800);
        }
        allow(!u.uid.isEmpty());String target=u.uid,summary="";
        if(Set.of("freeze","unfreeze","grant","revoke").contains(op)){
            allow(u.role.equals("system"));target=field(r,"user",32);allow(!target.equals(u.uid));
            if("freeze".equals(op))scheduleLock(c);
            var found=rows(c,"SELECT base_role,status FROM identities WHERE uid=? FOR UPDATE",target);require(!found.isEmpty(),"账号不存在");
            if(op.equals("grant")){
                String role=field(r,"role",16),scope=Objects.toString(r.getParameter("scope"),"").strip();long until=param(r,"expires",0);
                require(Set.of("club","gate","admin","auditor").contains(role)&&until>now(),"角色或期限无效");
                if(role.equals("club"))require(!rows(c,"SELECT uid FROM identities WHERE uid=? AND base_role='club'",scope).isEmpty(),"社团不存在");
                else if(role.equals("gate"))require(!rows(c,"SELECT id FROM events WHERE id=?",Integer.parseInt(scope)).isEmpty(),"场次不存在");
                else require(scope.isEmpty(),"全局角色范围应为空");
                change(c,"DELETE FROM role_grants WHERE uid=? AND role_name=? AND scope_id=?",target,role,scope);
                change(c,"INSERT INTO role_grants VALUES(?,?,?,?,?)",UUID.randomUUID().toString(),target,role,scope,until);summary=role+" "+scope+" 到 "+until;
            }else if(op.equals("revoke"))change(c,"DELETE FROM role_grants WHERE uid=? AND gid=?",target,field(r,"grant",36));
            else {String status=op.equals("freeze")?"frozen":"active";require(!"closed".equals(found.get(0).get("status")),"账号已关闭");change(c,"UPDATE identities SET status=? WHERE uid=?",status,target);if(status.equals("frozen"))PeerStudy.suspend(c,target);summary=found.get(0).get("status")+" → "+status;}
            change(c,"DELETE FROM login_sessions WHERE uid=?",target);
        }else if(op.equals("logout")){SessionRegistry.revoke(u.session);change(c,"DELETE FROM login_sessions WHERE digest=?",u.session);}
        else if(op.equals("logoutAll"))change(c,"DELETE FROM login_sessions WHERE uid=?",u.uid);
        else if(op.equals("logoutOthers")){
            allow(u.scope.isEmpty() && !u.session.isBlank());
            var pw=rows(c,"SELECT pw FROM identities WHERE uid=? AND status='active' FOR UPDATE",u.uid);
            allow(pw.size()==1 && matches(field(r,"current",128),pw.get(0).get("pw").toString()));
            change(c,"DELETE FROM login_sessions WHERE uid=? AND digest<>?",u.uid,u.session);
        }
        else if(op.equals("password")||op.equals("close")){
            if("close".equals(op))scheduleLock(c);
            var row=rows(c,"SELECT pw FROM identities WHERE uid=? FOR UPDATE",u.uid).get(0);allow(matches(field(r,"current",128),row.get("pw").toString()));
            change(c,"DELETE FROM campus_time_action WHERE subject_id=?",u.uid);
            if(op.equals("password")){
                String replacement=field(r,"password",128);
                require(replacement.equals(r.getParameter("password").strip()) && replacement.equals(r.getParameter("password")),"密码首尾不能有空格");
                require(!replacement.equals(field(r,"current",128)),"新密码不能与当前密码相同");
                change(c,"UPDATE identities SET pw=? WHERE uid=?",hash(replacement),u.uid);
            }
            else {
                require(u.role.equals("student"),"管理账号须先完成交接");scheduleLock(c);
                for(var t:rows(c,"SELECT event_id FROM tickets WHERE student=? AND state<>'in' ORDER BY event_id",u.uid)){
                    int id=(int)number(t,"event_id");var e=event(c,id);releaseMembership(c,id,u.uid,true);change(c,"DELETE FROM tickets WHERE event_id=? AND student=?",id,u.uid);fill(c,e);change(c,"INSERT INTO outbox(event_id,action) VALUES(?,'account_closed')",id);
                }
                String alias="anon-"+UUID.randomUUID().toString().replace("-","").substring(0,24);
                StudyHelp.erase(c,u.uid);
                change(c,"DELETE FROM attendance_challenge WHERE issuer=?",u.uid);
                change(c,"UPDATE attendance_receipt SET student=? WHERE student=?",alias,u.uid);
                change(c,"UPDATE attendance_correction SET student=? WHERE student=?",alias,u.uid);
                change(c,"UPDATE tickets SET student=? WHERE student=?",alias,u.uid);
                change(c,"UPDATE notices SET student=? WHERE student=?",alias,u.uid);
                change(c,"UPDATE change_receipts SET student=? WHERE student=?",alias,u.uid);
                change(c,"UPDATE round_member SET uid=? WHERE uid=?",alias,u.uid);
                change(c,"UPDATE audit_log SET actor=? WHERE actor=?",alias,u.uid);
                change(c,"INSERT INTO graph_forget(uid) SELECT ? WHERE NOT EXISTS(SELECT 1 FROM graph_forget WHERE uid=?)",u.uid,u.uid);
                change(c,"DELETE FROM account_picture WHERE uid=?",u.uid);
                change(c,"UPDATE identities SET status='closed',display_name='已注销',personalized=0,recovery='',pw='' WHERE uid=?",u.uid);change(c,"DELETE FROM role_grants WHERE uid=?",u.uid);
            }
            change(c,"DELETE FROM login_sessions WHERE uid=?",u.uid);
        }else if(op.equals("profile"))return PersonalCard.save(c,r,u);
        else throw new IllegalArgumentException("未知操作");
        audit(c,r,u,op,target,"ok",summary);return Map.of("ok",true);
    }
}
