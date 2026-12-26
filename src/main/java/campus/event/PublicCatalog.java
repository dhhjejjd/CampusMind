package campus.event;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

/** Reserved naming conventions used by the acceptance-data producers in lab/. All queries alias events as e. */
public final class PublicCatalog {
    private PublicCatalog() {}

    // Some producers submit the bare run id. A shorter code or QA in prose is not a run id.
    public static final String VISIBLE = "NOT (e.title REGEXP '^QA-[0-9A-Fa-f]{32}(-|$)' "
        + "OR e.title IN ('个人计划验证 · 编程工作坊：传感器入门','个人计划验证 · 替代场次：数据阅读分享','个人计划验证 · 摄影岗位：作品整理') "
        + "OR e.title REGEXP '^(摄影工作坊 · 学生共创|摄影训练营 · 学期验证) [0-9a-f]{5}$')";
    public static final String PUBLISHED = "e.phase='live' AND " + VISIBLE;
    // The graph may still have a stale title. Resolve both visibility and display title in SQL.
    public static final String RECOMMENDABLE = "SELECT e.id,e.title FROM events e WHERE e.id=? AND " + PUBLISHED
        + " AND e.deadline>? AND NOT EXISTS(SELECT 1 FROM attendance_rule a WHERE a.event_id=e.id AND a.register_at>?)"
        + " AND NOT EXISTS(SELECT 1 FROM tickets t WHERE t.event_id=e.id AND t.student=?)";
    public static final String VALID_ENTRIES = " FROM entry_history h JOIN events e ON e.id=h.event_id "
        + "JOIN tickets t ON t.id=h.ticket_id AND t.event_id=e.id AND t.state='in' WHERE "
        + "e.phase IN ('live','ended') AND " + VISIBLE;
}
