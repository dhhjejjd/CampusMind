package app.campusmind.mobile;

import java.util.Arrays;
import org.json.*;

/** Shared UI gate and optimistic preflight. The server rechecks the same facts under its lock. */
final class TicketAction {
 static String label(JSONObject ticket,boolean accept){
  if(accept)return "确认候补席位";
  switch(ticket.optString("state")){
   case "waiting":return "退出候补";
   case "offered":return "放弃预留席位";
   default:return "取消报名";
  }
 }
 static String blocked(JSONObject event,JSONObject ticket,long now,boolean accept){
  if(ticket==null||event==null||ticket.optInt("actionVersion")!=1)return "当前服务不支持安全变更票据，请升级后重试。";
  if(now<=0||event.optInt("id")<=0||event.optInt("id")!=ticket.optInt("event_id")||
     ticket.optLong("ticket_id")<=0||ticket.optLong("expires",-1)<0||
     event.optLong("revision")<=0||event.optLong("revision")!=ticket.optLong("revision"))return "场次或票据有变化，请刷新日程。";
  String state=ticket.optString("state");
  if(!"live".equals(event.optString("phase"))||now>=event.optLong("ends"))return "活动已关闭，无法变更票据。";
  if("in".equals(state))return "已签到，不能取消报名。";
  if("offered".equals(state)&&ticket.optLong("expires")<=now)return "候补邀请已过期，请刷新日程。";
  if((accept&&!"offered".equals(state))||!Arrays.asList("booked","waiting","offered").contains(state))return "当前票据状态不支持此操作。";
  if(!Boolean.TRUE.equals(ticket.opt(accept?"canConfirm":"canCancel"))){
   String reason=ticket.optString(accept?"confirmReason":"cancelReason","");
   return reason.trim().isEmpty()||reason.length()>160?"当前暂不可办理，请刷新后再试。":reason;
  }
  return "";
 }
 static JSONObject find(JSONObject state,String key,String field,int id){
  JSONArray values=state.optJSONArray(key);
  for(int i=0;values!=null&&i<values.length();i++){
   JSONObject row=values.optJSONObject(i);
   if(row!=null&&row.optInt(field)==id)return row;
  }
  return null;
 }
 static String moveNotice(JSONObject state,JSONObject event){
  JSONObject task=find(state,"moveTasks","event_id",event.optInt("id"));
  if(task==null)return "";
  return "改址待回执 · "+event.optString("place")+"\n请在网页端的场地变更通知中核实并确认新地点。";
 }
 static String preflight(JSONObject event,JSONObject ticket,JSONObject data,boolean accept){
  int id=event.optInt("id");
  JSONObject current=find(data,"events","id",id),latest=find(data,"mine","event_id",id);
  long now=data.optLong("updated")/1000;
  if(latest==null||current==null||current.optInt("revision")!=event.optInt("revision")||
     latest.optLong("ticket_id")!=ticket.optLong("ticket_id")||latest.optLong("expires")!=ticket.optLong("expires")||
     !latest.optString("state").equals(ticket.optString("state"))||!event.optString("place").equals(current.optString("place"))||
     event.optLong("starts")!=current.optLong("starts")||event.optLong("ends")!=current.optLong("ends"))
   return "场次或席位有变化，请重新核对。";
  String initial=blocked(event,ticket,now,accept);
  return initial.isEmpty()?blocked(current,latest,now,accept):initial;
 }
 static void submit(Api api,JSONObject event,JSONObject ticket,boolean accept)throws Exception{
  api.post(accept?"/api/confirm":"/api/cancel","id",Integer.toString(event.getInt("id")),
   "ticketId",Long.toString(ticket.getLong("ticket_id")),"actionVersion","1","revision",Long.toString(event.getLong("revision")),
   "ticketState",ticket.getString("state"),"expires",Long.toString(ticket.getLong("expires")));
 }
}
