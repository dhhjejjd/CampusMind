package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

/** Offline counterfactual. Keep the saved decision whenever the new code would call out. */
public final class Local282 {
    public static void main(String[] args) throws Exception {
        var reader=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8));
        String text;
        while ((text=reader.readLine())!=null) {
            boolean[] used={false};
            var result=HelpDiagnosis.hybrid(text,true,t->{used[0]=true;return null;});
            var options=(List<?>) result.get("candidates");
            System.out.println(used[0]?"reuse":options.isEmpty()?"other":((Map<?,?>)options.get(0)).get("key"));
        }
    }
}
