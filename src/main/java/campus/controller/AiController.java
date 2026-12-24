package campus.controller;



import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.*;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.stereotype.Service;
import org.springframework.validation.annotation.Validated;
import org.redisson.api.RedissonClient;
import org.redisson.client.codec.StringCodec;
import org.springframework.beans.factory.ObjectProvider;
import java.net.*;
import java.net.http.HttpRequest;
import java.net.http.HttpClient;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.*;



@RestController @Validated
public class AiController {
    private final AiGateway ai;
    private final ObjectProvider<RedissonClient> redis;
    AiController(AiGateway ai,ObjectProvider<RedissonClient> redis){this.ai=ai;this.redis=redis;}
    public static final String SCOPE="[A-Za-z0-9_-]{1,48}";
    public static boolean serviceReady(AiGateway ai){
        try{
            var token=System.getenv("CAMPUS_AI_INTERNAL_TOKEN");
            var r=ai.send("GET","/internal/face-ready",null,null,null,
                token==null||token.isBlank()?Map.of():Map.of("X-Campus-Internal-Token",token));
            return r.getStatusCode().is2xxSuccessful()&&Api.json.readTree(r.getBody()).path("ready").asBoolean(false);
        }catch(InterruptedException interrupted){
            Thread.currentThread().interrupt();
            return false;
        }catch(Exception unavailable){
            return false;
        }
    }
    private boolean available(){
        if(!Api.LOCAL&&redis.getIfAvailable()==null)return false;
        if(!ai.configured())return false;
        return serviceReady(ai);
    }
    private void requireFace()throws Exception{
        if(!available())throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"刷脸登录暂时不可用");
    }
    private static void personal(Identity.User u){Api.allow(u!=null&&u.scope().isEmpty()&&u.uid().equals(u.effective()));}
    private static String activeHash(java.sql.Connection c,String uid)throws Exception{
        var a=Api.rows(c,"SELECT pw FROM identities WHERE uid=? AND status='active' FOR UPDATE",uid);
        Api.allow(a.size()==1);
        return (String)a.get(0).get("pw");
    }
    @PostMapping("/api/face/register")
    ResponseEntity<byte[]> register(@AuthenticationPrincipal Identity.User user,HttpServletRequest r)throws Exception{
        personal(user);
        String device=r.getHeader("X-Face-Device");
        FaceDevice.parse(device);
        Api.allow("face-enrollment-v1".equals(r.getHeader("X-Consent")));
        requireFace();
        String hash;
        try(var c=Api.db("primary")){
            c.setAutoCommit(false);
            Identity.limit(c,"face-setup:"+user.uid());c.commit();
            hash=activeHash(c,user.uid());c.commit();
        }
        String verify=r.getHeader("X-Setup-Proof");
        Api.allow(verify!=null&&verify.length()<=1024&&Identity.matches(
            new String(Base64.getDecoder().decode(verify),java.nio.charset.StandardCharsets.UTF_8),hash));
        var response=ai.send("POST",AiGateway.prefix(user)+"/face/enroll",AiGateway.bytes(r,3*1024*1024),r.getHeader("Authorization"),r.getHeader("X-Consent"));
        if(response.getStatusCode().is2xxSuccessful()&&Api.json.readTree(response.getBody()).path("enrolled").asBoolean(false)){
            try(var c=Api.db("primary")){
                c.setAutoCommit(false);
                Api.allow(hash.equals(activeHash(c,user.uid())));
                FaceDevice.bind(c,user.uid(),device,hash,Workflow.now());
                Identity.audit(c,r,user,"face-enroll",user.uid(),"ok","本人登记刷脸登录");c.commit();
            }
        }
        return response;
    }
    @RequestMapping(path="/api/face/manage",method={RequestMethod.GET,RequestMethod.DELETE})
    ResponseEntity<byte[]> manage(@AuthenticationPrincipal Identity.User user,HttpServletRequest r)throws Exception{
        personal(user);
        if(r.getMethod().equals("DELETE")){
            try(var c=Api.db("primary")){
                c.setAutoCommit(false);
                activeHash(c,user.uid());FaceDevice.clear(c,user.uid());
                Identity.audit(c,r,user,"face-revoke",user.uid(),"ok","停止刷脸登录");c.commit();
            }
        }
        return ai.send(r.getMethod(),AiGateway.prefix(user)+"/face",null,r.getHeader("Authorization"),null);
    }
    @PostMapping("/api/face/prepare")
    Map<String,Object> prepare(HttpServletRequest r)throws Exception{
        if(!available())return Map.of("state","unavailable");
        String device=r.getHeader("X-Face-Device");
        if(device==null)return Map.of("state","setup");
        try(var c=Api.db("primary")){
            c.setAutoCommit(false);Identity.limit(c,"face-start:"+r.getRemoteAddr());c.commit();
            String challenge=FaceDevice.start(c,device,Workflow.now());
            c.commit();return Map.of("state","ready","challenge",challenge);
        }catch(SecurityException bad){return Map.of("state","setup");}
    }
    @PostMapping("/api/face/login")
    Result<?> login(HttpServletRequest r)throws Exception{
        requireFace();
        String device=r.getHeader("X-Face-Device"),challenge=r.getHeader("X-Face-Challenge");
        byte[] photo=AiGateway.bytes(r,3*1024*1024);
        String uid,hash;
        try(var c=Api.db("primary")){
            c.setAutoCommit(false);
            Identity.limit(c,"facelogin:"+r.getRemoteAddr());c.commit();
            uid=FaceDevice.consume(c,device,challenge,photo,r.getHeader("X-Face-Proof"));
            hash=activeHash(c,uid);c.commit();
            Identity.limit(c,"facelogin:"+uid);c.commit();
        }
        FaceDevice.LoginTicket localTicket=null;
        String nonce=null;
        if(Api.LOCAL){
            try(var c=Api.db("primary")){
                c.setAutoCommit(false);localTicket=FaceDevice.loginTicket(c,uid,Workflow.now());c.commit();
            }
        }else{
            nonce=Identity.secret();
            redis.getObject().getBucket("campus:face-login:"+Identity.sha(nonce),StringCodec.INSTANCE).set(uid,Duration.ofSeconds(30));
        }
        var checked=localTicket==null
            ? ai.send("POST","/internal/face-check",photo,"Bearer "+nonce,null)
            : ai.send("POST","/internal/face-check",photo,null,null,Map.of(
                "X-Campus-Face-User",uid,"X-Campus-Face-Ticket",localTicket.token()));
        if(!checked.getStatusCode().is2xxSuccessful() || !Api.json.readTree(checked.getBody()).path("matched").asBoolean(false)){
            if(localTicket!=null)try(var c=Api.db("primary")){FaceDevice.cancelTicket(c,uid,localTicket);}
            throw new ResponseStatusException(checked.getStatusCode().is5xxServerError()?HttpStatus.SERVICE_UNAVAILABLE:HttpStatus.UNAUTHORIZED,"人脸核验未通过");
        }
        try(var c=Api.db("primary")){
            c.setAutoCommit(false);
            var rows=Api.rows(c,"SELECT pw,base_role,status FROM identities WHERE uid=? FOR UPDATE",uid);
            if(rows.isEmpty()||!hash.equals(rows.get(0).get("pw"))||!"active".equals(rows.get(0).get("status")))throw new SecurityException();
            Api.allow(uid.equals(FaceDevice.owner(c,device,Workflow.now())));
            if(localTicket!=null)FaceDevice.consumeTicket(c,uid,localTicket);
            String token=CampusTokens.issue(uid),role=rows.get(0).get("base_role").toString();
            SessionRegistry.issue(Identity.sha(token),uid);
            Api.change(c,"INSERT INTO login_sessions VALUES(?,?,?)",Identity.sha(token),uid,Workflow.now()+28800);
            Identity.audit(c,r,new Identity.User(uid,role,uid,"",""),"face-login",uid,"ok","本人核验登录");
            c.commit();return Result.success(Map.of("token",token,"user",uid,"role",role,"expiresIn",28800));
        }
    }
    @RequestMapping(value="/api/knowledge/{scope}/{id}",method={RequestMethod.GET,RequestMethod.PUT,RequestMethod.DELETE})
    ResponseEntity<byte[]> doc(@AuthenticationPrincipal Identity.User u,@PathVariable("scope") @Pattern(regexp=SCOPE) String scope,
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
    ResponseEntity<byte[]> retry(@AuthenticationPrincipal Identity.User u,
            @PathVariable("scope") @Pattern(regexp=SCOPE) String scope,@PathVariable("id") UUID id,
            @RequestParam("expectedVersion") @Min(1) long version,HttpServletRequest request)throws Exception{
        String path=AiGateway.prefix(u)+"/scopes/"+scope+"/documents/"+id+"/retry?expectedVersion="+version;
        return ai.send("POST",path,null,request.getHeader("Authorization"),null);
    }
    public record Ask(@NotBlank @Pattern(regexp=SCOPE) String scope,@NotBlank @Size(max=1200) String question,
        @NotNull @Pattern(regexp="rag|graphrag|hybrid|local|global") String mode, boolean workflow){}
    @PostMapping("/api/knowledge/{scope}/{id}/edit")
    ResponseEntity<byte[]> edit(@AuthenticationPrincipal Identity.User u,@PathVariable("scope") @Pattern(regexp=SCOPE) String scope,
        @PathVariable("id") UUID id,HttpServletRequest r)throws Exception{
        return ai.send("POST",AiGateway.prefix(u)+"/scopes/"+scope+"/documents/"+id+"/edit",AiGateway.bytes(r,8192),r.getHeader("Authorization"),null);
    }
    @GetMapping("/api/knowledge/{scope}/{id}/preview")
    ResponseEntity<byte[]> preview(@AuthenticationPrincipal Identity.User u,@PathVariable("scope") @Pattern(regexp=SCOPE) String scope,
        @PathVariable("id") UUID id,HttpServletRequest r)throws Exception{
        return ai.send("GET",AiGateway.prefix(u)+"/scopes/"+scope+"/documents/"+id+"/preview",null,r.getHeader("Authorization"),null);
    }
    @GetMapping("/api/knowledge")
    ResponseEntity<byte[]> list(@AuthenticationPrincipal Identity.User u,HttpServletRequest r)throws Exception{
        return ai.send("GET",AiGateway.prefix(u)+"/documents",null,r.getHeader("Authorization"),null);
    }
    @PostMapping("/api/ai/chat/stream")
    void stream(@AuthenticationPrincipal Identity.User u,@RequestBody @Valid Ask q,HttpServletRequest r,jakarta.servlet.http.HttpServletResponse res)throws Exception{
        var data=Map.of("question",q.question(),"mode",q.mode().equals("graphrag")?"local":q.mode(),"workflow",q.workflow());
        ai.stream(AiGateway.prefix(u)+"/scopes/"+q.scope()+"/ask/stream",Api.json.writeValueAsBytes(data),r.getHeader("Authorization"),res);
    }
    @PostMapping("/api/ai/chat")
    ResponseEntity<byte[]> ask(@AuthenticationPrincipal Identity.User u,@RequestBody @Valid Ask q,HttpServletRequest r)throws Exception{
        var body=Map.of("question",q.question(),"mode",q.mode().equals("graphrag")?"local":q.mode(),"workflow",q.workflow());
        return ai.send("POST",AiGateway.prefix(u)+"/scopes/"+q.scope()+"/ask",Api.json.writeValueAsBytes(body),r.getHeader("Authorization"),null);
    }
    public record Tts(@NotBlank @Size(max=420) String text){ }
    @PostMapping("/api/ai/tts")
    ResponseEntity<byte[]> tts(@AuthenticationPrincipal Identity.User u,@RequestBody @Valid Tts q,HttpServletRequest r)throws Exception{
        return ai.send("POST",AiGateway.prefix(u)+"/tts",Api.json.writeValueAsBytes(q),r.getHeader("Authorization"),null);
    }
    @GetMapping("/api/ai/graph")
    ResponseEntity<byte[]> graph(@AuthenticationPrincipal Identity.User u,@RequestParam("scope") @Pattern(regexp=SCOPE) String scope,
        @RequestParam(name="q",defaultValue="") @Size(max=1200) String q,@RequestParam(name="mode",defaultValue="hybrid") @Pattern(regexp="local|global|hybrid") String mode,HttpServletRequest r)throws Exception{
        return ai.send("GET",AiGateway.prefix(u)+"/scopes/"+scope+"/graph?q="+AiGateway.segment(q)+"&mode="+mode,null,r.getHeader("Authorization"),null);
    }
}
