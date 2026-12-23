package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import com.fasterxml.jackson.databind.ObjectMapper;

/** Offline-only process boundary. Input contains questions, never gold labels. */
public final class Trial270 {
    static final ObjectMapper JSON = new ObjectMapper();
    static int input, output, status;
    static void meter(java.net.http.HttpResponse<String> r) throws IOException {
        status = r.statusCode();
        if (status != 200) return;
        var usage = JSON.readTree(r.body()).path("usage");
        input = usage.path("prompt_tokens").asInt();
        output = usage.path("completion_tokens").asInt();
    }

    static Object key(Map<String,Object> result) {
        var list = (List<?>) result.get("candidates");
        return list.isEmpty() ? "other" : ((Map<?,?>) list.get(0)).get("key");
    }

    public static void main(String[] args) throws Exception {
        if (!CloudGateway.configured() || !"deepseek".equals(CloudGateway.provider)
                || !"deepseek-v4-pro".equals(CloudGateway.model)) throw new IOException("configuration");
        var reader = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        HelpDiagnosis.contrast("预约时间", false);
        String line;
        while ((line = reader.readLine()) != null) {
            String text = line;
            status = input = output = 0;
            long start = System.nanoTime();
            var rule = HelpDiagnosis.contrast(text, false);
            long ruleNs = System.nanoTime() - start;
            start = System.nanoTime();
            HelpDiagnosis.Reply saved = null;
            String direct = "invalid";
            try {
                saved = HelpDiagnosis.cloud(text, true);
                if (saved != null) {
                    String first = JSON.readTree(saved.json()).path("first").asText();
                    if (Set.of("boundary","containment","travel","and","or","other").contains(first))
                        direct = first;
                }
            } catch (IOException unavailable) {
                // Keep failure in the denominator. Never log response text.
            }
            long cloudNs = System.nanoTime() - start;
            var reply = saved;
            boolean[] used = {false};
            start = System.nanoTime();
            var hybrid = HelpDiagnosis.hybrid(text, true, q -> {
                used[0] = true;
                return reply;
            });
            long hybridNs = System.nanoTime() - start + (used[0] ? cloudNs : 0);
            System.out.println(JSON.writeValueAsString(Map.of(
                "labels", List.of(key(rule), direct, key(hybrid)),
                "ns", List.of(ruleNs, cloudNs, hybridNs), "used", used[0],
                "clarify", Boolean.TRUE.equals(hybrid.get("clarify")),
                "status", status, "input", input, "output", output)));
        }
    }
}
