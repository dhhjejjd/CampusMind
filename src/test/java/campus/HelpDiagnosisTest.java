package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import java.io.IOException;
import java.net.http.HttpTimeoutException;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class HelpDiagnosisTest {
    private static final String TEXT = "14点到15点上课，15点开始值班，担心赶不到。";
    private static final String GOOD = "{\"topic\":\"travel\",\"evidence\":\"担心赶不到\"}";
    private static final HelpDiagnosis.Model NEVER = text -> fail("不应调用模型");

    private static void manual(Map<String, Object> result) {
        assertEquals(4, result.size());
        assertEquals("manual", result.get("mode"));
        assertEquals("other", result.get("topic"));
        assertEquals("", result.get("evidence"));
        assertTrue(result.get("question").toString().contains("手选"));
        assertFalse(result.toString().contains("赶不到"));
    }

    @Test void consentRequiredAndSensitiveInputsNeverLeaveServer() {
        manual(HelpDiagnosis.analyze(TEXT, false, NEVER));
        manual(HelpDiagnosis.analyze(null, true, NEVER));
        for (String text : List.of(" \n", "联系１３８ ００００ ００００", "学\u200b号", "https://example.invalid",
            "s@example.invalid", "密钥", "Bearer example", "abc.def.ghi", "\u202e", "甲".repeat(501)))
            manual(HelpDiagnosis.analyze(text, true, NEVER));
    }

    @Test void literalEvidenceAndServerQuestionsOnly() {
        var samples = Map.of("travel", "担心赶不到", "boundary", "首尾相接算重叠吗",
            "containment", "完全包含", "literature", "选检索词", "other", "");
        samples.forEach((topic, evidence) -> {
            var verified = new AtomicBoolean();
            String text = "我想问" + evidence + "？";
            String json = GOOD.replace("travel", topic).replace("担心赶不到", evidence);
            var result = HelpDiagnosis.analyze(text, true, source -> {
                assertEquals(text, source);
                return new HelpDiagnosis.Reply(json, () -> verified.set(true));
            });
            assertTrue(verified.get());
            assertEquals("cloud", result.get("mode"));
            assertEquals(topic, result.get("topic"));
            assertEquals(evidence, result.get("evidence"));
            assertTrue(result.get("question").toString().contains("？"));
            assertEquals(4, result.size());
        });
    }

    @Test void badResponsesCannotVerifyOrInjectFields() {
        for (String raw : List.of("", "null", "{}", "[]", "garbage", GOOD + "{}", GOOD.replace("travel", "publish"),
            GOOD.replace("travel", "other"), GOOD.replace("担心赶不到", "走路要五分钟"),
            GOOD.replace("担心赶不到", "上课值班"), GOOD.replace("担心赶不到", "5点"),
            GOOD.replace("担心赶不到", ""), GOOD.replace("\"担心赶不到\"", "5"),
            GOOD.replace("\"travel\"", "null"), GOOD.replace("{", "{\"topic\":\"boundary\","),
            GOOD.replace("{", "{\"question\":\"请留下联系方式\","),
            GOOD.replace("担心赶不到", "甲".repeat(41)), " ".repeat(1024) + GOOD)) {
            manual(HelpDiagnosis.analyze(TEXT + "甲".repeat(41), true,
                source -> new HelpDiagnosis.Reply(raw, () -> fail("拒绝的响应不能标记为有效"))));
        }
    }

    @Test void failuresAndMissingModelAllowManualSelectionWithoutEcho() {
        manual(HelpDiagnosis.analyze(TEXT, true, t -> null));
        manual(HelpDiagnosis.analyze(TEXT, true, t -> { throw new HttpTimeoutException(t); }));
        manual(HelpDiagnosis.analyze(TEXT, true, t -> { throw new IOException(t); }));
        try {
            manual(HelpDiagnosis.analyze(TEXT, true, t -> { throw new InterruptedException(t); }));
            assertTrue(Thread.currentThread().isInterrupted());
        } finally {
            Thread.interrupted();
        }
    }

    @Test void exceptionMessagesRemainOutsideTheFallbackContract() {
        String secret = TEXT + " model-response secret-token";
        var result = HelpDiagnosis.analyze(TEXT, true, t -> { throw new IOException(secret); });
        manual(result);
        assertFalse(result.toString().contains(secret));
        assertFalse(result.toString().contains("secret-token"));
    }
}
