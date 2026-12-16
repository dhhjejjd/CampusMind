package campus;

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
                result.put("rules",pick(HelpDiagnosis.rules(text)));
                if (row.has("reply")) {
                    var calls=new AtomicInteger();
                    String reply=row.get("reply").textValue();
                    var both=HelpDiagnosis.hybrid(text,true,raw->{
                        if (calls.incrementAndGet()!=1 || !text.equals(raw)) throw new AssertionError();
                        return reply==null?null:new HelpDiagnosis.Reply(reply,()->{});
                    });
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
