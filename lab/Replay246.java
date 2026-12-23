package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;

/** Read only lab records. No HTTP client or provider keys. */
public final class Replay246 {
    private static String pick(Map<String,Object> result) {
        var options=(List<?>)result.get("candidates");
        return options.isEmpty()?"other":(String)((Map<?,?>)options.get(0)).get("key");
    }

    public static void main(String[] args) throws Exception {
        var mapper=new ObjectMapper();
        try(var in=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8))) {
            for(String line;(line=in.readLine())!=null;) {
                var row=mapper.readTree(line);
                String text=row.get("text").textValue();
                var result=new TreeMap<String,Object>();
                result.put("legacy",pick(HelpDiagnosis.rules(text)));
                var local=HelpDiagnosis.enhancedRules(text);
                result.put("rules",pick(local));
                if (row.has("reply")) {
                    var calls=new AtomicInteger();
                    String reply=row.get("reply").textValue();
                    var both=HelpDiagnosis.hybrid(text,true,raw->{
                        if (calls.incrementAndGet()!=1 || !text.equals(raw)) throw new AssertionError();
                        return reply==null?null:new HelpDiagnosis.Reply(reply,()->{});
                    });
                    if (reply==null) {
                        var denied=HelpDiagnosis.hybrid(text,false,raw->{throw new AssertionError("no consent");});
                        var timeout=HelpDiagnosis.hybrid(text,true,raw->{throw new java.net.SocketTimeoutException();});
                        if (!local.equals(denied) || !local.equals(timeout))
                            throw new AssertionError("consent or timeout drift at row " + row.path("index").asInt());
                    }
                    if (reply==null && !local.equals(both))
                        throw new AssertionError("offline fallback drift at row " + row.path("index").asInt());
                    Map<String,Object> verified;
                    try {
                        verified=HelpDiagnosis.verifiedPair(text,reply);
                    } catch (IOException malformed) {
                        verified=Map.of("candidates",List.of());
                    }
                    result.put("model",pick(verified));
                    result.put("hybrid",pick(both));
                    result.put("used",calls.get());
                    result.put("rejected",pick(verified).equals("other"));
                }
                System.out.println(mapper.writeValueAsString(result));
            }
        }
    }
}
