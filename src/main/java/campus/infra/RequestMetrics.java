package campus.infra;

import java.util.*;
import java.util.concurrent.atomic.LongAdder;

public final class RequestMetrics {
    private RequestMetrics() {}
    public record Access(long time,String level,String route,long costMs,int status,String traceId){}
    private static final Deque<Access> recent=new ArrayDeque<>();
    private static final LongAdder requests=new LongAdder(),primary=new LongAdder(),replica=new LongAdder(),rateLimitFallback=new LongAdder();
    public static void recordRateLimitFallback(){rateLimitFallback.increment();}
    public static long rateLimitFallbackCount(){return rateLimitFallback.sum();}
    public static synchronized void observe(String path,int status,long ms,String trace,String source){
        requests.increment();if("primary".equals(source))primary.increment();if("replica".equals(source))replica.increment();
        // Only retain route groups. Never collect account names, query strings, prompts or tokens.
        String route=path.startsWith("/api/knowledge/")?"/api/knowledge":path.startsWith("/api/v2/events/")?"/api/v2/events":
            path.matches("/(?:api|compat)/[A-Za-z0-9_-]{1,40}")?path:"/other";
        recent.addFirst(new Access(System.currentTimeMillis(),status>=500?"ERROR":status>=400?"WARN":"INFO",route,ms,status,trace));
        while(recent.size()>250)recent.removeLast();
    }
    public static synchronized Map<String,Object> snapshot() {
        Map<String,Object> m=new LinkedHashMap<>();m.put("node",System.getProperty("campus.node",System.getenv().getOrDefault("HOSTNAME","tomcat")));
        m.put("logs",List.copyOf(recent));
        m.put("requests",requests.sum());m.put("primary",primary.sum());m.put("replica",replica.sum());
        m.put("rateLimitFallback",rateLimitFallback.sum());
        return m;
    }
}
