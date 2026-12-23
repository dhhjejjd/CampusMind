package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.Locale;

/** In-process benchmark of production decision path; no endpoint, persistence or student session. */
public final class Route215 {
    static int sent,input,output,status;
    static void guard(java.net.http.HttpRequest req) {
        long size=req.bodyPublisher().orElseThrow().contentLength();
        if(size<=0||size>3500||++sent>1)throw new AssertionError("budget");
    }
    static void meter(java.net.http.HttpResponse<String> response)throws Exception{
        status=response.statusCode();
        if(status!=200)return;
        var data=Api.json.readTree(response.body()).path("usage");
        input=data.path("prompt_tokens").asInt();
        output=data.path("completion_tokens").asInt();
        if(input>4096||output>320)throw new AssertionError("excess usage");
    }
    public static void main(String[] args) throws Exception {
        boolean cloud = args.length==1 && args[0].equals("--paid");
        if (cloud && (!CloudGateway.configured() || !"deepseek".equals(CloudGateway.provider)
                || !"deepseek-v4-pro".equals(CloudGateway.model))) throw new IllegalStateException("model unavailable");
        HelpDiagnosis.contrast("璇剧▼鍐茬獊",false);
        try(var in=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8))){
            String text;
            while((text=in.readLine())!=null){
                sent=input=output=status=0;
                long start=System.nanoTime();
                var result=HelpDiagnosis.contrast(text,cloud);
                long elapsed=System.nanoTime()-start;
                var candidates=(List<?>) result.get("candidates");
                Object label=candidates.isEmpty()?"other":((Map<?,?>)candidates.get(0)).get("key");
                System.out.printf(Locale.ROOT,"%s %s %d %d %d %d %d%n",label,result.get("mode"),elapsed,sent,status,input,output);
            }
        }
    }
}
