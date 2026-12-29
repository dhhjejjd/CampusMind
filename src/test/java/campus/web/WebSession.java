package campus.web;

import campus.access.Identity;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import com.baomidou.dynamic.datasource.DynamicRoutingDataSource;
import com.fasterxml.jackson.databind.JsonNode;
import java.io.IOException;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.springframework.core.io.FileSystemResourceLoader;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.mock.web.MockServletContext;
import org.springframework.web.context.WebApplicationContext;
import org.springframework.web.context.support.GenericWebApplicationContext;

abstract class WebSession extends WebDatabase {
    private final MockServletContext servlet =
        new MockServletContext("src/main/webapp", new FileSystemResourceLoader());
    private final Map<String, String> sessions = new HashMap<>();
    final GenericWebApplicationContext application = new GenericWebApplicationContext(servlet);
    MockHttpServletRequest request;
    MockHttpServletResponse response;
    Jdbc jdbc;

    @BeforeEach
    void setUpWebSession() throws Exception {
        tables("identities login_sessions role_grants auth_audit audit_log attendance_rule entry_history "
            + "project_member project_team venue_changes change_receipts move_answers move_previews campus_time_action");
        for (var user : List.of(HOST, ADMIN, ALICE, BOB, BOOKED, WAITING)) {
            String token = Identity.secret();
            sessions.put(user.uid(), token);
            db.update("""
                INSERT INTO identities(uid,pw,recovery,base_role,display_name,status)
                VALUES(?,'_','_',?,?,'active')
                """, user.uid(), user.role(), "示范" + user.uid());
            db.update("INSERT INTO login_sessions VALUES(?,?,?)", Identity.sha(token), user.uid(), now + 600);
        }
        var pools = new DynamicRoutingDataSource(List.of());
        pools.addDataSource("primary", source);
        pools.addDataSource("slave", source);
        jdbc = new Jdbc(pools);
        application.getBeanFactory().registerSingleton("jdbc", jdbc);
        application.refresh();
        servlet.setAttribute(WebApplicationContext.ROOT_WEB_APPLICATION_CONTEXT_ATTRIBUTE, application);
    }

    void start(Identity.User user, String method, String path, String... params) throws Exception {
        Identity.active.remove();
        request = new MockHttpServletRequest(servlet, method, path);
        response = new MockHttpServletResponse();
        request.setAttribute("trace", "sample-web-request");
        if (user != null) request.addHeader("Authorization", "Bearer " + sessions.get(user.uid()));
        for (int i = 0; i < params.length; i += 2) request.addParameter(params[i], params[i + 1]);
    }

    JsonNode body() throws IOException {
        return HttpSupport.json.readTree(response.getContentAsByteArray());
    }

    @AfterEach
    void closeWebSession() {
        application.close();
    }
}
