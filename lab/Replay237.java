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

public final class Replay237 {
    public static void main(String[] args) throws Exception {
        try (var input=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8))) {
            for(String row; (row=input.readLine())!=null;) {
                var result=HelpDiagnosis.contrast(row,false, ignored -> {throw new AssertionError("No network");});
                var options=(List<?>)result.get("candidates");
                System.out.println(options.isEmpty()?"other":((Map<?,?>)options.get(0)).get("key"));
            }
        }
    }
}
