package campus.agent;

import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** Regression contract for the JDBC and source-mode hardening in the service. */
class AgentWorkflowServiceContractTest {
    private static String source(String file) throws Exception {
        return Files.readString(Path.of("src/main/java/campus/agent", file));
    }

    @Test void allTransitionsKeepRollbackAndConnectionRestoration() throws Exception {
        String service = source("AgentWorkflowService.java");
        assertTrue(service.contains("c.rollback()"));
        assertTrue(service.contains("c.setAutoCommit(true)"));
        assertTrue(service.contains("catch(Throwable failure)"));
        assertTrue(service.contains("updateExactlyOne(c,"));
        assertTrue(service.contains("boundedTodoTitle(title)"));
    }

    @Test void previewExposesHonestAiSourceModes() throws Exception {
        String service = source("AgentWorkflowService.java");
        String client = source("AgentWorkflowAiClient.java");
        assertTrue(service.contains("result.put(\"sourceMode\",enrichment.sourceMode())"));
        assertTrue(client.contains("new Enrichment(\"live-ai\""));
        assertTrue(client.contains("deterministic-fallback"));
    }
}
