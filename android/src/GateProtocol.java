package app.campusmind.mobile;

import java.io.IOException;
import org.json.JSONObject;

/** Only transient challenge payloads cross this interface. Never put codes in a URL. */
final class GateProtocol {
 final Api api;
 final String event;
 final boolean worker;
 GateProtocol(Api api,int event,boolean worker){
  if(event<=0)throw new IllegalArgumentException();
  this.api=api;this.event=Integer.toString(event);this.worker=worker;
 }
 static boolean validCode(String s){
  return s!=null && s.matches("[A-Za-z0-9_-]{43}");
 }
 static long remainingMs(JSONObject data,long started,long now){
  long from=data.optLong("serverTime",-1),until=data.optLong("validUntil",-1);
  if(from<=0||until<=from||until-from>30||data.optLong("validFrom")!=from||
      data.optLong("refreshAt")!=until||data.optLong("stopAt")<until||
      now<started||!"active".equals(data.optString("status")))return 0;
  // Server time is integral seconds. Withhold the last fractional second as well as transit time.
  return Math.max(0L,(until-from-1L)*1000L-(now-started));
 }
 static boolean open(JSONObject r){
  return "live".equals(r.optString("phase"))&&r.optLong("serverTime")>0&&
   r.optLong("serverTime")<r.optLong("stopAt")&&
   ("personal".equals(r.optString("mode"))||"public".equals(r.optString("mode")));
 }
 boolean displays(JSONObject r){return worker?"public".equals(r.optString("mode")):"personal".equals(r.optString("mode"));}
 JSONObject status()throws Exception{return api.post("/api/attendance/status","id",event);}
 JSONObject issue(JSONObject rule)throws Exception{
  if(!open(rule)||!displays(rule))throw new SecurityException();
  JSONObject x=api.post("/api/attendance/issue","id",event,"entrance",rule.getString("entrance"));
  if("waiting".equals(x.optString("status"))&&!x.has("code"))return x;
  if(!validCode(x.optString("code"))||!rule.getString("mode").equals(x.optString("mode"))||
     !rule.getString("entrance").equals(x.optString("entrance")))throw new IOException();
  return x;
 }
 JSONObject verify(JSONObject rule,String code)throws Exception{
  if(!validCode(code)||!open(rule)||displays(rule)||rule.getLong("serverTime")<rule.getLong("startAt"))throw new SecurityException();
  JSONObject x=api.post("/api/attendance/verify","id",event,"mode",rule.getString("mode"),
    "entrance",rule.getString("entrance"),"code",code);
  if(!("accepted".equals(x.optString("status"))||"already".equals(x.optString("status")))||
     x.optLong("receiptId")<=0||x.optLong("processed")<=0)throw new IOException();
  return x;
 }
 static String message(Exception ex){
  if(ex instanceof SecurityException)return "身份或入口授权已变化，请重新核对";
  if(ex instanceof Api.Rejected){
   String err=ex.getMessage();
   if(((Api.Rejected)ex).status==429)return "操作频繁，请稍后再试";
   if(err!=null)switch(err){
    case "无有效票":case "签到已关闭":case "当前入口不适用":case "签到尚未开始":
    case "投屏授权已撤销":case "签到用途不符":case "码已过期，请刷新":
    case "码已过期或场次、用途不符，请刷新":return err;
   }
   return "签到未获通过，请核对有效期、场次、入口和票据";
  }
  return "网络中断或服务未响应，结果待确认";
 }
}
