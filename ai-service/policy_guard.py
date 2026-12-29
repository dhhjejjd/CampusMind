from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

class PolicyGuardRequest(BaseModel):
    """These are categories computed by Java, never raw OCR or student records."""
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["leave", "eligibility", "space", "todo", "repair"]
    slots: dict[str, object]


class LeaveSlots(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reason: Literal["illness", "other"]
    exam: bool
    leaveDays: int = Field(ge=1, le=7)


class ScholarshipSlots(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    rankBand: Literal["top10", "top30", "other"]
    exceptionalEvidence: bool


def _unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate fields")
    return data


def _guard_result(status, clauses=(), proof=""):
    return {"status": status, "clauses": list(clauses), "needsProof": bool(proof), "proofReason": proof}


def _find_clause(index, query, title, *conditions):
    """Ranking selects candidates. Only the original text can establish applicability."""
    from datetime import date
    today = date.today()
    for hit in index.search_adaptive_v2(query, limit=8)["evidence"]:
        row = index.clauses.get(hit["clauseId"])
        if not row or any(row.get(k) != hit.get(k) for k in ("docId", "heading", "article", "text")):
            continue
        until = str(row.get("until") or "")
        if until and len(until) == 4:
            until += "-01-01"
        if (row.get("effectiveYear") or 0) > today.year or (until and date.fromisoformat(until) <= today):
            continue
        # Do not infer a proof requirement from an unrelated top-ranked passage.
        snippet = row["text"][:480]
        if len(snippet) < len(row["text"]) and "。" in snippet:
            snippet = snippet[:snippet.rindex("。") + 1]
        if (row["heading"].endswith(title) and row["article"] and
                all(part in snippet for part in conditions)):
            return {"clauseId": row["clauseId"], "title": row["heading"],
                    "article": row["article"], "snippet": snippet}
    return None


def _check_policy(slots):
    # The index contains only the verified public policy snapshot. Never consult
    # personal documents, a user-selected scope, a cloud model or a private graph.
    from policy_snapshot import policy_index
    index = policy_index()
    if isinstance(slots, ScholarshipSlots):
        rule = _find_clause(index, "本专科生国家奖学金申请 学习成绩排名 综合考评成绩排名 证明材料",
                            "本专科生国家奖学金评审办法", "前10%", "前30%", "证明材料须经学校审核盖章确认")
        if not rule:
            return _guard_result("no_match")
        proof = ""
        if slots.rankBand == "top30":
            proof = ("已声明有突出表现材料，请核对学校审核盖章。" if slots.exceptionalEvidence else
                     "前 30% 例外申请须有特别突出的表现，并提交经学校审核盖章的详细证明材料。")
        return _guard_result("matched", [rule], proof)

    if slots.reason == "illness":
        rule = _find_clause(index, "学生因病请假 病假 医院诊断 审批", "学生请假管理办法",
                            "因病请假", "二级甲等以上医院诊断", "病假三天以内，由所在学院辅导员审批",
                            "病假在三天以上至二周以内，经辅导员同意后报学院主管领导审批")
        proof = "病假须经二级甲等以上医院诊断，并经学院审核同意。"
    else:
        rule = _find_clause(index, "学生因事请假 事假 书面申请 证明材料", "学生请假管理办法",
                            "因事请假", "书面申请", "能证明请假理由的材料", "事假三天以内，由所在学院辅导员批准",
                            "事假在三天以上至二周以内，经辅导员同意后报学院主管领导审批")
        proof = "如按事假办理，须提交书面申请并附能证明请假理由的材料。"
    clauses = []
    reasons = []
    if rule:
        clauses.append(rule)
        if slots.leaveDays > 3:
            proof += "超过三天，请经辅导员同意后报学院主管领导审批。"
        else:
            proof += "三天以内请向所在学院辅导员办理。"
        reasons.append(proof)
    if slots.exam:
        defer = _find_clause(index, "学生因病等特殊情况不能参加正常的期末考试 缓考 书面申请 证明材料",
                             "本科生学籍管理规定", "须在考试前提出书面申请并提交相应的证明材料", "方可缓考")
        if defer:
            clauses.append(defer)
            reasons.append("缓考还须在考试前提出书面申请并提交相应证明材料。")
    if not clauses:
        return _guard_result("no_match")
    return _guard_result("matched", clauses, "甲校示例，实际以本校规定为准。" + "".join(reasons))
