package campus;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.time.LocalTime;
import java.util.*;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class StudyBankTest {
    private static final String SEED = new UUID(1234, 5678).toString();
    private static final List<String> TASKS = List.of("boundary", "containment", "travel", "literature");

    @Test void deterministicVersionedFormsAndPrivateAnswers() {
        ObjectMapper json = new ObjectMapper();
        for (String topic : TASKS) {
            var immediate = StudyBank.questions(topic, SEED, 1);
            var next = StudyBank.questions(topic, SEED, 2);
            assertEquals(immediate, StudyBank.questions(topic, SEED, 1));
            assertEquals(next, StudyBank.questions(topic, SEED, 2));
            var prompts = new HashSet<String>();
            for (var paper : List.of(immediate, next)) {
                assertEquals(2, paper.size());
                for (var item : paper) {
                    assertTrue(prompts.add(item.prompt()));
                    assertFalse(item.why().isBlank());
                    assertEquals(item.options().size(), new HashSet<>(item.options()).size());
                    var view = json.valueToTree(item);
                    assertTrue(view.has("prompt") && view.has("options"));
                    assertEquals(2, view.size());
                    assertFalse(view.toString().contains(item.why()));
                }
            }
        }
    }

    @Test void coachingIsSeparateFromScoring() {
        for (String topic : List.of("boundary", "containment", "travel", "literature", "other")) {
            var cards = StudyBank.prompts(topic);
            assertEquals(3, new HashSet<>(cards).size());
            assertTrue(cards.stream().allMatch(s -> s.endsWith("？") && !s.contains("答案")));
        }
        assertTrue(StudyBank.questions("other", SEED, 1).isEmpty());
        assertThrows(IllegalArgumentException.class, () -> StudyBank.questions("partial", SEED, 1));
        assertThrows(IllegalArgumentException.class, () -> StudyBank.questions("boundary", SEED, 3));
        assertThrows(IllegalArgumentException.class, () -> StudyBank.prompts("unknown"));
    }

    private static final Pattern TIMES = Pattern.compile("\\d{2}:\\d{2}");
    private static final Pattern WALK = Pattern.compile("转场需 (\\d+) 分钟");

    @Test void scoreByEnumeratingOccupiedMinutesInTheRenderedQuestion() {
        for (String topic : TASKS.subList(0, 3)) {
            for (int round : List.of(1, 2)) {
                Set<Integer> keys = new HashSet<>();
                for (int n = 0; n < 64; n++) {
                    boolean targeted = false;
                    for (var item : StudyBank.questions(topic, new UUID(n, 131L * n).toString(), round)) {
                        int[] t = TIMES.matcher(item.prompt()).results()
                            .mapToInt(m -> LocalTime.parse(m.group()).toSecondOfDay() / 60).toArray();
                        var walk = WALK.matcher(item.prompt());
                        assertTrue(walk.find());
                        int minutes = Integer.parseInt(walk.group(1));
                        assertEquals(4, t.length);
                        assertTrue(t[0] < t[1] && t[2] < t[3] && t[0] < t[2]);
                        boolean clash = false;
                        for (int i = t[0]; i < t[1]; i++) clash |= i >= t[2] && i < t[3];
                        String expected = clash ? "有重叠，不能全程参加"
                            : t[1] + minutes <= t[2] ? "无重叠，能全程参加" : "无重叠，不能全程参加";
                        assertEquals(3, item.options().size());
                        assertEquals(expected, item.options().get(item.answer()));
                        keys.add(item.answer());
                        targeted |= switch (topic) {
                            case "boundary" -> t[1] == t[2];
                            case "containment" -> t[1] > t[3];
                            default -> minutes > 0 && t[1] < t[2];
                        };
                    }
                    assertTrue(targeted);
                }
                assertEquals(Set.of(0, 1, 2), keys);
            }
        }
    }

    // Evaluate the rendered query without consulting the generator's labels or its scoring code.
    private static boolean eval(String expr, Set<String> row) {
        if (expr.startsWith("(") && expr.endsWith(")")) return eval(expr.substring(1, expr.length() - 1), row);
        int depth = 0;
        for (int i = 0; i < expr.length(); i++) {
            if (expr.charAt(i) == '(') depth++;
            if (expr.charAt(i) == ')') depth--;
            if (depth == 0 && expr.charAt(i) == ' ') {
                String[] parts = expr.substring(i + 1).split(" ", 2);
                boolean left = eval(expr.substring(0, i), row), right = eval(parts[1], row);
                return switch (parts[0]) {
                    case "AND" -> left && right;
                    case "OR" -> left || right;
                    default -> throw new AssertionError(parts[0]);
                };
            }
        }
        return row.contains(expr);
    }

    @Test void verifyAllTagCombinationsAndRecomputeRecordIds() {
        Pattern records = Pattern.compile("(\\d)号 ([^；。]+)");
        for (int round : List.of(1, 2)) {
            Set<Integer> keys = new HashSet<>();
            for (int n = 0; n < 96; n++) {
                var paper = StudyBank.questions("literature", new UUID(123, n).toString(), round);
                var q = paper.get(0);
                String need = q.prompt().split("。要求")[1].split("。")[0];
                boolean mandatory = need.startsWith("必须含");
                String[] terms = need.replaceAll("必须含|同时含|含|即可|至少|一个", "").split("，并且|，或|和");
                assertEquals(3, terms.length);
                int valid = 0;
                for (String option : q.options()) {
                    boolean correct = true;
                    for (int m = 0; m < 8; m++) {
                        Set<String> row = new HashSet<>();
                        for (int i = 0; i < 3; i++) if ((m & (1 << i)) != 0) row.add(terms[i]);
                        boolean desired = mandatory ? (m & 1) != 0 && (m & 6) != 0
                            : need.startsWith("同时") ? (m & 3) == 3 || (m & 4) != 0 : (m & 1) != 0 || (m & 6) == 6;
                        correct &= desired == eval(option, row);
                    }
                    if (correct) {
                        valid++;
                        assertEquals(option, q.options().get(q.answer()));
                    }
                }
                assertEquals(1, valid);
                keys.add(q.answer());
                var match = paper.get(1);
                String expr = match.prompt().split("检索式 ")[1].split(" 命中")[0];
                var matcher = records.matcher(match.prompt());
                var hits = new StringJoiner("、");
                int count = 0;
                while (matcher.find()) {
                    count++;
                    if (eval(expr, Set.of(matcher.group(2).split("、")))) hits.add(matcher.group(1));
                }
                assertEquals(4, count);
                assertEquals(4, new HashSet<>(match.options()).size());
                assertEquals(hits.toString(), match.options().get(match.answer()));
            }
            assertEquals(Set.of(0, 1, 2, 3), keys);
        }
    }
}
