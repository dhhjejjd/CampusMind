package campus.community;

import campus.access.Identity;
import campus.infra.HttpSupport;
import jakarta.servlet.http.Cookie;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import static org.junit.jupiter.api.Assertions.*;

class StudentPrivacyTest extends CommunityFixture {
    private final Endpoint plan = PersonalPlan::serve;

    private MockHttpServletResponse resume(String method, String user, String nonce, Cookie cookie, int status)
            throws Exception {
        var req = request(user, method);
        req.setSecure(true);
        req.setContextPath("/campus");
        if (nonce != null) req.addHeader("X-Campus-Tab", nonce);
        if (cookie != null) req.setCookies(cookie);
        var res = new MockHttpServletResponse();
        StudentResume.serve(req, res);
        assertEquals(status, res.getStatus());
        assertTrue(res.getHeader("Cache-Control").contains("no-store"));
        if (status == 403) {
            assertEquals(0, res.getContentAsByteArray().length);
            assertEquals(0, res.getCookies().length);
        }
        return res;
    }

    @Test
    void resumeRequiresSameTabCookieAndUnexpiredStudentSession() throws Exception {
        var nonce = id();
        resume("GET", "learner", nonce, null, 403);
        resume("POST", "learner", null, null, 403);
        resume("POST", "learner", "bad-tab", null, 403);
        resume("POST", "host", nonce, null, 403);
        resume("POST", null, nonce, null, 403);
        var registration = resume("POST", "learner", nonce, null, 200);
        assertEquals(1, registration.getCookies().length);
        var cookie = registration.getCookies()[0];
        assertTrue(cookie.isHttpOnly());
        assertTrue(cookie.getSecure());
        assertEquals("Strict", cookie.getAttribute("SameSite"));
        assertEquals("/campus/compat/student-resume", cookie.getPath());
        assertEquals(-1, cookie.getMaxAge());
        assertFalse(registration.getContentAsString().contains(cookie.getValue()));
        resume("POST", null, id(), cookie, 403);
        var restored = resume("POST", null, nonce, cookie, 200);
        var body = HttpSupport.json.readTree(restored.getContentAsByteArray());
        assertEquals("learner", body.get("user").textValue());
        assertEquals("student", body.get("role").textValue());
        assertEquals(cookie.getValue(), body.get("token").textValue());
        update("UPDATE login_sessions SET expires=? WHERE uid='learner'", now - 1);
        resume("POST", null, nonce, cookie, 403);
    }

    @Test
    void partialPlanSyncCannotClearOrOverwriteAnotherOwnersLockedStops() throws Exception {
        update(PersonalPlan.DDL);
        int one = event("lecture", now + 3600, now + 4500);
        int two = event("tour", now + 7200, now + 9000);
        var mine = get(plan, "learner");
        assertTrue(mine.get("saved").isEmpty());
        assertEquals(0, mine.get("revision").intValue());
        call(plan, 403, request("host", "GET"));
        call(plan, 409, request("other", "GET", "expectedOwner", "learner"));
        var saved = call(plan, 200, request("learner", "POST", "expectedOwner", "learner", "revision", 0,
                "ids", one + "," + two, "versions", "1,1", "gap", 20, "lockedIds", two, "avoidSteps", 1));
        assertEquals(1, saved.get("revision").intValue());
        assertEquals(two, saved.at("/lockedIds/0").intValue());
        assertTrue(saved.get("avoidSteps").booleanValue());
        assertTrue(get(plan, "other").get("saved").isEmpty());
        call(plan, 409, request("learner", "POST", "revision", 0, "ids", ""));
        call(plan, 400, request("learner", "POST", "revision", 1));
        call(plan, 400, request("learner", "POST", "revision", 1, "ids", one, "ids", two));
        update("UPDATE events SET revision=2, title='new tour' WHERE id=?", two);
        call(plan, 409, request("learner", "POST", "revision", 1, "ids", two, "versions", 1));
        assertEquals(saved, get(plan, "learner"));
        update("UPDATE identities SET eligible=0 WHERE uid='learner'");
        call(plan, 400, request("learner", "POST", "revision", 1, "ids", two, "versions", 2));
        var kept = call(plan, 200, request("learner", "POST", "revision", 1, "ids", two, "versions", 1,
                "preserve", 1));
        assertEquals("tour", kept.at("/saved/0/title").asText());
        assertEquals(20, kept.get("gap").intValue());
        assertEquals(two, kept.at("/lockedIds/0").intValue());
        var empty = call(plan, 200, request("learner", "POST", "revision", 2, "ids", "", "preserve", 1, "versions", ""));
        assertTrue(empty.get("saved").isEmpty());
        assertTrue(empty.get("lockedIds").isEmpty());
        assertEquals(3L, scalar("SELECT COUNT(*) FROM auth_audit WHERE action='plan.save'"));
        assertEquals(0L, scalar("SELECT COUNT(*) FROM tickets"));
    }

    private String jpeg(int width) throws Exception {
        var output = new ByteArrayOutputStream();
        assertTrue(ImageIO.write(new BufferedImage(width, 224, BufferedImage.TYPE_INT_RGB), "jpeg", output));
        output.write("untrusted-trailer".getBytes(StandardCharsets.US_ASCII));
        return Base64.getEncoder().encodeToString(output.toByteArray());
    }

    private MockHttpServletRequest edit(String account, int revision, String operation, String display) {
        return request("learner", "POST", "account", account, "revision", revision, "picture", operation,
                "display", display);
    }

    @Test
    void avatarIsReencodedAndStaleOrDelegatedUpdatesCannotReplaceIt() throws Exception {
        update("CREATE TABLE account_picture(uid VARCHAR PRIMARY KEY, photo TEXT NOT NULL, revision INT NOT NULL)");
        var save = edit("learner", 0, "replace", "alias");
        var user = Identity.identify(observer, save);
        save.addParameter("avatar", jpeg(224));
        String wrongSize = jpeg(223);
        assertThrows(IllegalArgumentException.class, () -> PersonalCard.clean(wrongSize));
        assertThrows(IllegalArgumentException.class, () -> PersonalCard.clean("invalid"));
        assertThrows(SecurityException.class, () -> PersonalCard.save(observer, edit("other", 0, "remove", "alias"), user));
        assertThrows(IllegalArgumentException.class,
                () -> PersonalCard.save(observer, edit("learner", 0, "keep", "a\nb"), user));
        PersonalCard.save(observer, save, user);
        var profile = PersonalCard.read(observer, "learner");
        assertEquals(1, profile.get("revision"));
        assertEquals("alias", profile.get("name"));
        var avatar = Base64.getDecoder().decode((String)profile.get("avatar"));
        assertTrue(avatar.length > 0);
        assertFalse(new String(avatar, StandardCharsets.ISO_8859_1).contains("untrusted-trailer"));
        assertEquals("", PersonalCard.read(observer, "other").get("avatar"));
        assertThrows(PersonalCard.Stale.class,
                () -> PersonalCard.save(observer, edit("learner", 0, "remove", "stale"), user));
        var delegated = edit("learner", 1, "remove", "alias");
        delegated.addHeader("X-Campus-Grant", "test");
        assertThrows(SecurityException.class, () -> PersonalCard.save(observer, delegated, user));
        assertEquals(profile, PersonalCard.read(observer, "learner"));
        PersonalCard.save(observer, edit("learner", 1, "keep", "new alias"), user);
        assertEquals(profile.get("avatar"), PersonalCard.read(observer, "learner").get("avatar"));
        PersonalCard.save(observer, edit("learner", 2, "remove", "new alias"), user);
        var cleared = PersonalCard.read(observer, "learner");
        assertEquals("", cleared.get("avatar"));
        assertEquals(3, cleared.get("revision"));
        assertEquals(3L, scalar("SELECT COUNT(*) FROM auth_audit WHERE action='profile'"));
    }
}
