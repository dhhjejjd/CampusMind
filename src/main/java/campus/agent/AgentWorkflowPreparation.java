package campus.agent;

import campus.access.Identity;
import campus.agent.AgentWorkflowService.Unavailable;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Future;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** Completes policy checks and optional retrieval before the service opens a transaction. */
final class AgentWorkflowPreparation {
    private final AgentWorkflowAiClient ai;

    AgentWorkflowPreparation(AgentWorkflowAiClient ai) {
        this.ai = ai;
    }

    private static final long PREPARE_TIMEOUT_MS = 5_000L;
    private static final ThreadFactory AGENT_THREAD_FACTORY = runnable -> {
        var thread = new Thread(runnable, "campus-agent-prepare");
        thread.setDaemon(true);
        return thread;
    };
    /** Separate bounded pools avoid nested composite tasks waiting on their own I/O queue. */
    private static final ThreadPoolExecutor PREPARE_IO = new ThreadPoolExecutor(
        6, 6, 30, TimeUnit.SECONDS, new ArrayBlockingQueue<>(12), AGENT_THREAD_FACTORY,
        new ThreadPoolExecutor.CallerRunsPolicy());
    private static final ThreadPoolExecutor COMPOSITE_PREPARE = new ThreadPoolExecutor(
        3, 3, 30, TimeUnit.SECONDS, new ArrayBlockingQueue<>(6), AGENT_THREAD_FACTORY,
        new ThreadPoolExecutor.CallerRunsPolicy());

    record Prepared(JsonNode body, AgentWorkflowAiClient.Enrichment evidence,
                            AgentWorkflowAiClient.PolicyGuard policyGuard) {}

    Prepared prepare(Identity.User user, JsonNode body, HttpServletRequest request, boolean localOnly) {
        var validated = AgentWorkflowPolicy.plan(body, System.currentTimeMillis() / 1000, Map.of());
        Future<AgentWorkflowAiClient.Enrichment> evidenceTask = PREPARE_IO.submit(() ->
            localOnly || Set.of("todo", "repair").contains(validated.kind())
                ? new AgentWorkflowAiClient.Enrichment(AgentWorkflowAiClient.FALLBACK, List.of())
                : ai.enrich(user, body, validated, request));
        // Policy guard is independent of private-document enrichment and is always attached,
        // including OCR previews. The client returns an explicit unavailable/no_match status.
        Future<AgentWorkflowAiClient.PolicyGuard> guardTask = PREPARE_IO.submit(() -> ai.policyGuard(validated));
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(PREPARE_TIMEOUT_MS);
        var evidence = await(evidenceTask, new AgentWorkflowAiClient.Enrichment(
            AgentWorkflowAiClient.FALLBACK, List.of()), deadline);
        var guard = await(guardTask, AgentWorkflowAiClient.PolicyGuard.unavailable(), deadline);
        return new Prepared(body, evidence, guard);
    }

    List<Prepared> prepareComposite(Identity.User user,
                                            List<AgentWorkflowAiClient.ParsedUtterance> actions,
                                            HttpServletRequest request, boolean localOnly) {
        var tasks = new ArrayList<Future<Prepared>>(actions.size());
        for (var action : actions) {
            tasks.add(COMPOSITE_PREPARE.submit(() -> prepare(user, action.candidate(), request, localOnly)));
        }
        long deadline = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(PREPARE_TIMEOUT_MS);
        var prepared = new ArrayList<Prepared>(actions.size());
        // Futures are collected in source order even though their network calls run concurrently.
        for (var task : tasks) {
            prepared.add(await(task, null, deadline));
        }
        return prepared;
    }

    private static <T> T await(Future<T> task, T fallback, long deadline) {
        long remaining = deadline - System.nanoTime();
        if (remaining <= 0) {
            task.cancel(true);
            if (fallback != null) return fallback;
            throw new Unavailable("工作流准备超时，请稍后重试");
        }
        try {
            return task.get(remaining, TimeUnit.NANOSECONDS);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
            task.cancel(true);
            if (fallback != null) return fallback;
            throw new Unavailable("工作流准备被中断，请稍后重试");
        } catch (TimeoutException | ExecutionException failure) {
            task.cancel(true);
            if (fallback != null) return fallback;
            if (failure instanceof ExecutionException execution
                && execution.getCause() instanceof RuntimeException runtime) throw runtime;
            throw new Unavailable("工作流准备暂不可用，请稍后重试");
        }
    }
}
