package campus.web;

import campus.Api;
import campus.Identity;
import campus.User;
import campus.Workflow;
import campus.infra.CampusTokens;
import campus.infra.SessionRegistry;
import static campus.Api.*;
import static campus.Workflow.*;

import com.webauthn4j.WebAuthnManager;
import com.webauthn4j.authenticator.AuthenticatorImpl;
import com.webauthn4j.data.*;
import com.webauthn4j.data.client.Origin;
import com.webauthn4j.data.client.challenge.DefaultChallenge;
import com.webauthn4j.server.ServerProperty;
import org.springframework.web.bind.annotation.*;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import jakarta.servlet.http.*;
import java.util.*;
import java.net.URI;
import java.sql.Connection;

@RestController
@RequestMapping("/api/passkeys")
public class PasskeyController {
    private final WebAuthnManager verifier=WebAuthnManager.createNonStrictWebAuthnManager();
    private static void require(boolean value){if(!value)throw new SecurityException();}
    private static String origin(HttpServletRequest r){
        String value=r.getHeader("Origin");
        String local="http://"+(r.getHeader("Host") == null ? r.getServerName()+":"+r.getLocalPort() : r.getHeader("Host"));
        require(value!=null && ((Api.LOCAL && value.equals(System.getenv().getOrDefault("CAMPUS_LOCAL_ORIGIN",local)))
            || (value.startsWith("https://") && value.equals(System.getenv("CAMPUS_PASSKEY_ORIGIN")))));
        return value;
    }
    private static void schema(Connection c)throws Exception{
        if(!Api.LOCAL)return;
        try(var st=c.createStatement()){
            st.execute("CREATE TABLE IF NOT EXISTS campus_devices(uid VARCHAR(64) NOT NULL,kid CHAR(64) PRIMARY KEY,handle VARCHAR(64),reg TEXT,serial_no BIGINT,epoch CHAR(64),label VARCHAR(64),created_at BIGINT,last_used BIGINT)");
            st.execute("CREATE TABLE IF NOT EXISTS campus_keys(uid VARCHAR(64) PRIMARY KEY,kid CHAR(64) UNIQUE,handle VARCHAR(64),reg TEXT,serial_no BIGINT,epoch CHAR(64))");
            st.execute("CREATE TABLE IF NOT EXISTS campus_challenges(id CHAR(64) PRIMARY KEY,owner_id VARCHAR(64),site VARCHAR(255),expires BIGINT)");
        }
    }
    private static String owner(Identity.User u){
        require(u!=null&&!u.uid().isEmpty());return u.uid();
    }
    @PostMapping("/{op:start|bind|remove|finish|assertion|status|others}")
    public Map<String,Object> handle(@PathVariable("op") String op,@RequestBody Map<String,String> input,
        @AuthenticationPrincipal Identity.User user,HttpServletRequest r,HttpServletResponse response)throws Exception{
        String site=origin(r),rp=URI.create(site).getHost();
        response.setHeader("Cache-Control","no-store");
        boolean login=op.equals("start")||op.equals("assertion");
        String uid=login?"":owner(user);
        try(var c=Api.db("primary")){
            schema(c);
            long now=Workflow.now();
            c.setAutoCommit(false);
            if(!login){
                require(user.scope().isEmpty());
                var person=Api.rows(c,"SELECT pw FROM identities WHERE uid=? AND status='active' FOR UPDATE",uid);
                require(person.size()==1);
                String epoch=Identity.sha(person.get(0).get("pw").toString());
                if(op.equals("status")){
                    var devices=Api.rows(c,"SELECT kid,label,created_at,last_used FROM campus_devices WHERE uid=? AND epoch=? ORDER BY created_at DESC",uid,epoch);
                    var all=new ArrayList<>(devices);
                    all.addAll(Api.rows(c,"SELECT kid,'原有设备' AS label FROM campus_keys WHERE uid=? AND epoch=?",uid,epoch));
                    int sessions=Api.rows(c,"SELECT digest FROM login_sessions WHERE uid=? AND expires>? AND digest<>?",uid,now,user.session()).size();
                    c.commit();return Map.of("enabled",!all.isEmpty(),"devices",all,"others",sessions);
                }
            }
            Identity.limit(c,"pkey:"+r.getRemoteAddr());
            Api.change(c,"DELETE FROM campus_challenges WHERE expires<=?",now);
            if(op.equals("start")||op.equals("bind")){
                String value=Identity.secret();
                Api.change(c,"INSERT INTO campus_challenges VALUES(?,?,?,?)",Identity.sha(value),uid,site,now+90);
                c.commit();return Map.of("challenge",value,"rp",rp);
            }
            String challenge=input.get("challenge");
            if(!Set.of("remove","others").contains(op)){
                require(challenge!=null&&challenge.matches("[A-Za-z0-9_-]{43}"));
                try(var q=Api.query(c,"DELETE FROM campus_challenges WHERE id=? AND owner_id=? AND site=? AND expires>?",Identity.sha(challenge),uid,site,now)){
                    require(q.executeUpdate()==1);
                }
            }
            c.commit();
            String raw=input.getOrDefault("credential","");
            require(raw.length()<32000);
            var prop=new ServerProperty(new Origin(site),rp,new DefaultChallenge(Base64.getUrlDecoder().decode(challenge==null?"":challenge)),null);
            AuthenticationData assertion=null;
            String kid="";
            if(login){
                assertion=verifier.parseAuthenticationResponseJSON(raw);
                kid=Identity.sha(Base64.getUrlEncoder().withoutPadding().encodeToString(assertion.getCredentialId()));
                var keys=Api.rows(c,"SELECT uid FROM campus_keys WHERE kid=? UNION ALL SELECT uid FROM campus_devices WHERE kid=?",kid,kid);
                require(keys.size()==1);uid=keys.get(0).get("uid").toString();
            }
            var rows=Api.rows(c,"SELECT pw,base_role FROM identities WHERE uid=? AND status='active' FOR UPDATE",uid);
            require(rows.size()==1);
            String pw=rows.get(0).get("pw").toString(),epoch=Identity.sha(pw);
            if(!login){
                require(Identity.matches(input.getOrDefault("password",""),pw));
                if(op.equals("others")){
                    var sessions=Api.rows(c,"SELECT digest FROM login_sessions WHERE uid=? AND digest<>? FOR UPDATE",uid,user.session());
                    for(var session:sessions)SessionRegistry.revoke(session.get("digest").toString());
                    Api.change(c,"DELETE FROM login_sessions WHERE uid=? AND digest<>?",uid,user.session());
                }
                if(op.equals("remove")){
                    String target=input.get("kid");
                    if(target==null){
                        var found=Api.rows(c,"SELECT kid FROM campus_devices WHERE uid=? AND epoch=? UNION ALL SELECT kid FROM campus_keys WHERE uid=? AND epoch=?",uid,epoch,uid,epoch);
                        require(found.size()==1);target=found.get(0).get("kid").toString();
                    }
                    Api.change(c,"DELETE FROM campus_keys WHERE uid=? AND kid=?",uid,target);
                    Api.change(c,"DELETE FROM campus_devices WHERE uid=? AND kid=?",uid,target);
                }
                if(op.equals("finish")){
                    var registration=verifier.verify(verifier.parseRegistrationResponseJSON(raw),new RegistrationParameters(prop,true,true));
                    var auth=registration.getAttestationObject().getAuthenticatorData();
                    var id=auth.getAttestedCredentialData().getCredentialId();
                    String label=input.getOrDefault("label","设备").strip();
                    require(!label.isEmpty()&&label.length()<=48);
                    require(Api.rows(c,"SELECT kid FROM campus_devices WHERE uid=? AND epoch=?",uid,epoch).size()<10);
                    Api.change(c,"INSERT INTO campus_devices VALUES(?,?,?,?,?,?,?,?,?)",uid,Identity.sha(Base64.getUrlEncoder().withoutPadding().encodeToString(id)),challenge,raw,auth.getSignCount(),epoch,label,now,0);
                }
                Identity.audit(c,r,user,"passkey-"+op,uid,"ok","设备通行密钥");
                c.commit();return Map.of("enabled",op.equals("finish"));
            }
            var keys=Api.rows(c,"SELECT * FROM campus_keys WHERE kid=? AND uid=? AND epoch=? FOR UPDATE",kid,uid,epoch);
            boolean legacy=!keys.isEmpty();
            if(!legacy)keys=Api.rows(c,"SELECT * FROM campus_devices WHERE kid=? AND uid=? AND epoch=? FOR UPDATE",kid,uid,epoch);
            require(keys.size()==1);
            var key=keys.get(0);
            require(Arrays.equals(assertion.getUserHandle(),Base64.getUrlDecoder().decode(key.get("handle").toString())));
            var auth=AuthenticatorImpl.createFromRegistrationData(verifier.parseRegistrationResponseJSON(key.get("reg").toString()));
            auth.setCounter(((Number)key.get("serial_no")).longValue());
            verifier.verify(assertion,new AuthenticationParameters(prop,auth,List.of(assertion.getCredentialId()),true,true));
            if(!legacy)Api.change(c,"UPDATE campus_devices SET serial_no=?,last_used=? WHERE uid=? AND kid=?",assertion.getAuthenticatorData().getSignCount(),now,uid,kid);
            else Api.change(c,"UPDATE campus_keys SET serial_no=? WHERE uid=?",assertion.getAuthenticatorData().getSignCount(),uid);
            String token=CampusTokens.issue(uid),role=rows.get(0).get("base_role").toString();
            SessionRegistry.issue(Identity.sha(token),uid);
            Api.change(c,"INSERT INTO login_sessions VALUES(?,?,?)",Identity.sha(token),uid,Workflow.now()+28800);
            Identity.audit(c,r,new Identity.User(uid,role,uid,"",""),"passkey-login",uid,"ok","通行密钥登录");
            c.commit();return Map.of("token",token);
        }
    }
}
