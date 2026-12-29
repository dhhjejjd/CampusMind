package campus;

import static org.junit.jupiter.api.Assertions.*;

import campus.community.Demand;
import campus.study.PeerStudy;
import campus.venue.RoundController;
import campus.web.CampusController;
import campus.web.EventController;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;
import org.springframework.http.server.PathContainer;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.mvc.method.RequestMappingInfo;
import org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping;

/** Runs in both the development tree and the JSP-free source export. */
class AndroidRoutesTest {
    private static final Map<String, String> CALLS = Map.of(
        "GET", "auth/me state board student-chat agent/chat/stream todo study-help peer-study personal-plan rounds knowledge",
        "POST", "auth/login auth/register auth/refresh auth/logout attendance/status attendance/issue attendance/verify "
            + "join confirm cancel ack student-chat agent/chat/stream study-help demand study-lab peer-study personal-plan rounds");
    private static final String DOCUMENT = "/api/knowledge/personal/11111111-1111-4111-8111-111111111111";

    /** Spring composes type/method mappings and resolves aliases, path variables and verbs. */
    private static final class Routes extends RequestMappingHandlerMapping {
        final Map<Method, RequestMappingInfo> mappings = new HashMap<>();

        Routes() {
            for (var type : List.of(CampusController.class, EventController.class, BookingController.class,
                    StudyHelp.class, PeerStudy.class, StudyLab.class, Demand.class, AiController.class,
                    RoundController.class)) {
                assertTrue(type.isAnnotationPresent(RestController.class), type.getName());
                for (var method : type.getDeclaredMethods()) {
                    var info = getMappingForMethod(method, type);
                    if (info != null) mappings.put(method, info);
                }
            }
        }

        List<Method> matches(String verb, String path) {
            var matches = new ArrayList<Method>();
            mappings.forEach((method, info) -> {
                var verbs = info.getMethodsCondition().getMethods();
                if (!verbs.isEmpty() && !verbs.contains(RequestMethod.valueOf(verb))) return;
                var patterns = info.getPathPatternsCondition().getPatterns();
                if (patterns.stream().anyMatch(p -> p.matches(PathContainer.parsePath(path)))) matches.add(method);
            });
            return matches;
        }

        Method resolve(String verb, String path) {
            var matches = matches(verb, path);
            assertEquals(1, matches.size(), verb + " " + path + " -> " + matches);
            return matches.get(0);
        }
    }

    @Test void mobilePathsMatchSpringHandlers() throws Exception {
        var routes = new Routes();
        var aliases = Set.of("student-chat", "todo", "study-help", "demand", "peer-study", "study-lab", "personal-plan");
        var expected = new TreeSet<String>();
        CALLS.forEach((verb, paths) -> {
            for (var suffix : paths.split(" ")) {
                expected.add("/api/" + suffix);
                var handler = routes.resolve(verb, "/api/" + suffix);
                if (aliases.contains(suffix)) assertEquals(handler, routes.resolve(verb, "/compat/" + suffix));
            }
        });
        routes.resolve("GET", DOCUMENT + "/preview");
        routes.resolve("PUT", DOCUMENT);
        routes.resolve("DELETE", DOCUMENT);
        assertEquals("methodNotAllowed", routes.resolve("GET", "/api/demand").getName());
        assertTrue(routes.matches("POST", "/api/missing").isEmpty());

        var actual = new TreeSet<String>();
        var literal = Pattern.compile("\"(/(?:api|compat)/[^\"?]+)");
        try (var files = Files.list(Path.of("android/src"))) {
            for (var path : files.filter(p -> p.toString().endsWith(".java")).toList()) {
                var source = Files.readString(path);
                assertFalse(source.contains(".jsp"), path.toString());
                // Only transport timeout prefixes are not actual endpoints.
                var matcher = literal.matcher(source.replace("path.startsWith(\"/api/attendance/\")", "")
                        .replace("path.startsWith(\"/api/ai/\")", ""));
                while (matcher.find()) {
                    actual.add(matcher.group(1));
                }
            }
        }
        assertEquals(expected, actual, "review every new mobile endpoint and verb");
    }

    @Test void webClientsUseCanonicalRestRoutesWithoutJspForwarders() throws Exception {
        Path webapp = Path.of("src/main/webapp");
        try (var files = Files.list(webapp)) {
            assertFalse(files.anyMatch(path -> path.toString().endsWith(".jsp")));
        }
        var roots = List.of(Path.of("ui/src"), Path.of("src/main/webapp/assets"));
        for (var root : roots) {
            try (var files = Files.walk(root)) {
                for (var path : files.filter(Files::isRegularFile)
                        .filter(item -> item.toString().matches(".*\\.(?:ts|vue|js|css|html)$")).toList()) {
                    assertFalse(Files.readString(path).contains(".jsp"), path.toString());
                }
            }
        }
        assertFalse(Files.readString(webapp.resolve("room-screen.html")).contains(".jsp"));
        String security = Files.readString(Path.of("src/main/java/campus/CampusSecurity.java"));
        String metrics = Files.readString(Path.of("src/main/java/campus/infra/RequestMetrics.java"));
        String resume = Files.readString(Path.of("src/main/java/campus/community/StudentResume.java"));
        assertFalse(security.contains(".jsp"));
        assertFalse(metrics.contains(".jsp"));
        assertTrue(resume.contains("\"/compat/student-resume\""));
    }
}
