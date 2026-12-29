package campus;

import static org.junit.jupiter.api.Assertions.*;

import campus.access.Identity;
import campus.community.PersonalCard;
import org.junit.jupiter.api.Test;

class BookingAccountActionsTest extends BookingFixture {
    @Test
    void invitationAndResetTokensAreScopedSingleUseAndRecoveryInvalidatesSessions() throws Exception {
        addAccount("operator","system");
        String uid = "newstudent";
        String initialPassword = Identity.secret();
        assertThrows(SecurityException.class, () -> post("admin","auth/issueInvite","user",uid));
        String invite = post("operator","auth/issueInvite","user",uid).path("code").asText();
        assertThrows(IllegalArgumentException.class,
                () -> post("","auth/register","user",uid,"password",initialPassword,"invite",Identity.secret()));
        assertEquals(0,count("identities WHERE uid=?",uid));
        assertEquals(1,count("campus_time_action WHERE kind='invite' AND subject_id=?",uid));
        String recovery = post("","auth/register","user",uid,"password",initialPassword,"invite",invite)
                .path("recovery").asText();
        assertEquals(0,count("campus_time_action WHERE subject_id=?",uid));
        assertEquals(1,count("identities WHERE uid=? AND base_role='student' AND recovery=?",
                uid,Identity.sha(recovery)));
        assertThrows(IllegalArgumentException.class,
                () -> post("","auth/register","user",uid,"password",initialPassword,"invite",invite));
        sql.update("INSERT INTO login_sessions VALUES(?,?,?)",Identity.sha(Identity.secret()),uid,time+300);
        String reset = post("operator","auth/issueReset","user",uid).path("code").asText();
        String replacement = Identity.secret();
        var changed = post("","auth/recover","user",uid,"password",replacement,"reset",reset);
        assertNotEquals(recovery,changed.path("recovery").asText());
        assertTrue(Identity.matches(replacement,value("pw FROM identities WHERE uid=?",uid)));
        assertEquals(0,count("login_sessions WHERE uid=?",uid));
        assertThrows(IllegalArgumentException.class,
                () -> post("","auth/recover","user",uid,"password",initialPassword,"reset",reset));
        assertThrows(SecurityException.class,
                () -> post("","auth/recover","user",uid,"password",initialPassword,"recovery",recovery));
        var entries = authRead("operator","audit","action","recover");
        assertEquals(1,entries.size());
        assertEquals(uid,entries.get(0).path("actor").asText());
        for (String secret : new String[]{invite,initialPassword,recovery,reset,replacement}) {
            assertFalse(authRead("operator","audit").toString().contains(secret));
        }
    }

    @Test
    void delegatedRoleRequiresValidScopeAndChangesRevokeExistingSessions() throws Exception {
        addAccount("operator","system");
        assertThrows(SecurityException.class, () -> post("admin","auth/grant","user","a",
                "role","gate","scope",1,"expires",time+300));
        assertThrows(IllegalArgumentException.class, () -> post("operator","auth/grant","user","a",
                "role","gate","scope",99,"expires",time+300));
        assertThrows(IllegalArgumentException.class, () -> post("operator","auth/grant","user","a",
                "role","admin","scope",1,"expires",time+300));
        assertEquals(1,count("login_sessions WHERE uid='a'"));
        String digest = value("digest FROM login_sessions WHERE uid='a'");
        post("operator","auth/grant","user","a","role","gate","scope",1,"expires",time+300);
        assertThrows(SecurityException.class, () -> authRead("a","me"));
        var grants = authRead("operator","grants","user","a");
        assertEquals(1,grants.size());
        String gid = grants.at("/0/gid").asText();
        assertEquals("1",grants.at("/0/scope_id").asText());
        sql.update("INSERT INTO login_sessions VALUES(?,'a',?)",digest,time+300);
        var req = request("a","GET","/api/state");
        req.addHeader("X-Campus-Grant",gid);
        var delegated = Identity.identify(connection,req);
        assertEquals("gate",delegated.role());
        assertEquals("1",delegated.scope());
        post("operator","auth/revoke","user","a","grant",gid);
        assertEquals(0,count("role_grants WHERE uid='a'"));
        assertEquals(0,count("login_sessions WHERE uid='a'"));
        var other = request("b","GET","/api/state");
        other.addHeader("X-Campus-Grant",gid);
        assertThrows(SecurityException.class, () -> Identity.identify(connection,other));
    }

    @Test
    void profileUpdateRejectsForeignAccountStaleRevisionAndInvisibleCharacters() throws Exception {
        assertThrows(SecurityException.class, () -> authRead("a","card","account","b"));
        assertThrows(SecurityException.class, () -> post("a","auth/profile","account","b",
                "display","匿名","picture","remove","revision",0));
        assertThrows(IllegalArgumentException.class, () -> post("a","auth/profile","account","a",
                "display","匿名\u200B昵称","picture","keep","revision",0));
        var result = post("a","auth/profile","account","a","display","昵称","picture","keep","revision",0);
        assertEquals(1,result.path("revision").asInt());
        assertThrows(PersonalCard.Stale.class, () -> post("a","auth/profile","account","a",
                "display","过期修改","picture","remove","revision",0));
        assertEquals("昵称",authRead("a","card","account","a").path("name").asText());
        assertEquals(1,count("auth_audit WHERE action='profile' AND actor='a'"));
        post("a","auth/logoutAll");
        assertThrows(SecurityException.class, () -> authRead("a","me"));
        assertEquals("b",authRead("b","me").path("user").asText());
    }
}
