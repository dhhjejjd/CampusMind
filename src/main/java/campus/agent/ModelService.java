package campus.agent;



import campus.controller.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.Map;
import java.util.concurrent.CompletableFuture;

// Deployment configuration only. Request parameters cannot select the inference server.
public final class ModelService {
    public static final HttpClient CLIENT=HttpClient.newBuilder()
        .connectTimeout(Duration.ofSeconds(3))
        .followRedirects(HttpClient.Redirect.NEVER)
        .build();

    public static String model(){
        return System.getProperty("campus.localModel", System.getenv().getOrDefault("CAMPUS_MODEL", "disabled"));
    }
    public static URI generationEndpoint(){
        URI base=URI.create(System.getenv().getOrDefault("CAMPUS_MODEL_BASE", ""));
        if(base.getHost()==null || !java.util.Set.of("http","https").contains(base.getScheme())
            || base.getRawUserInfo()!=null || base.getQuery()!=null || base.getFragment()!=null)
            throw new IllegalArgumentException("模型服务地址配置无效");
        return URI.create(base.toString().replaceAll("/+$","")+"/api/generate");
    }

    public static HttpRequest request(URI endpoint,Map<String,Object> body,Duration timeout)throws Exception{
        return HttpRequest.newBuilder(endpoint).timeout(timeout).header("Content-Type","application/json")
            .POST(HttpRequest.BodyPublishers.ofString(Api.json.writeValueAsString(body))).build();
    }

    public static HttpResponse<String> post(URI endpoint,Map<String,Object> body,Duration timeout)throws Exception{
        var response=CLIENT.send(request(endpoint,body,timeout),HttpResponse.BodyHandlers.ofString());
        if(response.statusCode()!=200)throw new IOException("模型服务返回 HTTP "+response.statusCode());
        return response;
    }

    public static CompletableFuture<HttpResponse<String>> sendAsync(HttpRequest request){
        return CLIENT.sendAsync(request,HttpResponse.BodyHandlers.ofString());
    }

    public static HttpResponse<String> post(Map<String,Object> body,Duration timeout)throws Exception{
        return post(generationEndpoint(),body,timeout);
    }
}
