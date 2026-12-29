package campus.agent;

import campus.infra.HttpSupport;
import java.util.Locale;
import org.junit.jupiter.api.Test;

/**
 * A small, repeatable local timing probe for the workflow hot path. The output
 * is evidence for this isolated H2/JVM probe only and is never a production SLA.
 */
class AgentWorkflowPerformance392Test {
    @Test void printLocalHotPathTiming() throws Exception {
        try (var db = new AgentWorkflowServiceContractTest.WorkflowDb()) {
            var body = HttpSupport.json.createObjectNode().put("kind", "space").put("query", "图书馆")
                .put("startsAt", db.start).put("endsAt", db.end);
            long coldStart = System.nanoTime();
            db.service.preview(db.student, body, db.request);
            long coldNanos = System.nanoTime() - coldStart;
            long warmStart = System.nanoTime();
            for (int i = 0; i < 40; i++) {
                body.put("query", "图书馆" + i);
                db.service.preview(db.student, body, db.request);
            }
            long warmNanos = System.nanoTime() - warmStart;
            double warmAverageMs = warmNanos / 40.0 / 1_000_000.0;
            System.out.printf(Locale.ROOT, "PERF392 coldMs=%.3f warmAvgMs=%.3f samples=40%n",
                coldNanos / 1_000_000.0, warmAverageMs);
        }
    }
}
