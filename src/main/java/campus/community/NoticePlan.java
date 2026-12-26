package campus.community;

import campus.access.Identity;
import jakarta.servlet.http.HttpServletRequest;
import java.sql.Connection;
import java.util.Map;
import java.util.UUID;
import static campus.booking.Workflow.event;
import static campus.infra.HttpSupport.allow;
import static campus.infra.HttpSupport.json;
import static campus.infra.Jdbc.change;
import static campus.infra.Values.now;
import static campus.infra.Values.number;
import static campus.infra.Values.require;

/** Optional preparation checklist for a confirmed notice. Never a reservation. */
public record NoticePlan(int team, int devices, int assistants, boolean perGroup) {
    private static int count(HttpServletRequest r, String key, int max) {
        String[] values = r.getParameterValues(key);
        if (values == null) return 0;
        require(values.length == 1 && values[0].matches("[1-9][0-9]{0,4}"), "请检查筹备人数和数量");
        int n = Integer.parseInt(values[0]);
        require(n <= max, "筹备数量超出范围");
        return n;
    }

    public static NoticePlan parse(HttpServletRequest request, Identity.User actor) {
        if (request.getParameter("noticePlan") == null) return null;
        allow("club".equals(actor.role()) && actor.uid().equals(actor.effective()) && actor.scope().isEmpty());
        allow(!actor.session().isBlank() && request.getHeader("X-Campus-Grant") == null);
        require(java.util.Arrays.equals(request.getParameterValues("noticePlan"), new String[]{"1"}), "请重新核对通知");
        // The ordinary editor accepts defaults. Importing an incomplete notice must never use them.
        for (String key : new String[]{"title","place","capacity","starts","ends","deadline"}) {
            String[] input = request.getParameterValues(key);
            require(input != null && input.length == 1 && !input[0].isBlank(), "请补全通知中的活动信息");
            if (!key.equals("title") && !key.equals("place"))
                require(input[0].matches("[1-9][0-9]{0,11}"), "请检查通知中的时间与人数");
        }
        return new NoticePlan(count(request, "noticeTeam", 6), count(request, "noticeDevices", 10000),
                count(request, "noticeAssistants", 10000), count(request, "noticePerGroup", 1) == 1);
    }

    // Read back the inserted draft in the same transaction, never trust a second client-side capacity.
    public void attach(Connection c, HttpServletRequest request, Identity.User actor, int eventId) throws Exception {
        var draft = event(c, eventId);
        allow(actor.uid().equals(draft.get("owner")) && "draft".equals(draft.get("phase")));
        int capacity = (int) number(draft, "capacity");
        require(number(draft, "deadline") > now(), "报名截止时间已过，请调整");
        require(team <= capacity, "每组人数超过活动人数");
        require(!perGroup || team > 0 && devices > 0 && team * devices >= capacity, "每组一台时电脑不足，请核对分组与数量");
        if (team > 0) add(c, request, actor, eventId, "任务", "核对分组安排 · 每组最多 " + team + " 人");
        if (devices > 0) add(c, request, actor, eventId, "设备", "落实电脑 " + devices + " 台" + (perGroup ? " · 每组一台" : ""));
        if (assistants > 0) add(c, request, actor, eventId, "人员", "确认助教 " + assistants + " 人");
    }

    private static void add(Connection c, HttpServletRequest request, Identity.User actor,
                            int eventId, String category, String title) throws Exception {
        String id = UUID.randomUUID().toString();
        change(c, "INSERT INTO canvas_object(id,event_id,category,title,`lead`" +
                ",due_day,stage,dependency,revision) VALUES(?,?,?,?,?,?,'待办',NULL,1)", id,eventId,category,title,"","");
        String body = json.writeValueAsString(Map.of("title", title, "stage", "待办", "category", category,
                "lead", "", "due_day", "", "dependency", ""));
        change(c,"INSERT INTO canvas_history(object_id,revision,actor,kind,body,created_at) VALUES(?,1,?,'save',?,?)",
                id,actor.uid(),body,now());
        Identity.audit(c,request,actor,"canvas.save",id,"ok","场次 " + eventId);
    }
}
