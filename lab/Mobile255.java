package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Map;

/** Replay frozen synthetic inputs through production rules without model access. */
public final class Mobile255 {
    public static void main(String[] args) throws Exception {
        var out = new ArrayList<Map<String,Object>>();
        try (var in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8))) {
            for (String text; (text = in.readLine()) != null;) {
                var result = HelpDiagnosis.hybrid(text, false, ignored -> {
                    throw new AssertionError("unexpected model invocation");
                });
                out.add(Map.of("text", text, "response", result));
            }
        }
        new ObjectMapper().writeValue(System.out, out);
    }
}
