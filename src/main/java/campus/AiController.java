package campus;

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

@Service
class AiGateway {
    private final HttpClient http=HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(4)).build();
    private final URI base=endpoint();
    private static URI endpoint(){
        if(Api.LOCAL){
            var file=java.nio.file.Path.of(System.getProperty("catalina.base","."),"conf","library.port");
            if(java.nio.file.Files.isRegularFile(file)){
                try{
                    int port=Integer.parseInt(java.nio.file.Files.readString(file).strip());
                    if(port>1024 && port<=65535)return URI.create("http://127.0.0.1:"+port);
                }catch(Exception e){throw new IllegalStateException("Invalid local library config");}
            }
        }
        return URI.create(System.getenv().getOrDefault("CAMPUS_AI_URL","http://ai-service:8000"));
    }
    ResponseEntity<byte[]> send(String method,String path,byte[] body,String bearer,String consent)throws Exception{
        var request=HttpRequest.newBuilder(base.resolve(path)).timeout(Duration.ofSeconds(path.endsWith("/ask")?140:65))
            .method(method,body==null?HttpRequest.BodyPublishers.noBody():HttpRequest.BodyPublishers.ofByteArray(body));
        if(bearer!=null)request.header("Authorization",bearer);
        if(consent!=null)request.header("X-Consent",consent);
        if(path.endsWith("/ask")||path.endsWith("/edit"))request.header("Content-Type","application/json");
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
class AiController {
    private final AiGateway ai;
    private final ObjectProvider<RedissonClient> redis;
    AiController(AiGateway ai,ObjectProvider<RedissonClient> redis){this.ai=ai;this.redis=redis;}
    static final String SCOPE="[A-Za-z0-9_-]{1,48}";
    @PostMapping("/api/face/register")
    ResponseEntity<byte[]> register(@AuthenticationPrincipal Identity.User user,HttpServletRequest r)throws Exception{
        return ai.send("POST",AiGateway.prefix(user)+"/face/enroll",AiGateway.bytes(r,3*1024*1024),r.getHeader("Authorization"),r.getHeader("X-Consent"));
    }
    @RequestMapping(path="/api/face/manage",method={RequestMethod.GET,RequestMethod.DELETE})
    ResponseEntity<byte[]> manage(@AuthenticationPrincipal Identity.User user,HttpServletRequest r)throws Exception{
        return ai.send(r.getMethod(),AiGateway.prefix(user)+"/face",null,r.getHeader("Authorization"),null);
    }
    @PostMapping("/api/face/login")
    Result<?> login(@RequestHeader("X-Campus-User") @Pattern(regexp="[A-Za-z0-9_-]{2,32}") String uid,
        @RequestHeader("X-Campus-Password") @Size(min=1,max=128) String password,HttpServletRequest r)throws Exception{
        byte[] photo=AiGateway.bytes(r,3*1024*1024);
        String hash;
        try(var c=Api.db("primary")){
            c.setAutoCommit(false);Identity.limit(c,"facelogin:"+r.getRemoteAddr());Identity.limit(c,"facelogin:"+uid);c.commit();
            var rows=Api.rows(c,"SELECT pw FROM identities WHERE uid=? AND status='active'",uid);
            if(rows.isEmpty() || !Identity.matches(password,rows.get(0).get("pw").toString()))throw new SecurityException();
            hash=rows.get(0).get("pw").toString();
        }
        String nonce=Identity.secret();
        redis.getObject().getBucket("campus:face-login:"+Identity.sha(nonce),StringCodec.INSTANCE).set(uid,Duration.ofSeconds(30));
        var checked=ai.send("POST","/internal/face-check",photo,"Bearer "+nonce,null);
        if(!checked.getStatusCode().is2xxSuccessful() || !Api.json.readTree(checked.getBody()).path("matched").asBoolean(false))
            throw new ResponseStatusException(checked.getStatusCode().is5xxServerError()?HttpStatus.SERVICE_UNAVAILABLE:HttpStatus.UNAUTHORIZED,"人脸核验未通过");
        try(var c=Api.db("primary")){
            c.setAutoCommit(false);
            var rows=Api.rows(c,"SELECT pw,base_role,status FROM identities WHERE uid=? FOR UPDATE",uid);
            if(rows.isEmpty()||!hash.equals(rows.get(0).get("pw"))||!"active".equals(rows.get(0).get("status")))throw new SecurityException();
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
    record Ask(@NotBlank @Pattern(regexp=SCOPE) String scope,@NotBlank @Size(max=1200) String question,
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
    @GetMapping("/api/ai/graph")
    ResponseEntity<byte[]> graph(@AuthenticationPrincipal Identity.User u,@RequestParam("scope") @Pattern(regexp=SCOPE) String scope,
        @RequestParam(name="q",defaultValue="") @Size(max=1200) String q,@RequestParam(name="mode",defaultValue="hybrid") @Pattern(regexp="local|global|hybrid") String mode,HttpServletRequest r)throws Exception{
        return ai.send("GET",AiGateway.prefix(u)+"/scopes/"+scope+"/graph?q="+AiGateway.segment(q)+"&mode="+mode,null,r.getHeader("Authorization"),null);
    }
}