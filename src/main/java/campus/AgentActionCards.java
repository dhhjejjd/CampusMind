package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import com.fasterxml.jackson.databind.JsonNode;
import java.util.*;
import java.util.regex.Pattern;

/**
 * Builds the narrow, user-confirmed action-card protocol from trusted query facts.
 * Model output never supplies executable targets, and this class never calls a write API.
 */
public final class AgentActionCards {
    private static final Set<String> ACTION_TYPES = Set.of(
        "openEvent", "addToCalendar", "openGraph", "reviewBooking", "reviewSchedule", "openKnowledge"
    );
    private static final Pattern CLAUSE_SPLIT = Pattern.compile("[，。！？；,.!?;]+");
    private static final String NEG = "(?:不要|不用|不需要|无需|不想|暂不|先不|别|不必|不再)";
    private static final Pattern NOTE_TERM = Pattern.compile("(笔记|整理|复习|总结|隐私库)");
    private static final Pattern NOTE_NEGATED = Pattern.compile(NEG + "[^，。！？；,.!?;]{0,8}(?:笔记|整理|复习|总结|隐私库)");
    private static final Pattern PRIVACY_NEGATED = Pattern.compile(NEG + "[^，。！？；,.!?;]{0,8}隐私库");
    private static final Pattern CONFLICT_TERM = Pattern.compile("(冲突|重叠|换场|改场|比选|替换)");
    private static final Pattern CONFLICT_NEGATED = Pattern.compile(NEG + "[^，。！？；,.!?;]{0,8}(?:冲突|重叠|换场|改场|比选|替换)");
    private static final Pattern SWAP_TERM = Pattern.compile("(换场|改场|比选|替换)");
    private static final Pattern SWAP_NEGATED = Pattern.compile(NEG + "[^，。！？；,.!?;]{0,8}(?:换场|改场|比选|替换)");
    private static final Pattern RECOMMEND_TERM = Pattern.compile("(推荐|适合)");
    private static final Pattern RECOMMEND_NEGATED = Pattern.compile(NEG + "[^，。！？；,.!?;]{0,8}(?:推荐|适合)");

    private AgentActionCards() {}

    static List<Map<String, Object>> build(String question, JsonNode plan, List<Map<String, Object>> facts, boolean recommendation) {
        String q = question == null ? "" : question;
        String tool = plan == null ? "" : plan.path("tool").asText("");
        String intent = plan == null ? "" : plan.path("intent").asText("");
        String[] clauses = CLAUSE_SPLIT.split(q);

        boolean privacyNegated = PRIVACY_NEGATED.matcher(q).find();
        boolean noteNegated = privacyNegated || hasNegatedClause(clauses, NOTE_NEGATED);
        boolean notePositive = hasPositiveClause(clauses, NOTE_TERM, NOTE_NEGATED);
        boolean notePlan = "note".equals(tool) || "note".equals(intent);
        boolean note = !privacyNegated && (notePositive || (notePlan && !noteNegated));

        boolean conflictNegated = hasNegatedClause(clauses, CONFLICT_NEGATED);
        boolean conflictPositive = hasPositiveClause(clauses, CONFLICT_TERM, CONFLICT_NEGATED);
        boolean conflictPlan = "conflict".equals(tool) || "conflict".equals(intent)
            || ("itinerary".equals(tool) && conflictPositive);
        boolean conflict = conflictPositive || (conflictPlan && !conflictNegated);

        boolean swapPositive = hasPositiveClause(clauses, SWAP_TERM, SWAP_NEGATED);
        boolean swapPlan = "swap".equals(tool) || "swap".equals(intent);
        boolean swap = swapPositive || (swapPlan && !hasNegatedClause(clauses, SWAP_NEGATED));

        boolean recommendNegated = hasNegatedClause(clauses, RECOMMEND_NEGATED);
        boolean recommendPositive = hasPositiveClause(clauses, RECOMMEND_TERM, RECOMMEND_NEGATED);
        boolean recommendPlan = recommendation || "recommend".equals(tool) || "recommend".equals(intent);
        boolean recommendAllowed = recommendPositive || (recommendPlan && !recommendNegated);

        List<Map<String, Object>> cards = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        if (facts != null && !facts.isEmpty() && (recommendAllowed || swap || conflict)) {
            String kind = swap ? "swapComparison" : "recommendation";
            int count = 0;
            for (Map<String, Object> fact : facts) {
                long id = number(fact.get("id"));
                String title = text(fact.get("title"));
                if (id <= 0 || title.isBlank() || !seen.add(kind + ":" + id)) continue;
                String place = text(fact.get("place"));
                String reason = text(fact.get("reason"));
                Map<String, Object> card = card(kind + ":" + id, kind, title,
                    reason.isBlank() ? place : reason + (place.isBlank() ? "" : " · " + place));
                List<Map<String, Object>> actions = new ArrayList<>();
                actions.add(action("open-" + id, "openEvent", "查看活动", false, "/events?id=" + id));
                actions.add(action("calendar-" + id, "addToCalendar", "加入日历", true, "event:" + id));
                actions.add(action("booking-" + id, "reviewBooking", "核对报名", true, "event:" + id));
                actions.add(action("graph-" + id, "openGraph", "查看关联", false, "/chat?graph=1&event=" + id));
                cards.add(withActions(card, actions));
                if (++count >= 3) break;
            }
        }
        if (conflict) {
            Map<String, Object> card = card("conflict:schedule", "conflictReview", "核对时间与改场影响",
                "只展示已同步事实。是否改签、退票或接受新地点，需要你在对应场次中确认。");
            cards.add(withActions(card, List.of(
                action("open-schedule", "reviewSchedule", "打开我的行程", true, "/events?wallet=1&calendar=1"))));
        }
        if (note) {
            Map<String, Object> card = card("note:organize", "noteOrganize", "把资料整理成可复习的笔记",
                "打开隐私库后由你选择资料并保存，助手不会把正文静默写入知识库。");
            cards.add(withActions(card, List.of(
                action("open-knowledge", "openKnowledge", "打开隐私库", true, "/knowledge?section=personal"))));
        }
        return List.copyOf(cards);
    }

    private static boolean hasPositiveClause(String[] clauses, Pattern term, Pattern negated) {
        for (String clause : clauses) {
            if (!clause.isBlank() && term.matcher(clause).find() && !negated.matcher(clause).find()) {
                return true;
            }
        }
        return false;
    }

    private static boolean hasNegatedClause(String[] clauses, Pattern negated) {
        for (String clause : clauses) {
            if (!clause.isBlank() && negated.matcher(clause).find()) {
                return true;
            }
        }
        return false;
    }

    static Map<String, Object> card(String id, String kind, String title, String summary) {
        var card = new LinkedHashMap<String, Object>();
        card.put("id", id);
        card.put("kind", kind);
        card.put("title", title);
        card.put("summary", summary);
        return card;
    }

    static Map<String, Object> withActions(Map<String, Object> card, List<Map<String, Object>> actions) {
        boolean requiresConfirmation = actions.stream()
            .anyMatch(action -> Boolean.TRUE.equals(action.get("requiresConfirmation")));
        card.put("requiresConfirmation", requiresConfirmation);
        card.put("actions", List.copyOf(actions));
        return card;
    }

    static Map<String, Object> action(String id, String type, String label, boolean confirm, String target) {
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
