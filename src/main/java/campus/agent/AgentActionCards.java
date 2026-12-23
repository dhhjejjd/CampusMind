package campus.agent;



import campus.controller.*;
import campus.security.*;
import campus.config.*;
import campus.model.*;
import campus.service.*;
import com.fasterxml.jackson.databind.JsonNode;
import java.util.*;

/**
 * Builds the narrow, user-confirmed action-card protocol from trusted query facts.
 * Model output never supplies executable targets, and this class never calls a write API.
 */
public final class AgentActionCards {
    private static final Set<String> ACTION_TYPES = Set.of(
        "openEvent", "addToCalendar", "openGraph", "reviewBooking", "reviewSchedule", "openKnowledge"
    );

    private AgentActionCards() {}

    public static List<Map<String, Object>> build(String question, JsonNode plan, List<Map<String, Object>> facts, boolean recommendation) {
        String q = question == null ? "" : question;
        boolean note = q.matches("(?s).*(笔记|整理|复习|总结).*");
        boolean conflict = q.matches("(?s).*(冲突|重叠|换场|改场|比选|替换).*")
            || (plan != null && "itinerary".equals(plan.path("tool").asText()) && q.matches("(?s).*(冲突|重叠).*"));
        List<Map<String, Object>> cards = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        if (facts != null && !facts.isEmpty() && (recommendation || q.matches("(?s).*(推荐|适合|换场|改场|比选|替换|冲突).*"))) {
            String kind = q.matches("(?s).*(换场|改场|比选|替换).*") ? "swapComparison" : "recommendation";
            int count = 0;
            for (Map<String, Object> fact : facts) {
                long id = number(fact.get("id"));
                String title = text(fact.get("title"));
                if (id <= 0 || title.isBlank() || !seen.add(kind + ":" + id)) continue;
                String place = text(fact.get("place"));
                String reason = text(fact.get("reason"));
                List<Map<String, Object>> actions = new ArrayList<>();
                actions.add(action("open-" + id, "openEvent", "查看活动", false, "/events?id=" + id));
                actions.add(action("calendar-" + id, "addToCalendar", "加入日历", true, "event:" + id));
                actions.add(action("booking-" + id, "reviewBooking", "核对报名", true, "event:" + id));
                actions.add(action("graph-" + id, "openGraph", "查看关联", false, "/chat?graph=1&event=" + id));
                cards.add(card(kind + ":" + id, kind, title,
                    reason.isBlank() ? place : reason + (place.isBlank() ? "" : " · " + place), actions));
                if (++count >= 3) break;
            }
        }
        if (conflict) {
            cards.add(card("conflict:schedule", "conflictReview", "核对时间与改场影响",
                "只展示已同步事实。是否改签、退票或接受新地点，需要你在对应场次中确认。",
                List.of(action("open-schedule", "reviewSchedule", "打开我的行程", true, "/events?wallet=1&calendar=1"))));
        }
        if (note) {
            cards.add(card("note:organize", "noteOrganize", "把资料整理成可复习的笔记",
                "打开隐私库后由你选择资料并保存，助手不会把正文静默写入知识库。",
                List.of(action("open-knowledge", "openKnowledge", "打开隐私库", true, "/knowledge?section=personal"))));
        }
        return List.copyOf(cards);
    }

    public static Map<String, Object> card(String id, String kind, String title, String summary, List<Map<String, Object>> actions) {
        List<Map<String, Object>> safe = List.copyOf(actions);
        if (safe.stream().anyMatch(a -> !(a.get("requiresConfirmation") instanceof Boolean))) {
            throw new IllegalArgumentException("action confirmation must be boolean");
        }
        var card = new LinkedHashMap<String, Object>();
        card.put("id", id);
        card.put("kind", kind);
        card.put("title", title);
        card.put("summary", summary);
        card.put("requiresConfirmation", safe.stream().anyMatch(a -> Boolean.TRUE.equals(a.get("requiresConfirmation"))));
        card.put("actions", safe);
        return card;
    }

    private static Map<String, Object> action(String id, String type, String label, boolean confirm, String target) {
        if (!ACTION_TYPES.contains(type)) throw new IllegalArgumentException("unsupported action card type");
        var action = new LinkedHashMap<String, Object>();
        action.put("id", id);
        action.put("type", type);
        action.put("label", label);
        action.put("requiresConfirmation", confirm);
        action.put("target", target);
        return action;
    }

    private static String text(Object value) {
        return value == null ? "" : String.valueOf(value).strip();
    }

    private static long number(Object value) {
        if (value instanceof Number number) return number.longValue();
        try { return Long.parseLong(String.valueOf(value)); } catch (Exception ignored) { return -1; }
    }
}
