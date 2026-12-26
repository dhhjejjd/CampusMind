package campus.access;

import campus.infra.CampusTokens;
import campus.infra.SessionRegistry;
import jakarta.servlet.http.*;
import java.security.*;
import java.sql.*;
import java.util.*;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import static campus.infra.HttpSupport.allow;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.query;
import static campus.infra.Jdbc.rows;
import static campus.infra.Jdbc.scheduleLock;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.require;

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
        allow(header.startsWith("Bearer "));String bearer=header.substring(7);String subject=CampusTokens.verifiedSubject(r,bearer);String digest=sha(bearer);
        var found=rows(c,"SELECT i.uid,i.base_role FROM login_sessions s JOIN identities i ON i.uid=s.uid WHERE s.digest=? AND s.expires>? AND i.status='active'",digest,now());
        allow(!found.isEmpty());var row=found.get(0);String uid=row.get("uid").toString(),role=row.get("base_role").toString();
        allow(subject==null || (subject.equals(uid) && SessionRegistry.from(r).matches(digest,uid)));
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
}
