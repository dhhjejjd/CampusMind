package campus;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertTrue;

class CampusSecurityPolicyTest {
    @Test void securityConfigFailsClosedOutsideExplicitPublicShell() throws Exception {
        String source = Files.readString(Path.of("src/main/java/campus/CampusSecurity.java"), StandardCharsets.UTF_8);
        assertTrue(source.contains("/ui-dist/**"));
        assertTrue(source.contains("/assets/**"));
        assertTrue(source.contains("\"/screen\""));
        assertTrue(source.contains(".requestMatchers(HttpMethod.GET,\"/actuator/health\").permitAll()"));
        assertTrue(source.contains(".anyRequest().authenticated()"));
        assertTrue(!source.contains(".anyRequest().permitAll()"));
    }
}
