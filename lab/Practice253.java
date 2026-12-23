package campus;

import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;

/** Produce offline browser fixtures using the actual classifier and exercise bank. */
public final class Practice253 {
    private Practice253() {}

    public static void main(String[] args) throws Exception {
        var inputs = Map.of(
            "boundary", "两节课接在一起去不了",
            "containment", "值班时段包含面谈时间",
            "travel", "赶不到下一节课，时间相接",
            "and", "文献检索中 AND 和 OR 怎么选",
            "or", "文献检索同义词应该取交集吗");
        var rows = new LinkedHashMap<String, Object>();
        for (var entry : inputs.entrySet()) {
            String key = entry.getKey(), text = entry.getValue();
            var calls = new AtomicInteger();
            HelpDiagnosis.Model outage = ignored -> {
                calls.incrementAndGet();
                throw new IOException("Synthetic model outage");
            };
            var local = HelpDiagnosis.hybrid(text, false, outage);
            if (calls.get() != 0 || !"rule".equals(local.get("mode"))) throw new AssertionError(key);
            var fallback = HelpDiagnosis.hybrid(text, true, outage);
            if (calls.get() != 1 || !local.equals(fallback)) throw new AssertionError("fallback " + key);
            var answers = new LinkedHashMap<String,Object>();
            for (String i : new String[]{"0","1","2"}) answers.put(i, StudyBank.variant(key,i));
            rows.put(key, Map.of("text",text, "local",local, "outage",fallback,
                "issue",StudyBank.variant(key,null), "answers",answers));
        }
        var count = new AtomicInteger();
        String unclear = "文献阅读";
        var manual = HelpDiagnosis.hybrid(unclear, true, ignored -> {
            count.incrementAndGet();
            throw new IOException("Synthetic model outage");
        });
        if (count.get() != 1 || !"manual".equals(manual.get("mode"))) throw new AssertionError("manual fallback");
        var localManual = HelpDiagnosis.hybrid(unclear, false, ignored -> {
            throw new AssertionError("unexpected cloud call");
        });
        if (!"manual".equals(localManual.get("mode"))) throw new AssertionError("local manual");
        rows.put("unclear",Map.of("text",unclear, "outage",manual, "local",localManual));
        new ObjectMapper().writeValue(System.out,rows);
    }
}
