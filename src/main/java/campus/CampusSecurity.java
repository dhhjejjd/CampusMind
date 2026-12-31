package campus;

import campus.access.Identity;
import campus.access.RequestAudit;
import campus.infra.HttpSupport;
import campus.infra.RequestMetrics;
import campus.infra.RuntimeSettings;
import com.google.common.cache.*;
import com.google.common.net.InetAddresses;
import io.github.bucket4j.*;
import jakarta.servlet.*;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.sql.SQLException;
import java.time.Duration;
import java.util.*;
import org.apache.logging.log4j.*;
import org.redisson.Redisson;
import org.redisson.api.*;
import org.redisson.client.codec.StringCodec;
import org.redisson.config.Config;
import org.springframework.context.annotation.*;
import org.springframework.http.HttpMethod;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.AnonymousAuthenticationFilter;
import org.springframework.web.filter.OncePerRequestFilter;
import static campus.infra.Jdbc.db;

@Configuration
public class CampusSecurity {
    public static String clientIp(HttpServletRequest request){return ApiFilter.clientIp(request);}
    @Bean(destroyMethod="shutdown") @Lazy RedissonClient redisClient(){
        var config=new Config();config.setThreads(2).setNettyThreads(2);
        config.useSingleServer().setAddress(System.getenv().getOrDefault("CAMPUS_REDIS","redis://redis:6379"))
            .setConnectionMinimumIdleSize(1).setConnectionPoolSize(12);
        return Redisson.create(config);
    }
    @Bean SecurityFilterChain security(HttpSecurity http,org.springframework.beans.factory.ObjectProvider<RedissonClient> redis) throws Exception {
        var filter=new ApiFilter(redis);
        return http.csrf(c->c.disable()).formLogin(c->c.disable()).httpBasic(c->c.disable())
            .sessionManagement(c->c.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .authorizeHttpRequests(c->c
                // Only the intentionally public projections and sign-in bootstrap are anonymous.
                // Every other API/compatibility endpoint fails closed below.
                .requestMatchers(HttpMethod.POST,"/api/auth/login","/api/auth/register","/api/auth/recover",
                    "/api/face/login","/api/face/prepare",
                    "/api/passkeys/start","/api/passkeys/assertion").permitAll()
                .requestMatchers(HttpMethod.GET,"/api/maps/config","/api/board","/api/state","/api/detail",
                    "/api/venueDirectory","/compat/room","/compat/room-minutes").permitAll()
                // Tomcat probes read only the status, never actuator details.
                .requestMatchers(HttpMethod.GET,"/actuator/health").permitAll()
                .requestMatchers(r -> "GET".equals(r.getMethod())
                    && (r.getContextPath()+"/live").equals(r.getRequestURI())
                    && "websocket".equalsIgnoreCase(r.getHeader("Upgrade"))).permitAll()
                .requestMatchers("/api/**","/compat/**").authenticated()
                // Only the public shell and its immutable assets are anonymous.
                // New controllers and non-static routes must opt in to auth.
                .requestMatchers("/","/index.html","/classic.html","/display.html","/room-screen.html","/screen",
                    "/ui-dist/**","/assets/**","/vue.js","/echarts.js","/scan.js","/favicon.ico").permitAll()
                .anyRequest().authenticated())
            .exceptionHandling(c->c.authenticationEntryPoint((r,s,e)->ApiFilter.unauthenticated(r,s)))
            .addFilterBefore(filter,AnonymousAuthenticationFilter.class).build();
    }
}
class ApiFilter extends OncePerRequestFilter {
    // Only IP literals, without DNS. Equivalent IPv6 spellings and mapped IPv4 share a rate key.
    private static String canonicalIp(String value) {
        if (value.length() > 45 || value.indexOf('%') >= 0) return null;
        try {
            return InetAddresses.toAddrString(InetAddresses.forString(value));
        } catch (IllegalArgumentException malformed) {
            return null;
        }
    }
    private static final String RATE_LIMIT_LUA=
        "local cap = tonumber(ARGV[1])\n"+
        "local window_ms = tonumber(ARGV[2])\n"+
        "local now_ms = tonumber(ARGV[3])\n"+
        "local cur = redis.call('HMGET', KEYS[1], 't', 'ts')\n"+
        "local tokens = tonumber(cur[1])\n"+
        "local ts = tonumber(cur[2])\n"+
        "if tokens == nil or ts == nil then\n"+
        "  tokens = cap\n"+
        "  ts = now_ms\n"+
        "else\n"+
        "  local elapsed = math.max(0, now_ms - ts)\n"+
        "  tokens = math.min(cap, tokens + (elapsed * cap / window_ms))\n"+
        "  ts = now_ms\n"+
        "end\n"+
        "if tokens < 1.0 then\n"+
        "  redis.call('HMSET', KEYS[1], 't', tokens, 'ts', ts)\n"+
        "  redis.call('PEXPIRE', KEYS[1], window_ms * 2)\n"+
        "  return 0\n"+
        "end\n"+
        "tokens = tokens - 1.0\n"+
        "redis.call('HMSET', KEYS[1], 't', tokens, 'ts', ts)\n"+
        "redis.call('PEXPIRE', KEYS[1], window_ms * 2)\n"+
        "return 1";
    private final org.springframework.beans.factory.ObjectProvider<RedissonClient> redis;
    private final Cache<String,Bucket> limits=CacheBuilder.newBuilder().maximumSize(16000)
        .expireAfterAccess(Duration.ofMinutes(3)).build();
    private final Cache<String,Bucket> degradedLimits=CacheBuilder.newBuilder().maximumSize(16000)
        .expireAfterAccess(Duration.ofMinutes(3)).build();
    private final Bucket globalDegradedLimit=Bucket.builder()
        .addLimit(Bandwidth.simple(2400,Duration.ofMinutes(1))).build();
    private final java.util.concurrent.atomic.AtomicLong lastDegradedLogMs=new java.util.concurrent.atomic.AtomicLong();
    ApiFilter(org.springframework.beans.factory.ObjectProvider<RedissonClient> redis){this.redis=redis;}
    @Override protected boolean shouldNotFilter(HttpServletRequest req){
        String path=req.getRequestURI().substring(req.getContextPath().length());
        return !path.equals("/live") && !path.startsWith("/api/") && !path.startsWith("/compat/");
    }
    static boolean isLiveUpgrade(HttpServletRequest req){
        if(req==null||!"GET".equalsIgnoreCase(req.getMethod())||!"/live".equals(req.getRequestURI().substring(req.getContextPath().length())))
            return false;
        String upgrade=req.getHeader("Upgrade"),connection=req.getHeader("Connection"),key=req.getHeader("Sec-WebSocket-Key");
        if(upgrade==null||!"websocket".equalsIgnoreCase(upgrade.trim())||key==null||key.isBlank()||key.length()>128)return false;
        if(connection==null)return false;
        for(String token:connection.split(","))if("upgrade".equalsIgnoreCase(token.trim()))return true;
        return false;
    }
    private static boolean isTrustedProxyIp(String ip){
        String allow=System.getenv().getOrDefault("CAMPUS_TRUSTED_PROXY_IPS","127.0.0.1,::1");
        return isTrustedProxyIp(ip,allow);
    }
    static boolean isTrustedProxyIp(String ip,String allow){
        if(ip==null||ip.isBlank())return false;
        for(String entry:allow.split(",")){
            String rule=entry.trim();
            if(rule.isEmpty())continue;
            if(rule.equals(ip) || (rule.contains(":") && ip.equals(canonicalIp(rule))))return true;
            if(rule.contains("/")&&ipv4InCidr(ip,rule))return true;
        }
        return false;
    }
    private static boolean ipv4InCidr(String ip,String cidr){
        String[] parts=cidr.split("/",-1);
        if(parts.length!=2)return false;
        long address=ipv4(ip),network=ipv4(parts[0]);
        if(address<0||network<0)return false;
        int prefix;
        try{prefix=Integer.parseInt(parts[1]);}catch(NumberFormatException ex){return false;}
        if(prefix<0||prefix>32)return false;
        long mask=prefix==0?0L:(0xffffffffL<<(32-prefix))&0xffffffffL;
        return (address&mask)==(network&mask);
    }
    private static long ipv4(String value){
        String[] parts=value.split("\\.",-1);
        if(parts.length!=4)return -1;
        long result=0;
        for(String part:parts){
            if(part.isEmpty()||part.length()>3||!part.chars().allMatch(Character::isDigit))return -1;
            int octet=Integer.parseInt(part);
            if(octet>255)return -1;
            result=(result<<8)|octet;
        }
        return result;
    }
    public static String clientIp(HttpServletRequest req){
        String peer=Objects.toString(req.getRemoteAddr(),"unknown");
        String remote=canonicalIp(peer);
        if(remote==null)return peer;
        if(!isTrustedProxyIp(remote))return remote;
        // A proxy may append another field line instead of extending the first one.
        String xff=String.join(",", Collections.list(req.getHeaders("X-Forwarded-For")));
        if(!xff.isBlank()){
            String[] hops=xff.split(",",-1);
            for(int i=hops.length-1;i>=0;i--){
                String candidate=canonicalIp(hops[i].trim());
                // A malformed hop breaks trust in all the hops to its left.
                if(candidate==null)break;
                if(!isTrustedProxyIp(candidate))return candidate;
            }
        }
        String realIp=req.getHeader("X-Real-IP");
        if(realIp!=null && !ambiguous(req, "X-Real-IP")){
            String candidate=canonicalIp(realIp.trim());
            if(candidate!=null && !isTrustedProxyIp(candidate))return candidate;
        }
        return remote;
    }
    private static boolean ambiguous(HttpServletRequest request, String name) {
        Enumeration<String> values = request.getHeaders(name);
        if (!values.hasMoreElements()) return false;
        // Intermediaries can fold duplicate fields into a single comma-separated value.
        return values.nextElement().contains(",") || values.hasMoreElements();
    }
    private static Identity.User authenticate(HttpServletRequest r,boolean readOnly)throws Exception{
        if(readOnly && !RuntimeSettings.LOCAL){
            try(var c=db(r,"replica")){
                return Identity.identify(c,r);
            }catch(SQLException ex){
                LogManager.getLogger("campus.http").warn("Replica auth unavailable, falling back to primary: {}",ex.getMessage());
            }
        }
        try(var c=db(r,"primary")){
            return Identity.identify(c,r);
        }
    }
    Boolean tryConsumeDistributed(String key,boolean board){
        if(RuntimeSettings.LOCAL)return true;
        try{
            RedissonClient client=redis.getIfAvailable();
            if(client==null)client=redis.getObject();
            Long allowed=client.getScript(StringCodec.INSTANCE).eval(
                RScript.Mode.READ_WRITE,
                RATE_LIMIT_LUA,
                RScript.ReturnType.INTEGER,
                List.<Object>of("campus:rl:"+key),
                String.valueOf(board?3600:180),
                "60000",
                String.valueOf(System.currentTimeMillis()));
            return allowed==null?null:allowed==1L;
        }catch(Exception ex){
            return null;
        }
    }
    static void error(HttpServletResponse s,int code,String msg)throws IOException{
        s.setStatus(code);HttpSupport.output(s,new Result<>(false,null,msg));
    }
    static void unauthenticated(HttpServletRequest r,HttpServletResponse s)throws IOException{
        // Compatibility projections deliberately use a redacted forbidden
        // response so anonymous callers cannot distinguish an absent session
        // from a hidden or private projection.
        String path=r.getRequestURI();
        int status=(path.endsWith("/compat/study-lab")||path.endsWith("/compat/demand"))?403:401;
        s.setStatus(status);HttpSupport.output(s,Map.of("error",status==403?"当前没有查看权限":"请先登录"));
    }
    @Override protected void doFilterInternal(HttpServletRequest r,HttpServletResponse s,FilterChain chain)throws ServletException,IOException{
        long start=System.nanoTime();String trace=UUID.randomUUID().toString();
        String path=r.getRequestURI().substring(r.getContextPath().length());String uid="anonymous";
        s.setHeader("X-Node",System.getProperty("campus.node",System.getenv().getOrDefault("HOSTNAME","tomcat")));
        s.setHeader("Cache-Control","no-store");s.setHeader("X-Request-ID",trace);r.setAttribute("trace",trace);
        RLock lock=null;
        try {
            var actor=Identity.PUBLIC;
            if(ambiguous(r,"Authorization") || ambiguous(r,"X-Campus-Grant"))throw new SecurityException();
            if(r.getHeader("Authorization")!=null){
                boolean readOnly="GET".equalsIgnoreCase(r.getMethod()) || "HEAD".equalsIgnoreCase(r.getMethod());
                actor=authenticate(r,readOnly);
                uid=actor.uid();
                var auth=new UsernamePasswordAuthenticationToken(actor,null,List.of(new SimpleGrantedAuthority("ROLE_"+actor.role())));
                SecurityContextHolder.getContext().setAuthentication(auth);
            }
            String bucketKey=actor.uid().isEmpty()?"anon:"+clientIp(r):"uid:"+uid;
            boolean board=path.equals("/api/board") && r.getMethod().equals("GET");
            String rateKey=(board?"board:":"api:")+bucketKey;
            Bucket bucket=limits.get(rateKey,()->Bucket.builder().addLimit(Bandwidth.simple(board?3600:180,Duration.ofMinutes(1))).build());
            Boolean distributed=tryConsumeDistributed(rateKey,board);
            boolean allowed;
            if(distributed==null){
                RequestMetrics.recordRateLimitFallback();
                long nowMs=System.currentTimeMillis(),prev=lastDegradedLogMs.get();
                if(nowMs-prev>=10_000L && lastDegradedLogMs.compareAndSet(prev,nowMs)){
                    LogManager.getLogger("campus.http").warn(
                        "Distributed rate limiter unavailable; degrading to strict local token bucket (kind={}, fallbacks={})",
                        board?"board":"api",RequestMetrics.rateLimitFallbackCount());
                }
                Bucket degraded=degradedLimits.get(rateKey,()->Bucket.builder()
                    .addLimit(Bandwidth.simple(board?600:60,Duration.ofMinutes(1))).build());
                allowed=globalDegradedLimit.tryConsume(1) && degraded.tryConsume(1) && bucket.tryConsume(1);
            }else{
                allowed=bucket.tryConsume(1) && distributed;
            }
            if(!allowed){s.setHeader("Retry-After","1");error(s,429,"请求过于频繁");return;}
            if(!RuntimeSettings.LOCAL && !actor.uid().isEmpty() && r.getMethod().equals("POST") &&
                Set.of("/api/join","/api/confirm","/api/cancel","/api/chatJoin").contains(path)){
                String id=Objects.toString(r.getParameter("id"),"1");
                if(!id.matches("[1-9][0-9]{0,9}")){error(s,400,"无效场次");return;}
                lock=redis.getObject().getLock("campus:booking:"+id);
                if(!lock.tryLock(2,java.util.concurrent.TimeUnit.SECONDS)){error(s,409,"场次繁忙，请重试");return;}
            }
            if(isLiveUpgrade(r)&&!campus.infra.Live.reserveHandshake(clientIp(r),r.getHeader("Sec-WebSocket-Key"),System.currentTimeMillis())){
                s.setHeader("Retry-After","3");error(s,429,"实时连接过多，请稍后重试");return;
            }
            chain.doFilter(r,s);
        }catch(SecurityException e){error(s,403,"凭据无效或权限不足");}
        catch(InterruptedException e){Thread.currentThread().interrupt();error(s,503,"稍后重试");}
        catch(Exception e){if(s.isCommitted())throw new ServletException(e);error(s,503,"服务暂不可用");}
        finally{
            if(Boolean.TRUE.equals(r.getAttribute("eventApi")))RequestAudit.finish(r,s,trace);
            try{if(lock!=null && lock.isHeldByCurrentThread())lock.unlock();}
            finally{try(var ctx=CloseableThreadContext.put("traceId",trace).put("uid",uid)
                .put("costMs",Long.toString((System.nanoTime()-start)/1_000_000))){
                RequestMetrics.observe(path,s.getStatus(),(System.nanoTime()-start)/1_000_000,trace,s.getHeader("X-Read-Source"));
                LogManager.getLogger("campus.http").log(s.getStatus()>=500?Level.ERROR:s.getStatus()>=400?Level.WARN:Level.INFO,"HTTP {} {}",r.getMethod(),s.getStatus());
            }}
        }
    }
}
