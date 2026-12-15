"""Campus Agent tools, JSON-RPC over UTF-8 stdio. Credentials belong to one account."""
import base64
import json
import os
import sys
from urllib import error, parse, request

BASE = os.environ["CAMPUS_BASE"].rstrip("/")
TOKEN = os.getenv("CAMPUS_TOKEN")
if not TOKEN:
    form=parse.urlencode({"user":os.environ["CAMPUS_USER"],"password":os.environ["CAMPUS_PASSWORD"]}).encode()
    with request.urlopen(request.Request(BASE+"/api/auth/login",data=form),timeout=8) as response:
        TOKEN=json.load(response)["token"]
def api(path, form=None):
    body = None if form is None else parse.urlencode(form).encode()
    req = request.Request(BASE + "/api/" + path, data=body, headers={"Authorization": "Bearer " + TOKEN, "X-Campus-Grant":os.getenv("CAMPUS_GRANT","")})
    try:
        with request.urlopen(req, timeout=8) as response:
            return json.load(response)
    except error.HTTPError as exc:
        raise ValueError(json.load(exc).get("error", str(exc.code))) from exc

def activities():
    fields = ("id", "title", "place", "phase", "starts", "ends", "booked", "waiting", "arrived")
    return [{k: row[k] for k in fields} for row in api("state")["events"]]

def receipts():
    state = api("state")
    if "changes" not in state:
        raise ValueError("仅社团或校方可查看换场批次")
    return state["changes"]

def submit(event, place):
    return api("venueRequest?id=" + str(event), {"place": place})

def remind(event, batch):
    return api("venueRemind?id=" + str(event), {"batch": batch})

def compare(event, needs):
    return api("venueCompare?" + parse.urlencode({"id":event,"needs":needs}))

def preview(event, venue, needs):
    return api("venuePreview?id="+str(event), {"venue":venue,"needs":needs})

def submit_preview(event, preview):
    return api("venueSubmit?id="+str(event), {"preview":preview})

def attendance_status(event):
    status=api("attendance/status", {"id":event})
    return {key:status[key] for key in ("phase","mode","entrance","serverTime","showAt","startAt","stopAt","receipt","entries") if key in status}

def accommodation_draft(event, category):
    if category not in ("忘带设备","无障碍需求","网络异常"):
        raise ValueError("请选择忘带设备、无障碍需求或网络异常")
    current=attendance_status(event)
    return {"stage":"仅草稿","event":event,"entrance":current["entrance"],"reason":category,"next":"请在入口向获授权的工作人员出示本草稿并核对本人票据。"}

TOOLS = {
    "attendance_status": ("查询本人签到结果或授权入口统计。",{"event":"integer"},attendance_status),
    "attendance_accommodation_draft": ("起草现场协助说明，由现场工作人员核对。",{"event":"integer","category":"string"},accommodation_draft),
    "compare_venues": ("按活动时段、开放容量及逗号分隔的设备需求比较已建档场地，返回限制原因。", {"event":"integer","needs":"string"},compare),
    "preview_move": ("预览换场影响人数与当前占位，返回五分钟有效的预览编号。", {"event":"integer","venue":"string","needs":"string"},preview),
    "submit_preview": ("在用户确认预览后提交申请，校方复核后生效。", {"event":"integer","preview":"string"},submit_preview),
    "activities": ("查询当前身份可见活动、地点及人数。", {}, activities),
    "change_receipts": ("查询可见换场批次、批准状态和回执人数。", {}, receipts),
    "request_move": ("用社团身份申请换场。申请后由校方在管理端批准。", {"event":"integer","place":"string"}, submit),
    "remind_pending": ("向指定变更批次中仍在册且尚未确认者发送一次提醒。", {"event":"integer","batch":"string"}, remind),
}
def dispatch(method, params):
    if method == "initialize":
        return {"protocolVersion":"2025-06-18","capabilities":{"tools":{}},"serverInfo":{"name":"zhixing-campus","version":"1.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools":[{"name":name,"description":desc,"inputSchema":{"type":"object","properties":{k:{"type":v} for k,v in fields.items()},"required":list(fields),"additionalProperties":False}} for name,(desc,fields,_) in TOOLS.items()]}
    if method != "tools/call":
        raise KeyError(method)
    try:
        _, fields, fn = TOOLS[params["name"]]
        args = params.get("arguments", {})
        if set(args) != set(fields) or any(type(args[k]) is not (int if t=="integer" else str) for k,t in fields.items()):
            raise ValueError("参数与工具定义不符")
        result = fn(**args)
        return {"content":[{"type":"text","text":json.dumps(result,ensure_ascii=False)}]}
    except (ValueError, KeyError, OSError) as exc:
        return {"isError":True,"content":[{"type":"text","text":str(exc)}]}

def main():
    for line in sys.stdin.buffer:
        msg = {}
        try:
            msg = json.loads(line)
            if "id" not in msg:
                continue
            response = {"result":dispatch(msg["method"],msg.get("params",{}))}
        except (ValueError, KeyError, TypeError) as exc:
            response = {"error":{"code":-32601 if isinstance(exc,KeyError) else -32600,"message":str(exc)}}
        response.update(jsonrpc="2.0",id=msg.get("id"))
        print(json.dumps(response), flush=True)

if __name__ == "__main__":
    main()
