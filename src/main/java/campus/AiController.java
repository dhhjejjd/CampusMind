package campus;

import campus.access.Identity;
import campus.agent.AgentWorkflowAiClient;
import campus.infra.CampusTokens;
import campus.infra.HttpSupport;
import campus.infra.Jdbc;
import campus.infra.RuntimeSettings;
import campus.infra.SessionRegistry;
import campus.infra.Values;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.net.*;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.*;
import org.redisson.api.RedissonClient;
import org.redisson.client.codec.StringCodec;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.http.*;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.stereotype.Service;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import static campus.infra.Jdbc.db;

@Service
class AiGateway {
    private final HttpClient http=HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(4)).build();
    private final boolean configured=!RuntimeSettings.LOCAL||System.getenv("CAMPUS_AI_URL")!=null||
        java.nio.file.Files.isRegularFile(java.nio.file.Path.of(System.getProperty("catalina.base","."),"conf","library.port"));
    private final URI base=endpoint();
    @org.springframework.context.annotation.Bean
    AgentWorkflowAiClient workflowRetrieval(){
        return new AgentWorkflowAiClient(configured ? base : null,
            System.getenv().getOrDefault("CAMPUS_AGENT_KNOWLEDGE_SCOPE","policy"),http);
    }
    boolean configured(){return configured;}
    static String internalToken(){return Objects.toString(System.getenv("INTERNAL_API_TOKEN"),"").strip();}
    private static URI endpoint(){
        if(RuntimeSettings.LOCAL){
            var file=java.nio.file.Path.of(System.getProperty("catalina.base","."),"conf","library.port");
            if(java.nio.file.Files.isRegularFile(file)){
                try{
                    int port=Integer.parseInt(java.nio.file.Files.readString(file).strip());
                    if(port>1024 && port<=65535){
                        String host=System.getenv().getOrDefault("CAMPUS_LIBRARY_HOST","127.0.0.1");
                        return URI.create("http://"+host+":"+port);
                    }
                }catch(Exception e){throw new IllegalStateException("Invalid local library config");}
            }
        }
        return URI.create(System.getenv().getOrDefault("CAMPUS_AI_URL","http://ai-service:8000"));
    }
    ResponseEntity<byte[]> send(String method,String path,byte[] body,String bearer,String consent)throws Exception{
        return send(method,path,body,bearer,consent,Map.of());
    }
    ResponseEntity<byte[]> send(String method,String path,byte[] body,String bearer,String consent,Map<String,String> headers)throws Exception{
        var request=HttpRequest.newBuilder(base.resolve(path)).timeout(Duration.ofSeconds(path.endsWith("/ask")?140:65))
            .method(method,body==null?HttpRequest.BodyPublishers.noBody():HttpRequest.BodyPublishers.ofByteArray(body));
        if(bearer!=null)request.header("Authorization",bearer);
        if(consent!=null)request.header("X-Consent",consent);
        String internal=internalToken();if(!internal.isEmpty())request.header("X-Internal-Token",internal);
        headers.forEach(request::header);
        if(path.endsWith("/ask")||path.endsWith("/edit")||path.endsWith("/tts"))request.header("Content-Type","application/json");
        var reply=http.send(request.build(),HttpResponse.BodyHandlers.ofByteArray());
        var response=ResponseEntity.status(reply.statusCode()).cacheControl(CacheControl.noStore());
        for(String key:List.of("content-type","content-disposition","retry-after"))
            reply.headers().firstValue(key).ifPresent(v->response.header(key,v));
        return response.body(reply.body());
    }
    void stream(String path,byte[] body,String bearer,jakarta.servlet.http.HttpServletResponse res)throws Exception{
        var upstream=(java.net.HttpURLConnection)base.resolve(path).toURL().openConnection();
        upstream.setConnectTimeout(4000);upstream.setReadTimeout(140000);upstream.setInstanceFollowRedirects(false);
        upstream.setRequestMethod("POST");upstream.setDoOutput(true);upstream.setRequestProperty("Authorization",bearer);
        upstream.setRequestProperty("Content-Type","application/json");
        String internal=internalToken();if(!internal.isEmpty())upstream.setRequestProperty("X-Internal-Token",internal);
        try{
            try(var out=upstream.getOutputStream()){out.write(body);}
            int status=upstream.getResponseCode();res.setStatus(status);res.setContentType(status==200?"application/x-ndjson;charset=UTF-8":"application/json");
            res.setHeader("X-Accel-Buffering","no");res.setHeader("Cache-Control","private, no-store");
            try(var in=status>=400?upstream.getErrorStream():upstream.getInputStream()){
                if(in==null)return;var out=res.getOutputStream();byte[] buf=new byte[4096];int n;
                while((n=in.read(buf))!=-1){out.write(buf,0,n);out.flush();}
            }
        }finally{upstream.disconnect();}
    }
    static String segment(String s){return java.net.URLEncoder.encode(s,java.nio.charset.StandardCharsets.UTF_8).replace("+","%20");}
    static String prefix(Identity.User u){return "/users/"+segment(u.uid());}
    static byte[] bytes(HttpServletRequest r,int limit)throws Exception{
        byte[] body=r.getInputStream().readNBytes(limit+1);
        if(body.length>limit)throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE,"文件过大");
        if(body.length==0)throw new IllegalArgumentException();return body;
    }
}

@RestController @Validated
public class AiController {
    private final AiGateway ai;
    private final ObjectProvider<RedissonClient> redis;
    public AiController(AiGateway ai,ObjectProvider<RedissonClient> redis){this.ai=ai;this.redis=redis;}
    public static final String SCOPE="[A-Za-z0-9_-]{1,48}";
    public static boolean serviceReady(AiGateway ai){
        try{
            var r=ai.send("GET","/internal/face-ready",null,null,null);
            return r.getStatusCode().is2xxSuccessful()&&HttpSupport.json.readTree(r.getBody()).path("ready").asBoolean(false);
        }catch(InterruptedException interrupted){
            Thread.currentThread().interrupt();
            return false;
        }catch(Exception unavailable){
            return false;
        }
    }
    private boolean available(){
        if(!RuntimeSettings.LOCAL&&redis.getIfAvailable()==null)return false;
        if(!ai.configured())return false;
        return serviceReady(ai);
    }
    private void requireFace()throws Exception{
        if(!available())throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"刷脸登录暂时不可用");
    }
    private static void personal(Identity.User u){HttpSupport.allow(u!=null&&u.scope().isEmpty()&&u.uid().equals(u.effective()));}
    private static String activeHash(java.sql.Connection c,String uid)throws Exception{
        var a=Jdbc.rows(c,"SELECT pw FROM identities WHERE uid=? AND status='active' FOR UPDATE",uid);
        HttpSupport.allow(a.size()==1);
        return (String)a.get(0).get("pw");
    }
    @PostMapping("/api/face/register")
    public ResponseEntity<byte[]> register(@AuthenticationPrincipal Identity.User user,HttpServletRequest r)throws Exception{
        personal(user);
        String device=r.getHeader("X-Face-Device");
        FaceDevice.parse(device);
        HttpSupport.allow("face-enrollment-v1".equals(r.getHeader("X-Consent")));
        requireFace();
        String hash;
        try(var c=db(r,"primary")){
            c.setAutoCommit(false);
            Identity.limit(c,"face-setup:"+user.uid());c.commit();
            hash=activeHash(c,user.uid());c.commit();
        }
        String verify=r.getHeader("X-Setup-Proof");
        HttpSupport.allow(verify!=null&&verify.length()<=1024&&Identity.matches(
            new String(Base64.getDecoder().decode(verify),java.nio.charset.StandardCharsets.UTF_8),hash));
        var response=ai.send("POST",AiGateway.prefix(user)+"/face/enroll",AiGateway.bytes(r,3*1024*1024),r.getHeader("Authorization"),r.getHeader("X-Consent"));
        if(response.getStatusCode().is2xxSuccessful()&&HttpSupport.json.readTree(response.getBody()).path("enrolled").asBoolean(false)){
            try(var c=db(r,"primary")){
                c.setAutoCommit(false);
                HttpSupport.allow(hash.equals(activeHash(c,user.uid())));
                FaceDevice.bind(c,user.uid(),device,hash,Values.now());
                Identity.audit(c,r,user,"face-enroll",user.uid(),"ok","本人登记刷脸登录");c.commit();
            }
        }
        return response;
    }
    @RequestMapping(path="/api/face/manage",method={RequestMethod.GET,RequestMethod.DELETE})
    public ResponseEntity<byte[]> manage(@AuthenticationPrincipal Identity.User user,HttpServletRequest r)throws Exception{
        personal(user);
        if(r.getMethod().equals("DELETE")){
            try(var c=db(r,"primary")){
                c.setAutoCommit(false);
                activeHash(c,user.uid());FaceDevice.clear(c,user.uid());
                Identity.audit(c,r,user,"face-revoke",user.uid(),"ok","停止刷脸登录");c.commit();
            }
        }
        return ai.send(r.getMethod(),AiGateway.prefix(user)+"/face",null,r.getHeader("Authorization"),null);
    }
    @PostMapping("/api/face/prepare")
    public Map<String,Object> prepare(HttpServletRequest r)throws Exception{
        if(!available())return Map.of("state","unavailable");
        String device=r.getHeader("X-Face-Device");
        if(device==null)return Map.of("state","setup");
        try(var c=db(r,"primary")){
            c.setAutoCommit(false);Identity.limit(c,"face-start:"+CampusSecurity.clientIp(r));c.commit();
            String challenge=FaceDevice.start(c,device,Values.now());
            c.commit();return Map.of("state","ready","challenge",challenge);
        }catch(SecurityException bad){return Map.of("state","setup");}
    }
    @PostMapping("/api/face/login")
    public Result<?> login(HttpServletRequest r)throws Exception{
        requireFace();
        String device=r.getHeader("X-Face-Device"),challenge=r.getHeader("X-Face-Challenge");
        byte[] photo=AiGateway.bytes(r,3*1024*1024);
        String uid,hash;
        try(var c=db(r,"primary")){
            c.setAutoCommit(false);
            Identity.limit(c,"facelogin:"+CampusSecurity.clientIp(r));c.commit();
            uid=FaceDevice.consume(c,device,challenge,photo,r.getHeader("X-Face-Proof"));
            hash=activeHash(c,uid);c.commit();
            Identity.limit(c,"facelogin:"+uid);c.commit();
        }
        FaceDevice.LoginTicket localTicket=null;
        String nonce=null;
        if(RuntimeSettings.LOCAL){
            try(var c=db(r,"primary")){
                c.setAutoCommit(false);localTicket=FaceDevice.loginTicket(c,uid,Values.now());c.commit();
            }
        }else{
            nonce=Identity.secret();
            redis.getObject().getBucket("campus:face-login:"+Identity.sha(nonce),StringCodec.INSTANCE).set(uid,Duration.ofSeconds(30));
        }
        var checked=localTicket==null
            ? ai.send("POST","/internal/face-check",photo,"Bearer "+nonce,null)
            : ai.send("POST","/internal/face-check",photo,null,null,Map.of(
                "X-Campus-Face-User",uid,"X-Campus-Face-Ticket",localTicket.token()));
        if(!checked.getStatusCode().is2xxSuccessful() || !HttpSupport.json.readTree(checked.getBody()).path("matched").asBoolean(false)){
            if(localTicket!=null)try(var c=db(r,"primary")){FaceDevice.cancelTicket(c,uid,localTicket);}
            throw new ResponseStatusException(checked.getStatusCode().is5xxServerError()?HttpStatus.SERVICE_UNAVAILABLE:HttpStatus.UNAUTHORIZED,"人脸核验未通过");
        }
        try(var c=db(r,"primary")){
            c.setAutoCommit(false);
            var rows=Jdbc.rows(c,"SELECT pw,base_role,status FROM identities WHERE uid=? FOR UPDATE",uid);
            if(rows.isEmpty()||!hash.equals(rows.get(0).get("pw"))||!"active".equals(rows.get(0).get("status")))throw new SecurityException();
            HttpSupport.allow(uid.equals(FaceDevice.owner(c,device,Values.now())));
            if(localTicket!=null)FaceDevice.consumeTicket(c,uid,localTicket);
            String token=CampusTokens.from(r).issue(uid),role=rows.get(0).get("base_role").toString();
            SessionRegistry.from(r).issue(Identity.sha(token),uid);
            Jdbc.change(c,"INSERT INTO login_sessions VALUES(?,?,?)",Identity.sha(token),uid,Values.now()+28800);
            Identity.audit(c,r,new Identity.User(uid,role,uid,"",""),"face-login",uid,"ok","本人核验登录");
            c.commit();return Result.success(Map.of("token",token,"user",uid,"role",role,"expiresIn",28800));
        }
    }
    @RequestMapping(value="/api/knowledge/{scope}/{id}",method={RequestMethod.GET,RequestMethod.PUT,RequestMethod.DELETE})
    public ResponseEntity<byte[]> doc(@AuthenticationPrincipal Identity.User u,@PathVariable("scope") @Pattern(regexp=SCOPE) String scope,
        @PathVariable("id") UUID id,@RequestParam(name="format",defaultValue="txt") @Pattern(regexp="pdf|doc|docx|xls|xlsx|txt|md") String fmt,
        @RequestParam(name="download",defaultValue="false") boolean download,
        @RequestParam(name="expectedVersion",required=false) @Min(0) Long version,HttpServletRequest r)throws Exception{
        boolean upload=r.getMethod().equals("PUT");
        String path=AiGateway.prefix(u)+"/scopes/"+scope+"/documents/"+id;
        if(upload)path+="?format="+fmt+"&name="+AiGateway.segment(Objects.toString(r.getParameter("name"),""));else if(download&&r.getMethod().equals("GET"))path+="/content";
        if(version!=null&&(upload||"DELETE".equals(r.getMethod())))
            path+=(upload?"&":"?")+"expectedVersion="+version;
        return ai.send(r.getMethod(),path,upload?AiGateway.bytes(r,8*1024*1024):null,r.getHeader("Authorization"),null);
    }
    @PostMapping("/api/knowledge/{scope}/{id}/retry")
    public ResponseEntity<byte[]> retry(@AuthenticationPrincipal Identity.User u,
            @PathVariable("scope") @Pattern(regexp=SCOPE) String scope,@PathVariable("id") UUID id,
            @RequestParam("expectedVersion") @Min(1) long version,HttpServletRequest request)throws Exception{
        String path=AiGateway.prefix(u)+"/scopes/"+scope+"/documents/"+id+"/retry?expectedVersion="+version;
        return ai.send("POST",path,null,request.getHeader("Authorization"),null);
    }
    public record Ask(@NotBlank @Pattern(regexp=SCOPE) String scope,@NotBlank @Size(max=1200) String question,
        @NotNull @Pattern(regexp="rag|graphrag|hybrid|local|global") String mode, boolean workflow){}
    @PostMapping("/api/knowledge/{scope}/{id}/edit")
    public ResponseEntity<byte[]> edit(@AuthenticationPrincipal Identity.User u,@PathVariable("scope") @Pattern(regexp=SCOPE) String scope,
        @PathVariable("id") UUID id,HttpServletRequest r)throws Exception{
        return ai.send("POST",AiGateway.prefix(u)+"/scopes/"+scope+"/documents/"+id+"/edit",AiGateway.bytes(r,8192),r.getHeader("Authorization"),null);
    }
    @GetMapping("/api/knowledge/{scope}/{id}/preview")
    public ResponseEntity<byte[]> preview(@AuthenticationPrincipal Identity.User u,@PathVariable("scope") @Pattern(regexp=SCOPE) String scope,
        @PathVariable("id") UUID id,HttpServletRequest r)throws Exception{
        return ai.send("GET",AiGateway.prefix(u)+"/scopes/"+scope+"/documents/"+id+"/preview",null,r.getHeader("Authorization"),null);
    }
    @GetMapping("/api/knowledge")
    public ResponseEntity<byte[]> list(@AuthenticationPrincipal Identity.User u,HttpServletRequest r)throws Exception{
        return ai.send("GET",AiGateway.prefix(u)+"/documents",null,r.getHeader("Authorization"),null);
    }
    @PostMapping("/api/ai/chat/stream")
    public void stream(@AuthenticationPrincipal Identity.User u,@RequestBody @Valid Ask q,HttpServletRequest r,jakarta.servlet.http.HttpServletResponse res)throws Exception{
        var data=Map.of("question",q.question(),"mode",q.mode().equals("graphrag")?"local":q.mode(),"workflow",q.workflow());
        ai.stream(AiGateway.prefix(u)+"/scopes/"+q.scope()+"/ask/stream",HttpSupport.json.writeValueAsBytes(data),r.getHeader("Authorization"),res);
    }
    @PostMapping("/api/ai/chat")
    public ResponseEntity<byte[]> ask(@AuthenticationPrincipal Identity.User u,@RequestBody @Valid Ask q,HttpServletRequest r)throws Exception{
        var body=Map.of("question",q.question(),"mode",q.mode().equals("graphrag")?"local":q.mode(),"workflow",q.workflow());
        return ai.send("POST",AiGateway.prefix(u)+"/scopes/"+q.scope()+"/ask",HttpSupport.json.writeValueAsBytes(body),r.getHeader("Authorization"),null);
    }
    public record Tts(@NotBlank @Size(max=420) String text){ }
    @PostMapping("/api/ai/tts")
    public ResponseEntity<byte[]> tts(@AuthenticationPrincipal Identity.User u,@RequestBody @Valid Tts q,HttpServletRequest r)throws Exception{
        return ai.send("POST",AiGateway.prefix(u)+"/tts",HttpSupport.json.writeValueAsBytes(q),r.getHeader("Authorization"),null);
    }
    @GetMapping("/api/ai/graph")
    public ResponseEntity<byte[]> graph(@AuthenticationPrincipal Identity.User u,@RequestParam("scope") @Pattern(regexp=SCOPE) String scope,
        @RequestParam(name="q",defaultValue="") @Size(max=1200) String q,@RequestParam(name="mode",defaultValue="hybrid") @Pattern(regexp="local|global|hybrid") String mode,HttpServletRequest r)throws Exception{
        return ai.send("GET",AiGateway.prefix(u)+"/scopes/"+scope+"/graph?q="+AiGateway.segment(q)+"&mode="+mode,null,r.getHeader("Authorization"),null);
    }
}
