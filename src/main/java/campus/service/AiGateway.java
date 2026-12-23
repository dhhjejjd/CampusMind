package campus.service;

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

@Service
public class AiGateway {
    private final HttpClient http=HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(4)).build();
    private final boolean configured=!Api.LOCAL||System.getenv("CAMPUS_AI_URL")!=null||
        java.nio.file.Files.isRegularFile(java.nio.file.Path.of(System.getProperty("catalina.base","."),"conf","library.port"));
    private final URI base=endpoint();
    public boolean configured(){return configured;}
    private static URI endpoint(){
        if(Api.LOCAL){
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
    public ResponseEntity<byte[]> send(String method,String path,byte[] body,String bearer,String consent)throws Exception{
        return send(method,path,body,bearer,consent,Map.of());
    }
    public ResponseEntity<byte[]> send(String method,String path,byte[] body,String bearer,String consent,Map<String,String> headers)throws Exception{
        var request=HttpRequest.newBuilder(base.resolve(path)).timeout(Duration.ofSeconds(path.endsWith("/ask")?140:65))
            .method(method,body==null?HttpRequest.BodyPublishers.noBody():HttpRequest.BodyPublishers.ofByteArray(body));
        if(bearer!=null)request.header("Authorization",bearer);
        if(consent!=null)request.header("X-Consent",consent);
        headers.forEach(request::header);
        if(path.endsWith("/ask")||path.endsWith("/edit")||path.endsWith("/tts"))request.header("Content-Type","application/json");
        var reply=http.send(request.build(),HttpResponse.BodyHandlers.ofByteArray());
        var response=ResponseEntity.status(reply.statusCode()).cacheControl(CacheControl.noStore());
        for(String key:List.of("content-type","content-disposition","retry-after"))
            reply.headers().firstValue(key).ifPresent(v->response.header(key,v));
        return response.body(reply.body());
    }
    public void stream(String path,byte[] body,String bearer,jakarta.servlet.http.HttpServletResponse res)throws Exception{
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
    public static String segment(String s){return java.net.URLEncoder.encode(s,java.nio.charset.StandardCharsets.UTF_8).replace("+","%20");}
    public static String prefix(Identity.User u){return "/users/"+segment(u.uid());}
    public static byte[] bytes(HttpServletRequest r,int limit)throws Exception{
        byte[] body=r.getInputStream().readNBytes(limit+1);
        if(body.length>limit)throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE,"文件过大");
        if(body.length==0)throw new IllegalArgumentException();return body;
    }
}
