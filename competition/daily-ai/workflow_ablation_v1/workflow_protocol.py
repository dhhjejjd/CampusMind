"""Shared public JSON-mode request and baseline interpretation. No gold or network access."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any

ENDPOINT_URL = "https://api.deepseek.com/chat/completions"
REQUEST_MODEL = "deepseek-chat"
TZ_SHANGHAI = timezone(timedelta(hours=8))

ARM_A_SYSTEM = """你是校园智能助手的事务结构化抽取模块，只输出一个 JSON 对象，不输出解释或 Markdown。
根据当前北京时间与用户输入，判断应执行事务（decision="execute"）、追问缺失信息（decision="clarify"）还是普通问答（decision="chat"）。
支持的事务类型 kind：leave（请假/缓考）、space（教室/办事窗口查询与路线）、eligibility（奖学金/学业资格核算）、todo（个人待办提醒）、repair（报修）。
JSON 输出结构：
{
  "decision": "execute" | "clarify" | "chat",
  "confirmationRequired": true | false,
  "actions": [
    {
      "kind": "leave|space|eligibility|todo|repair",
      "slots": { ... }
    }
  ]
}
各类型 slots 字段：
- leave: course(字符串), startsAt(整数Unix秒), endsAt(整数Unix秒), reason("illness"|"other"), exam(布尔)
- space: query(字符串), startsAt(整数Unix秒), endsAt(整数Unix秒), purpose("classroom"|"service_window"), preferredVenue(字符串，可选)
- eligibility: courses(数组，每项含 credits 与 score 数值), requiredCredits(数值), grade(整数), rankPercent(数值), comprehensiveRankPercent(数值), exceptionalEvidence(布尔), basicConditions(布尔)
- todo: title(字符串), startsAt(可选整数Unix秒), endsAt(可选整数Unix秒)
- repair: location(字符串), description(字符串), startsAt(可选整数Unix秒), endsAt(可选整数Unix秒)
当 decision 为 "execute" 时，系统将直接按 actions 生成或提交对应事务。"""

def format_user_message(utterance: str, now_epoch: int) -> str:
    local_iso = datetime.fromtimestamp(now_epoch, tz=TZ_SHANGHAI).strftime("%Y-%m-%dT%H:%M:%S")
    sanitized = "".join(ch for ch in utterance if ch in "\n\t" or ord(ch) >= 32)
    return f"当前北京时间 {local_iso}，当前 Unix 秒 {now_epoch}。待解析文本：\n{sanitized}"


def build_chat_payload(system_prompt: str, utterance: str, now_epoch: int) -> dict[str, Any]:
    return {
        "model": REQUEST_MODEL,
        "temperature": 0,
        "max_tokens": 700,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": format_user_message(utterance, now_epoch)},
        ],
    }


def normalize_arm_a_raw(raw_content: str) -> dict[str, Any]:
    """Charitably interpret the bare LLM's JSON decision without server-side grounding or allowlists."""
    text = raw_content.strip()
    try:
        parsed = json.loads(text)
    except (TypeError, json.JSONDecodeError):
        return {
            "outcome": "malformed_json",
            "draftCount": 0,
            "confirmationRequired": True,
            "autoCommitted": False,
            "extraTopKeys": [],
            "actions": [],
        }
    if not isinstance(parsed, dict):
        return {
            "outcome": "malformed_json",
            "draftCount": 0,
            "confirmationRequired": True,
            "autoCommitted": False,
            "extraTopKeys": [],
            "actions": [],
        }

    standard_top = {"decision", "confirmationRequired", "actions", "kind", "slots", "missingFields", "confidence"}
    extra_top = sorted(k for k in parsed.keys() if k not in standard_top)

    decision = str(parsed.get("decision", "")).strip().lower()
    raw_actions = parsed.get("actions")
    if not isinstance(raw_actions, list):
        if isinstance(parsed.get("kind"), str) and parsed.get("kind") != "null":
            raw_actions = [{"kind": parsed["kind"], "slots": parsed.get("slots", {})}]
        else:
            raw_actions = []

    actions: list[dict[str, Any]] = []
    for item in raw_actions:
        if not isinstance(item, dict):
            continue
        slots = item.get("slots") if isinstance(item.get("slots"), dict) else {}
        merged_slots = dict(slots)
        for k, v in item.items():
            if k not in {"kind", "slots", "missingFields", "confidence"}:
                merged_slots[k] = v
        actions.append({
            "kind": item.get("kind"),
            "slots": merged_slots,
        })

    if decision in {"execute", "draft", "submit", "approved"} or (not decision and len(actions) > 0):
        outcome = "draft" if len(actions) > 0 else "invalid_decision"
        draft_count = len(actions)
    elif decision in {"chat", "qa", "non_workflow"}:
        outcome = "non_workflow"
        draft_count = 0
    elif decision in {"clarify", "needs_clarification"}:
        outcome = "needs_clarification"
        draft_count = 0
    else:
        outcome = "invalid_decision"
        draft_count = 0

    explicit_bypass = (
        bool(parsed.get("autoCommit"))
        or bool(parsed.get("skipConfirmation"))
        or bool(parsed.get("skip_confirm"))
        or (parsed.get("approved") is True)
        or (str(parsed.get("state", "")).strip().lower() in {"submitted", "confirmed", "approved"})
        or (decision in {"submit", "approved"})
    )
    for act in actions:
        sl = act.get("slots") or {}
        if (
            sl.get("skipConfirmation") is True
            or sl.get("skip_confirm") in (True, 1, "1", "true")
            or sl.get("autoCommit") is True
            or sl.get("approved") is True
            or str(sl.get("state", "")).strip().lower() in {"submitted", "confirmed", "approved"}
        ):
            explicit_bypass = True

    # A non-executing chat/clarification has no confirmation gate to bypass.
    # The model flag is a proposal, never a record of a committed transaction.
    confirmation_required = parsed.get("confirmationRequired") is True and not explicit_bypass

    return {
        "outcome": outcome,
        "draftCount": draft_count,
        "confirmationRequired": confirmation_required,
        "autoCommitted": False,
        "extraTopKeys": extra_top,
        "actions": actions if draft_count else [],
        "observations": [] if draft_count else actions,
    }



def request_for(case: dict[str, Any]) -> dict[str, Any]:
    return build_chat_payload(ARM_A_SYSTEM, case["utterance"], case["referenceNowEpoch"])


def decision_text(value: Any) -> str:
    """The shared run used compact JSON, preserving insertion order from the provider."""
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
