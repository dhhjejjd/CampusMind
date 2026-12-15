package campus;

/** Reserved naming conventions used by the acceptance-data producers in lab/. All queries alias events as e. */
final class PublicCatalog {
    private PublicCatalog() {}

    static final String VISIBLE = "NOT (e.title REGEXP '^QA-[0-9a-f]{32}-' "
        + "OR e.title IN ('个人计划验证 · 编程工作坊：传感器入门','个人计划验证 · 替代场次：数据阅读分享','个人计划验证 · 摄影岗位：作品整理') "
        + "OR e.title REGEXP '^摄影工作坊 · 学生共创 [0-9a-f]{5}$')";
    static final String PUBLISHED = "e.phase='live' AND " + VISIBLE;
    static final String VALID_ENTRIES = " FROM entry_history h JOIN events e ON e.id=h.event_id "
        + "JOIN tickets t ON t.id=h.ticket_id AND t.event_id=e.id AND t.state='in' WHERE "
        + "e.phase IN ('live','ended') AND " + VISIBLE;
}
