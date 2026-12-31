package campus;

import campus.access.Accounts;
import campus.access.Identity.User;
import campus.booking.TicketActions;
import campus.community.PersonalCard;
import campus.infra.CampusTokens;
import campus.infra.SessionRegistry;
import campus.study.PeerStudy;
import campus.venue.VenueDirectory;
import jakarta.servlet.http.*;
import java.security.*;
import java.sql.*;
import java.util.*;
import static campus.access.Identity.audit;
import static campus.access.Identity.consume;
import static campus.access.Identity.hash;
import static campus.access.Identity.limit;
import static campus.access.Identity.matches;
import static campus.access.Identity.secret;
import static campus.access.Identity.sha;
import static campus.access.Identity.timed;
import static campus.booking.Workflow.conflict;
import static campus.booking.Workflow.event;
import static campus.booking.Workflow.fill;
import static campus.booking.Workflow.releaseMembership;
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

/** Account operations are coordinated here, after authentication, inside the caller's transaction. */
public final class AccountActions {
    static volatile java.net.URI aiBaseOverride;
    private static final java.net.http.HttpClient AI_HTTP = java.net.http.HttpClient.newBuilder()
        .version(java.net.http.HttpClient.Version.HTTP_1_1)
        .connectTimeout(java.time.Duration.ofSeconds(2)).build();
    private AccountActions() {}
    private static boolean hasTable(Connection c, String table) throws SQLException {
        for (String candidate : List.of(table, table.toUpperCase(Locale.ROOT))) {
            try (var tables = c.getMetaData().getTables(c.getCatalog(), null, candidate, null)) {
                while (tables.next()) {
                    if (table.equalsIgnoreCase(tables.getString("TABLE_NAME"))) return true;
                }
            }
        }
        return false;
    }
    private static java.net.URI resolveAiBase() {
        if (aiBaseOverride != null) return aiBaseOverride;
        String configured = System.getenv("CAMPUS_AI_URL");
        if (campus.infra.RuntimeSettings.LOCAL) {
            if (configured != null && !configured.isBlank()) return java.net.URI.create(configured);
            var file = java.nio.file.Path.of(System.getProperty("catalina.base", "."), "conf", "library.port");
            if (java.nio.file.Files.isRegularFile(file)) {
                try {
                    int port = Integer.parseInt(java.nio.file.Files.readString(file).strip());
                    if (port > 1024 && port <= 65535) {
                        String host = System.getenv().getOrDefault("CAMPUS_LIBRARY_HOST", "127.0.0.1");
                        return java.net.URI.create("http://" + host + ":" + port);
                    }
                } catch (Exception ignored) {
                    return null;
                }
            }
            return null;
        }
        return java.net.URI.create(configured != null && !configured.isBlank() ? configured : "http://ai-service:8000");
    }
    private static java.net.http.HttpResponse<byte[]> aiRequest(java.net.URI base, String method, String path, String bearer) throws Exception {
        var req = java.net.http.HttpRequest.newBuilder(base.resolve(path))
            .timeout(java.time.Duration.ofSeconds(4))
            .method(method, java.net.http.HttpRequest.BodyPublishers.noBody())
            .header("Authorization", bearer);
        String internal = AiGateway.internalToken();
        if (!internal.isEmpty()) req.header("X-Internal-Token", internal);
        return AI_HTTP.send(req.build(), java.net.http.HttpResponse.BodyHandlers.ofByteArray());
    }
    private static void eraseAiData(Connection c, HttpServletRequest r, User u) throws Exception {
        java.net.URI base = resolveAiBase();
        if (base == null) {
            campus.infra.RuntimeSettings.log.warn("Account close AI cleanup pending retry for uid={}: ai_unconfigured", u.uid());
            audit(c, r, u, "close_ai_cleanup", u.uid(), "pending_retry", "待重试AI清理: ai_unconfigured");
            return;
        }
        List<String> pending = new ArrayList<>();
        String bearer = r.getHeader("Authorization");
        if (bearer == null || bearer.isBlank()) {
            pending.add("missing_auth");
        } else {
            String prefix = AiGateway.prefix(u);
            try {
                int faceStatus = aiRequest(base, "DELETE", prefix + "/face", bearer).statusCode();
                if ((faceStatus < 200 || faceStatus >= 300) && faceStatus != 404) {
                    pending.add("face:" + faceStatus);
                }
            } catch (InterruptedException ex) {
                Thread.currentThread().interrupt();
                pending.add("face:InterruptedException");
            } catch (Exception ex) {
                pending.add("face:" + ex.getClass().getSimpleName());
            }
            try {
                var listResp = aiRequest(base, "GET", prefix + "/documents", bearer);
                int listStatus = listResp.statusCode();
                if (listStatus >= 200 && listStatus < 300) {
                    var root = campus.infra.HttpSupport.json.readTree(listResp.body());
                    if (root != null && root.isArray()) {
                        for (var item : root) {
                            String scope = item.path("scope").asText("");
                            String docId = item.path("id").asText("");
                            if (!scope.matches(AiController.SCOPE) || !docId.matches("[A-Za-z0-9_-]{1,64}")) continue;
                            try {
                                int delStatus = aiRequest(base, "DELETE", prefix + "/scopes/" + scope + "/documents/" + docId, bearer).statusCode();
                                if ((delStatus < 200 || delStatus >= 300) && delStatus != 404) {
                                    pending.add("doc:" + scope + "/" + docId + ":" + delStatus);
                                }
                            } catch (InterruptedException ex) {
                                Thread.currentThread().interrupt();
                                pending.add("doc:" + scope + "/" + docId + ":InterruptedException");
                            } catch (Exception ex) {
                                pending.add("doc:" + scope + "/" + docId + ":" + ex.getClass().getSimpleName());
                            }
                        }
                    }
                } else if (listStatus != 404) {
                    pending.add("documents:" + listStatus);
                }
            } catch (InterruptedException ex) {
                Thread.currentThread().interrupt();
                pending.add("documents:InterruptedException");
            } catch (Exception ex) {
                pending.add("documents:" + ex.getClass().getSimpleName());
            }
        }
        if (!pending.isEmpty()) {
            campus.infra.RuntimeSettings.log.warn("Account close AI cleanup pending retry for uid={}: {}", u.uid(), pending);
            String summary = "待重试AI清理: " + String.join(",", pending);
            if (summary.length() > 240) summary = summary.substring(0, 240);
            audit(c, r, u, "close_ai_cleanup", u.uid(), "pending_retry", summary);
        } else {
            audit(c, r, u, "close_ai_cleanup", u.uid(), "ok", "已清理人脸登记与私密文档");
        }
    }
    public static Object handle(Connection c,HttpServletRequest r,String op,User u)throws Exception{
        boolean get=r.getMethod().equals("GET");
        if(op.equals("reviewHistory")||op.equals("forgetReview")){
            allow(!u.uid().isBlank()&&u.scope().isEmpty()&&u.uid().equals(u.effective())&&Set.of("club","admin").contains(u.role()));
            String kind="recent_"+u.role();
            if(op.equals("reviewHistory")){
                allow(get);
                String owner=u.role().equals("club")?" AND e.owner=a.subject_id":"";
                return rows(c,"SELECT a.event_id AS id,a.revision AS checked_revision,a.expires FROM campus_time_action a JOIN events e ON e.id=a.event_id WHERE a.subject_id=? AND a.kind=? AND a.expires>?"+owner+" ORDER BY a.expires DESC,a.event_id DESC LIMIT 30",u.uid(),kind,now());
            }
            allow(r.getMethod().equals("POST"));
            int id=Integer.parseInt(field(r,"id",12));
            try(var q=query(c,"DELETE FROM campus_time_action WHERE subject_id=? AND kind=? AND event_id=? AND expires=? AND revision=?",u.uid(),kind,id,param(r,"expires",-1),param(r,"revision",-1))){
                require(q.executeUpdate()==1,"记录已变化，请重新打开列表");
            }
            return Map.of("ok",true);
        }
        if(get){
            allow(!u.uid().isEmpty());
            if(op.equals("card")){
                allow(u.scope().isEmpty()&&u.uid().equals(u.effective())&&r.getHeader("X-Campus-Grant")==null);
                allow(u.uid().equals(r.getParameter("account")));
                return PersonalCard.read(c,u.uid());
            }
            if(op.equals("me"))return Map.of("user",u.uid(),"effective",u.effective(),"role",u.role(),"profile",rows(c,"SELECT display_name,personalized FROM identities WHERE uid=?",u.uid()).get(0),"grants",rows(c,"SELECT gid,role_name,scope_id,expires FROM role_grants WHERE uid=? AND expires>?",u.uid(),now()));
            if(op.equals("users")){allow(u.role().equals("system"));return rows(c,"SELECT uid,base_role,status FROM identities WHERE uid>? ORDER BY uid LIMIT 100",Objects.toString(r.getParameter("after"),""));}
            if(op.equals("grants")){allow(u.role().equals("system"));return rows(c,"SELECT gid,uid,role_name,scope_id,expires FROM role_grants WHERE uid=?",field(r,"user",32));}
            if(op.equals("audit")){allow(Set.of("system","auditor").contains(u.role()));audit(c,r,u,op,"audit","ok","查询审计");String action=Objects.toString(r.getParameter("action"),"");return rows(c,"SELECT * FROM auth_audit WHERE seq<? AND (?='' OR action=?) ORDER BY seq DESC LIMIT 100",param(r,"before",Long.MAX_VALUE),action,action);}
            throw new IllegalArgumentException("未知查询");
        }
        allow(r.getMethod().equals("POST"));
        if(op.equals("refresh")){
            allow(!u.uid().isEmpty());
            var claims=com.nimbusds.jwt.SignedJWT.parse(r.getHeader("Authorization").substring(7)).getJWTClaimsSet();
            Long origin=claims.getLongClaim("origin");if(origin==null)origin=claims.getIssueTime().toInstant().getEpochSecond();
            allow(origin+86400>now());
            if(claims.getExpirationTime().getTime()>System.currentTimeMillis()+305000)
                return Map.of("token",r.getHeader("Authorization").substring(7));
            try(var del=query(c,"DELETE FROM login_sessions WHERE digest=? AND expires>?",u.session(),now())){allow(del.executeUpdate()==1);}
            String fresh=CampusTokens.from(r).issue(u.uid(),origin);
            SessionRegistry.from(r).issue(sha(fresh),u.uid());change(c,"INSERT INTO login_sessions VALUES(?,?,?)",sha(fresh),u.uid(),Math.min(now()+28800,origin+86400));
            return Map.of("token",fresh);
        }
        if(op.equals("discardReview")){
            allow(Set.of("club","admin").contains(u.role()));
            change(c,"DELETE FROM campus_time_action WHERE subject_id=? AND digest=? AND kind IN ('submit','approve')",u.uid(),sha(field(r,"intent",64)));
            return Map.of("ok",true);
        }
        if(op.equals("prepareReview")){
            String action=field(r,"action",12);
            allow(u.scope().isEmpty()&&u.uid().equals(u.effective())&&
                ((action.equals("submit")&&u.role().equals("club"))||(action.equals("approve")&&u.role().equals("admin"))));
            int id=Integer.parseInt(field(r,"id",12));
            scheduleLock(c);
            var e=event(c,id);
            if(action.equals("submit"))allow(u.uid().equals(e.get("owner")));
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
            String recent="recent_"+u.role();
            change(c,"DELETE FROM campus_time_action WHERE kind=? AND subject_id=? AND expires<=?",recent,u.uid(),start);
            timed(c,recent,u.uid(),id,rev,0,start+7*86400);
            return Map.of("event",view,"issued",start,"expires",until,"code",timed(c,action,u.uid(),id,rev,0,until));
        }
        if(op.equals("discardAction")){
            allow(u.role().equals("student"));change(c,"DELETE FROM campus_time_action WHERE subject_id=? AND digest=? AND kind IN ('join','cancel','confirm')",u.uid(),sha(field(r,"intent",64)));return Map.of("ok",true);
        }
        if(op.equals("prepareAction")){
            allow(u.role().equals("student"));int event=Integer.parseInt(field(r,"id",12));var e=event(c,event);
            String action=field(r,"action",12);require(Set.of("join","cancel","confirm").contains(action),"不支持的助手操作");
            long until=now()+120;
            if(!action.equals("join")){
                var ticket=TicketActions.lock(c,u.uid(),event,r,action.equals("confirm"));
                until=Math.min(until,ticket.ends());
                if(ticket.state().equals("offered"))until=Math.min(until,ticket.expires());
                return Map.of("code",timed(c,action,u.uid(),event,ticket.intentRevision(),ticket.ticketId(),until),"expires",until);
            }
            require("live".equals(e.get("phase"))&&rows(c,"SELECT id FROM tickets WHERE student=? AND event_id=?",u.uid(),event).isEmpty(),"场次或票据已变更");
            return Map.of("code",timed(c,action,u.uid(),event,number(e,"revision"),0,until),"expires",until);
        }
        if(Set.of("issueInvite","issueReset","revokeLink").contains(op)){
            allow(u.role().equals("system"));String target=field(r,"user",32);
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
            allow(matches(field(r,"password",128),row.get("pw").toString()));change(c,"DELETE FROM auth_throttle WHERE bucket=?",sha(op+":"+r.getRemoteAddr()+":"+id));String token=CampusTokens.from(r).issue(id);SessionRegistry.from(r).issue(sha(token),id);
            change(c,"INSERT INTO login_sessions VALUES(?,?,?)",sha(token),id,now()+28800);
            audit(c,r,new User(id,row.get("base_role").toString(),id,"",""),op,id,"ok","签发会话");
            return Map.of("token",token,"user",id,"role",row.get("base_role"),"expiresIn",28800);
        }
        allow(!u.uid().isEmpty());String target=u.uid(),summary="";
        if(Set.of("freeze","unfreeze","grant","revoke").contains(op)){
            allow(u.role().equals("system"));target=field(r,"user",32);allow(!target.equals(u.uid()));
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
        }else if(op.equals("logout")){SessionRegistry.from(r).revoke(u.session());change(c,"DELETE FROM login_sessions WHERE digest=?",u.session());}
        else if(op.equals("logoutAll"))change(c,"DELETE FROM login_sessions WHERE uid=?",u.uid());
        else if(op.equals("logoutOthers")){
            allow(u.scope().isEmpty() && !u.session().isBlank());
            var pw=rows(c,"SELECT pw FROM identities WHERE uid=? AND status='active' FOR UPDATE",u.uid());
            allow(pw.size()==1 && matches(field(r,"current",128),pw.get(0).get("pw").toString()));
            change(c,"DELETE FROM login_sessions WHERE uid=? AND digest<>?",u.uid(),u.session());
        }
        else if(op.equals("password")||op.equals("close")){
            if("close".equals(op))scheduleLock(c);
            var row=rows(c,"SELECT pw FROM identities WHERE uid=? FOR UPDATE",u.uid()).get(0);allow(matches(field(r,"current",128),row.get("pw").toString()));
            change(c,"DELETE FROM campus_time_action WHERE subject_id=?",u.uid());
            if(op.equals("password")){
                String replacement=field(r,"password",128);
                require(replacement.equals(r.getParameter("password").strip()) && replacement.equals(r.getParameter("password")),"密码首尾不能有空格");
                require(!replacement.equals(field(r,"current",128)),"新密码不能与当前密码相同");
                change(c,"UPDATE identities SET pw=? WHERE uid=?",hash(replacement),u.uid());
            }
            else {
                require(u.role().equals("student"),"管理账号须先完成交接");scheduleLock(c);
                for(var t:rows(c,"SELECT event_id FROM tickets WHERE student=? AND state<>'in' ORDER BY event_id",u.uid())){
                    int id=(int)number(t,"event_id");var e=event(c,id);releaseMembership(c,id,u.uid(),true);change(c,"DELETE FROM tickets WHERE event_id=? AND student=?",id,u.uid());fill(c,e);change(c,"INSERT INTO outbox(event_id,action) VALUES(?,'account_closed')",id);
                }
                String alias="anon-"+UUID.randomUUID().toString().replace("-","").substring(0,24);
                StudyHelp.erase(c,u.uid());
                for(String table:List.of("assistant_todo","assistant_preference","assistant_alert")){
                    if(hasTable(c,table))change(c,"DELETE FROM "+table+" WHERE owner_uid=?",u.uid());
                }
                eraseAiData(c,r,u);
                change(c,"DELETE FROM attendance_challenge WHERE issuer=?",u.uid());
                change(c,"UPDATE attendance_receipt SET student=? WHERE student=?",alias,u.uid());
                change(c,"UPDATE attendance_correction SET student=? WHERE student=?",alias,u.uid());
                change(c,"UPDATE tickets SET student=? WHERE student=?",alias,u.uid());
                change(c,"UPDATE notices SET student=? WHERE student=?",alias,u.uid());
                change(c,"UPDATE change_receipts SET student=? WHERE student=?",alias,u.uid());
                change(c,"UPDATE round_member SET uid=? WHERE uid=?",alias,u.uid());
                change(c,"UPDATE audit_log SET actor=? WHERE actor=?",alias,u.uid());
                change(c,"INSERT INTO graph_forget(uid) SELECT ? WHERE NOT EXISTS(SELECT 1 FROM graph_forget WHERE uid=?)",u.uid(),u.uid());
                change(c,"DELETE FROM account_picture WHERE uid=?",u.uid());
                change(c,"UPDATE identities SET status='closed',display_name='已注销',personalized=0,recovery='',pw='' WHERE uid=?",u.uid());change(c,"DELETE FROM role_grants WHERE uid=?",u.uid());
            }
            change(c,"DELETE FROM login_sessions WHERE uid=?",u.uid());
        }else if(op.equals("profile"))return PersonalCard.save(c,r,u);
        else throw new IllegalArgumentException("未知操作");
        audit(c,r,u,op,target,"ok",summary);return Map.of("ok",true);
    }
}
