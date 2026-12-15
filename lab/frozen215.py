"""New synthetic routing probes. Freeze before running either arm."""
import hashlib, json, random

SPEC = {
    "model":"deepseek-v4-pro", "pick":"first candidate key or other", "baseline": "c083398", "arms": ["HelpDiagnosis.contrast(text,false)", "HelpDiagnosis.contrast(text,true)"],
    "primary": "exact route / all for five answerable classes, unsupported is deferral",
    "secondary": "wrong / all, deferral / all, unnecessary route on other / other, paired losses, elapsed p50 p95, cost unavailable without invoice",
    "policy": "no postselection, single call, failures included, no follow-ups, no scheduling"
}
STEMS = {
    "boundary": [
        "前一场在{t}散会，后一场就从{t}开始，这算冲突么",
        "两段区间只共享一个端点，怎么判相交呀",
        "上课时间和上一个课的结束时间相同，程序里该写小于还是小于等于",
        "已知是同教室，{t}一门结束另一门开课，算撞课不",
        "前脚刚收尾后脚就开始，两个时段首尾相接如何判断",
    ],
    "containment": [
        "短课从头到尾都在长课里，为什么没报冲突",
        "讲座持续整天，中午那段自习完全被包含，该怎么写判断",
        "一段开始更早结束更晚，另一段嵌在中间，怎样判断交集",
        "一个时段包住另一个时段，单看开始点是否会漏报",
        "全天培训中插了个短会，短会开始和结束都落在培训期间，算法如何检出",
    ],
    "travel": [
        "时间表不冲突，换教室要{n}分钟，走得完吗",
        "两课中间只空五分钟，跑到东馆得{n}分钟，安排合理不",
        "下课后要跨楼赶场，空档如何计入步行时间",
        "前一节{t}结束，下一节在另一头，不考虑路程会不会迟到",
        "课程不交叉，可是走过去来不及，排课怎么算上这段",
    ],
    "and": [
        "检索时两项必须同时满足，是哪种逻辑",
        "只保留既能线上又能线下参加的讲座，该怎样组合条件",
        "搜索结果一条约束都不能少，多个条件怎么拼",
        "我不想匹配其中之一，筛选时全部都要符合",
        "查资料时要取两个结果集交集，应使用什么运算",
    ],
    "or": [
        "检索命中任意一个词就可以，该怎么连接",
        "筛选结果满足其一就行，逻辑符怎么选",
        "不要求全部匹配，至少命中一个条件就给我看",
        "两个查询取并集怎么写",
        "周末或晚上有空都可以，怎么让搜索符合任何一项就显示",
    ],
    "other": [
        "我没听明白那道题，能帮忙么",
        "能否帮我查余额",
        "怎么给照片调色",
        "课表题和检索题两道都不会，我没决定先问哪个",
        "我撤回求助，别再分析",
    ],
}

def cases():
    rows = []
    for label, stems in STEMS.items():
        for family, stem in enumerate(stems):
            for i, prefix in enumerate(["", "那个，", "同学问我，", "想确认一下：", "请讲讲，", "这题有点绕，", "我一直在想，", "帮忙看看，", "不太确定，", "换个问法，"]):
                text = prefix + stem.format(t=f"{8+i}:00", n=7+i) + "？"
                rows.append(dict(family=f"{label}-{family}", text=text, gold=label))
    random.Random(215).shuffle(rows)
    return rows

def digest():
    return hashlib.sha256(json.dumps([SPEC,cases()],sort_keys=True).encode()).hexdigest()

if __name__ == "__main__":
    print(len(cases()),digest())
