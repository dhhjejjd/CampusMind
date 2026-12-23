package campus;

import org.springframework.context.annotation.*;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.web.authentication.AnonymousAuthenticationFilter;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;
import jakarta.servlet.*;
import jakarta.servlet.http.*;
import java.io.IOException;
import java.util.*;
import java.time.Duration;
import com.google.common.cache.*;
import io.github.bucket4j.*;
import org.apache.logging.log4j.*;
import org.redisson.Redisson;
import org.redisson.api.*;
import org.redisson.config.Config;

@Configuration
class CampusSecurity {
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
            .authorizeHttpRequests(c->c.requestMatchers(org.springframework.http.HttpMethod.POST,"/api/face/login","/api/face/prepare").permitAll().requestMatchers("/api/join","/api/confirm","/api/cancel","/api/face/**","/api/knowledge/**","/api/ai/**","/api/v2/**").authenticated()
                .anyRequest().permitAll())
            .exceptionHandling(c->c.authenticationEntryPoint((r,s,e)->ApiFilter.error(s,401,"请先登录")))
            .addFilterBefore(filter,AnonymousAuthenticationFilter.class).build();
    }
}
class ApiFilter extends OncePerRequestFilter {
    private static final java.util.regex.Pattern SAFE_IP=java.util.regex.Pattern.compile("^[0-9a-fA-F:.]{2,64}$");
    private final org.springframework.beans.factory.ObjectProvider<RedissonClient> redis;
    private final Cache<String,Bucket> limits=CacheBuilder.newBuilder().maximumSize(16000)
        .expireAfterAccess(Duration.ofMinutes(3)).build();
    ApiFilter(org.springframework.beans.factory.ObjectProvider<RedissonClient> redis){this.redis=redis;}
    @Override protected boolean shouldNotFilter(HttpServletRequest req){
        String path=req.getRequestURI().substring(req.getContextPath().length());
        return !path.startsWith("/api/") && !path.startsWith("/compat/") && !path.endsWith(".jsp");
    }
    private static boolean trustedProxy(HttpServletRequest req){
        String remote=Objects.toString(req.getRemoteAddr(),"");
        String allow=System.getenv().getOrDefault("CAMPUS_TRUSTED_PROXY_IPS","127.0.0.1,::1");
        return Arrays.stream(allow.split(",")).map(String::trim).anyMatch(remote::equals);
    }
    static String clientIp(HttpServletRequest req){
        if(!trustedProxy(req))return Objects.toString(req.getRemoteAddr(),"unknown");
        String xff=req.getHeader("X-Forwarded-For");
        if(xff!=null && !xff.isBlank()){
            String first=xff.split(",")[0].trim();
            if(SAFE_IP.matcher(first).matches())return first;
        }
        String realIp=req.getHeader("X-Real-IP");
        if(realIp!=null){
            String trimmed=realIp.trim();
            if(SAFE_IP.matcher(trimmed).matches())return trimmed;
        }
        return Objects.toString(req.getRemoteAddr(),"unknown");
    }
    private Boolean tryConsumeDistributed(String key,boolean board){
        if(Api.LOCAL)return true;
        try{
            RedissonClient client=redis.getIfAvailable();
            if(client==null)client=redis.getObject();
            RRateLimiter limiter=client.getRateLimiter("campus:rl:"+key);
            limiter.trySetRate(RateType.OVERALL,board?3600:180,Duration.ofMinutes(1));
            limiter.expire(Duration.ofMinutes(3));
            return limiter.tryAcquire(1);
        }catch(Exception ex){
            return null;
        }
    }
    static void error(HttpServletResponse s,int code,String msg)throws IOException{
        s.setStatus(code);Api.output(s,new Result<>(false,null,msg));
    }
    @Override protected void doFilterInternal(HttpServletRequest r,HttpServletResponse s,FilterChain chain)throws ServletException,IOException{
        long start=System.nanoTime();String trace=UUID.randomUUID().toString();
        String path=r.getRequestURI().substring(r.getContextPath().length());String uid="anonymous";
        s.setHeader("X-Node",System.getProperty("campus.node",System.getenv().getOrDefault("HOSTNAME","tomcat")));
        s.setHeader("Cache-Control","no-store");s.setHeader("X-Request-ID",trace);r.setAttribute("trace",trace);
        RLock lock=null;
        try {
            var actor=Identity.PUBLIC;
            if(r.getHeader("Authorization")!=null){
                try(var c=Api.db("primary")){actor=Identity.identify(c,r);}
                uid=actor.uid();
                var auth=new UsernamePasswordAuthenticationToken(actor,null,List.of(new SimpleGrantedAuthority("ROLE_"+actor.role())));
                SecurityContextHolder.getContext().setAuthentication(auth);
            }
            String bucketKey=actor.uid().isEmpty()?"anon:"+clientIp(r):"uid:"+uid;
            boolean board=path.equals("/api/board") && r.getMethod().equals("GET");
            String rateKey=(board?"board:":"api:")+bucketKey;
            Bucket bucket=limits.get(rateKey,()->Bucket.builder().addLimit(Bandwidth.simple(board?3600:180,Duration.ofMinutes(1))).build());
            Boolean distributed=tryConsumeDistributed(rateKey,board);
            if(distributed==null){s.setHeader("Retry-After","3");error(s,503,"限流服务暂不可用，请稍后重试");return;}
            if(!bucket.tryConsume(1) || !distributed){s.setHeader("Retry-After","1");error(s,429,"请求过于频繁");return;}
            if(!Api.LOCAL && !actor.uid().isEmpty() && r.getMethod().equals("POST") &&
                Set.of("/api/join","/api/confirm","/api/cancel","/api/chatJoin").contains(path)){
                String id=Objects.toString(r.getParameter("id"),"1");
                if(!id.matches("[1-9][0-9]{0,9}")){error(s,400,"无效场次");return;}
                lock=redis.getObject().getLock("campus:booking:"+id);
                if(!lock.tryLock(2,java.util.concurrent.TimeUnit.SECONDS)){error(s,409,"场次繁忙，请重试");return;}
            }
            chain.doFilter(r,s);
        }catch(SecurityException e){error(s,403,"凭据无效或权限不足");}
        catch(InterruptedException e){Thread.currentThread().interrupt();error(s,503,"稍后重试");}
        catch(Exception e){if(s.isCommitted())throw new ServletException(e);error(s,503,"服务暂不可用");}
        finally{
            if(Boolean.TRUE.equals(r.getAttribute("eventApi")))EventController.finish(r,s,trace);
            try{if(lock!=null && lock.isHeldByCurrentThread())lock.unlock();}
            finally{try(var ctx=CloseableThreadContext.put("traceId",trace).put("uid",uid)
                .put("costMs",Long.toString((System.nanoTime()-start)/1_000_000))){
                OpsController.observe(path,s.getStatus(),(System.nanoTime()-start)/1_000_000,trace,s.getHeader("X-Read-Source"));
                LogManager.getLogger("campus.http").log(s.getStatus()>=500?Level.ERROR:s.getStatus()>=400?Level.WARN:Level.INFO,"HTTP {} {}",r.getMethod(),s.getStatus());
            }}
        }
    }
}
