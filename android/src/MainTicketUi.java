package app.campusmind.mobile;
import android.app.*;
import android.content.Intent;
import android.provider.CalendarContract;
import android.widget.*;
import android.os.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.view.*;
import android.text.InputType;
import java.util.*;
import java.util.concurrent.*;
import java.text.*;
import org.json.*;


final class MainTicketUi {
 final Main m;
 MainTicketUi(Main owner){this.m=owner;}
 void calendar(JSONObject original){
  m.job(()->{
   JSONObject latest=m.api.get("/api/state");
   JSONArray events=latest.getJSONArray("events");
   JSONObject found=null;
   for(int i=0;i<events.length();i++){
    JSONObject e=events.getJSONObject(i);
    if(e.getInt("id")==original.getInt("id"))found=e;
   }
   final JSONObject e=found;
   return ()->{
    m.state=latest;
    if(e==null||e.optInt("public_catalog",1)==0||!"live".equals(e.optString("phase"))||
       e.optLong("ends")<=latest.optLong("updated")/1000||e.optLong("revision")!=original.optLong("revision")){
     m.home();m.note("场次有变化，请重新查看");return;
    }
    new AlertDialog.Builder(m).setTitle("交给系统日历？")
     .setMessage(e.optString("title")+" · "+CampusProfile.current().venue(e.optString("place"))+"\n"+m.stamp(e.optLong("starts"))+"\n仅传递标题、地点和起止时间。请在日历内核对并保存。改址后需自行更新。")
     .setNegativeButton("取消",null).setPositiveButton("打开日历",(d,w)->{
      Intent intent=new Intent(Intent.ACTION_INSERT,CalendarContract.Events.CONTENT_URI)
       .putExtra(CalendarContract.Events.TITLE,e.optString("title"))
       .putExtra(CalendarContract.Events.EVENT_LOCATION,CampusProfile.current().venue(e.optString("place")))
       .putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME,e.optLong("starts")*1000L)
       .putExtra(CalendarContract.EXTRA_EVENT_END_TIME,e.optLong("ends")*1000L);
      try{m.startActivity(intent);}catch(android.content.ActivityNotFoundException|SecurityException ex){m.note("没有可用的日历应用，请手动记录时间");}
     }).show();
   };
  });
 }

 void reminders(){
  m.job(()->{
   JSONObject data=m.api.get("/api/todo");
   JSONArray tasks=data.getJSONArray("tasks");long now=data.getLong("now");
   return ()->{
    m.detail=true;m.page("我的提醒");m.notice.controls(m.col);
    if(tasks.length()==0)m.text("暂时没有个人提醒",16,m.GRAY);
    for(int i=0;i<tasks.length();i++){
     JSONObject t=tasks.optJSONObject(i);
     m.text((t.optLong("due_at")<=now?"已到时 · ":"")+m.stamp(t.optLong("due_at")),14,m.BRAND);
     m.text(t.optString("title"),18,m.INK);
    }
    m.button("刷新提醒",m::reminders);m.button("返回日程",m::home);
   };
  });
 }

 void manage(JSONObject e,JSONObject ticket,boolean accept){
  if(m.working||m.ticketConfirm!=null)return;
  Api origin=m.api;
  LinearLayout source=m.col;
  String label=TicketAction.label(ticket,accept);
  m.ticketConfirm=new AlertDialog.Builder(m).setTitle(label+"？")
   .setMessage(e.optString("title")+"\n"+CampusProfile.current().venue(e.optString("place"))+" · "+m.stamp(e.optLong("starts"))+
     (accept?"\n确认后将占用一个正式席位。":"\n取消后可能失去队伍资格，名额也可能立即递补给他人。"))
   .setNegativeButton("返回",null).setPositiveButton(label,(d,w)->{
    if(m.working||d!=m.ticketConfirm||m.api!=origin||m.col!=source)return;
    m.job(()->{
     JSONObject data=origin.get("/api/state");
     String reason=TicketAction.preflight(e,ticket,data,accept);
     if(!reason.isEmpty())return ()->{m.state=data;m.tab=3;m.home();m.note(reason);};
     String feedback;
     try{TicketAction.submit(origin,e,ticket,accept);feedback=label+"已处理，请核对最新日程。";}
     catch(Api.Rejected rejected){feedback="场次或席位可能已变化，本次操作未获通过。请核对日程。";}
     catch(SecurityException denied){throw denied;}
     catch(Exception unknown){feedback="提交结果未确认，请核对最新票据。未自动重试。";}
     String result=feedback;
     JSONObject updated=origin.get("/api/state");
     return ()->{if(m.api==origin&&m.col==source){m.state=updated;m.tab=3;m.home();m.note(result);}};
    });
   }).create();
  m.ticketConfirm.setOnDismissListener(d->{if(d==m.ticketConfirm)m.ticketConfirm=null;});
  m.ticketConfirm.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);m.ticketConfirm.show();
 }

 void renderPending(){
  String uid=m.me.optString("user");
  List<ResumeTasks.Task> tasks=ResumeTasks.pending(uid,m.state);
  if(tasks.isEmpty())return;
  m.text("需要你核对 · "+tasks.size()+" 项",17,m.BRAND);
  for(ResumeTasks.Task row:tasks){
   m.text(row.title+" · "+CampusProfile.current().venue(row.place),16,m.INK);
   String hint=row.notice>0?"活动开始 "+m.stamp(row.starts):"席位保留至 "+m.stamp(row.due());
   m.button(row.label()+" · "+hint,()->resumeTask(row));
  }
 }

 void resumeTask(ResumeTasks.Task row){
  if(!m.isStudent()||!m.foreground||m.working)return;
  final Api origin=m.api;
  final String uid=m.me.optString("user");
  final LinearLayout source=m.col;
  final int epoch=m.readSerial;
  m.job(()->{
   JSONObject latest;
   try{latest=ResumeTasks.read(origin,uid);}
   catch(SecurityException denied){return ()->{if(m.api==origin){m.login(false);m.note("身份已变更，请重新登录。");}};}
   catch(Exception unavailable){return ()->m.note("未能核对最新安排，请检查网络后再试。未提交任何操作。");}
   return ()->{
    if(!m.foreground||epoch!=m.readSerial||m.api!=origin||m.col!=source||!m.isStudent())return;
    m.state=latest;
    if(!ResumeTasks.current(uid,row,latest)){
     m.tab=3;m.home();
     m.note(row.notice>0&&TicketAction.acknowledged(latest,row.id,row.notice)?
      "其他设备已确认，已同步回执。":"待办已变化，请查看最新日程。");
     return;
    }
    show(TicketAction.find(latest,"events","id",row.id));
   };
  });
 }

 void acknowledgeMove(JSONObject e,String choice){
  if(m.working||m.ticketConfirm!=null||!m.isStudent()||!TicketAction.sameMove(m.state,m.state,e))return;
  final Api origin=m.api;
  final LinearLayout source=m.col;
  final JSONObject displayed=m.state;
  final int epoch=m.readSerial,id=e.optInt("id");
  final String uid=m.me.optString("user");
  final ResumeTasks.Task task=ResumeTasks.move(uid,displayed,id);
  if(task==null){m.note("票据或场次已变化，请刷新日程。");return;}
  m.ticketConfirm=new AlertDialog.Builder(m).setTitle(ResumeTasks.label(choice))
   .setMessage(e.optString("title")+"\n"+m.stamp(e.optLong("starts"))+" · "+CampusProfile.current().venue(e.optString("place"))+
    "\n仅向组织者反馈，发送后不能更改。不会签到、退票或安排替代。已添加的系统日历需自行更新。")
   .setNegativeButton("返回",null).setPositiveButton("发送回执",(dialog,which)->{
    if(m.working||!m.foreground||dialog!=m.ticketConfirm||m.api!=origin||m.col!=source||m.readSerial!=epoch)return;
    m.job(()->{
     final JSONObject updated;
     try{updated=ResumeTasks.answer(origin,task,choice,()->m.readSerial==epoch);}
     catch(java.io.IOException interrupted){
      return ()->{
       if(m.readSerial==epoch&&m.foreground&&m.api==origin&&m.col==source)
        m.note("结果待核对。恢复网络后请刷新日程，查看最新答复。");
      };
     }
     return ()->{
      if(m.readSerial!=epoch||!m.foreground||m.api!=origin||m.col!=source)return;
      m.state=updated;m.tab=3;m.home();
      String saved=ResumeTasks.reply(updated,task);
      m.note(saved.isEmpty()?"未查到答复，请查看最新日程。":
       (saved.equals(choice)?"已核对答复 · ":"已保留先前答复 · ")+ResumeTasks.label(saved));
     };
    });
   }).create();
  m.ticketConfirm.setOnDismissListener(dialog->{if(dialog==m.ticketConfirm)m.ticketConfirm=null;});
  m.ticketConfirm.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);m.ticketConfirm.show();
 }

 void posterSearch(){
  if(!m.foreground||!m.isStudent())return;
  m.detail=true;
  m.page("从海报找活动");
  m.text("拍下海报或选择图片，框选标题并提取文字。也可直接输入标题关键词。",16,m.INK);
  EditText words=m.field("核对活动标题或关键词",false);
  words.setSingleLine(false);words.setMaxLines(5);
  words.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(500)});
  TextView status=m.text("只在本机匹配标题，场次时间与地点以校园最新信息为准。",14,m.GRAY);
  status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  HelpCapture capture=m.poster=new HelpCapture(m,m.col,words,status);
  capture.verified();
  LinearLayout matches=new LinearLayout(m);matches.setOrientation(LinearLayout.VERTICAL);
  words.addTextChangedListener(new android.text.TextWatcher(){
   public void beforeTextChanged(CharSequence t,int a,int b,int c){}
   public void onTextChanged(CharSequence t,int a,int b,int c){matches.removeAllViews();}
   public void afterTextChanged(android.text.Editable t){}
  });
  m.button("查找最新场次",()->{
   String draft=words.getText().toString();
   if(PosterMatch.normalize(draft).length()<2){words.setError("请至少输入两个标题文字");return;}
   Api origin=m.api;int epoch=m.readSerial;
   matches.removeAllViews();
   m.job(()->{
    JSONObject fresh=origin.get("/api/state");
    List<JSONObject> options=PosterMatch.matches(fresh.getJSONArray("events"),fresh.getLong("updated")/1000,draft);
    return ()->{
     if(epoch!=m.readSerial||m.poster!=capture||origin!=m.api||!m.foreground||!m.isStudent()||!draft.contentEquals(words.getText()))return;
     m.state=fresh;
     status.setText(options.isEmpty()?"未找到公开场次。请核对错字，或只保留标题关键词。":
       "找到 "+options.size()+" 场。"+(options.size()>8?"仅展示最前 8 场，可继续缩小范围。":"")+"点选核对日程，不会自动报名。");
     for(JSONObject e:options.subList(0,Math.min(8,options.size()))){
      Button row=new Button(m);row.setAllCaps(false);row.setSingleLine(false);
      row.setMinHeight(m.dp(56));row.setTextSize(16);row.setTextColor(m.INK);
      row.setText(e.optString("title")+"\n"+m.stamp(e.optLong("starts"))+" · "+CampusProfile.current().venue(e.optString("place"))+" · 核对日程");
      row.setOnClickListener(v->{if(!m.working&&m.poster==capture&&draft.contentEquals(words.getText()))checkSchedule(e,row);});
      matches.addView(row,new LinearLayout.LayoutParams(-1,-2));
     }
    };
   });
  });
  m.col.addView(matches);
  PeerPage.secondary(m.button("返回发现",m::home));
 }

 void checkSchedule(JSONObject original){checkSchedule(original,null);}

 void checkSchedule(JSONObject original,View selectedRow){
  LinearLayout source=m.col;
  if(!m.foreground||!m.isStudent())return;
  Api origin=m.api;int epoch=m.readSerial;
  PlanApi client=new PlanApi(origin,m.me.optString("user"));
  m.job(()->{
   PlanApi.Snapshot current=client.read();
   JSONObject event=TicketAction.find(current.state,"events","id",original.optInt("id"));
   return ()->{
    if(epoch!=m.readSerial||origin!=m.api||!m.foreground||!m.isStudent()||source!=m.col
        ||(selectedRow!=null&&!selectedRow.isAttachedToWindow()))return;
    m.state=current.state;
    if(!ScheduleCheck.unchanged(original,event,current.now)){
     m.home();m.note("场次已变化，请重新选择并核对。");return;
    }
    show(event,current);
   };
  });
 }

 void show(JSONObject e){show(e,null);}

 void show(JSONObject e,PlanApi.Snapshot current){
  m.detail=true;m.page(e.optString("title"));
  m.text(CampusProfile.current().venue(e.optString("place")),21,m.BRAND);m.text(m.stamp(e.optLong("starts"))+" — "+m.stamp(e.optLong("ends")),16,m.INK);
  m.text("名额 "+e.optInt("capacity")+" 人 · 已确认 "+e.optInt("booked")+" 人",16,m.GRAY);
  m.text("报名截止 "+m.stamp(e.optLong("deadline"))+"  "+m.ticket(e),16,m.GRAY);
  if(m.isStudent()&&ScheduleCheck.visible(e,m.state.optLong("updated")/1000)){
   if(current!=null){
    List<String> notes=ScheduleCheck.warnings(current,e);
    m.text(notes.isEmpty()?"已核对的活动没有重叠":String.join("\n",notes),16,notes.isEmpty()?m.INK:0xff924012);
    m.text(m.stamp(current.now)+" 核对 · 仅含校园计划与有效票，不含系统日历和实际路程。",14,m.GRAY);
   }
   PeerPage.secondary(m.button(current==null?"检查日程冲突":"重新核对日程",()->checkSchedule(e)));
  }
  if("student".equals(m.me.optString("role"))&&m.ticket(e).isEmpty()&&e.optLong("register_at")<=m.state.optLong("updated")/1000&&e.optLong("deadline")>m.state.optLong("updated")/1000)
   m.button("报名或加入候补",()->new AlertDialog.Builder(m).setTitle("确认参加？").setMessage(e.optString("title")+"\n名额已满时将加入候补，以服务端状态为准。").setNegativeButton("取消",null).setPositiveButton("确认", (d,w)->m.job(()->{
    m.api.post("/api/join","id",e.optString("id"));
    JSONObject updated=m.api.get("/api/state");return ()->{m.state=updated;m.tab=3;m.home();};
   })).show());
  if("student".equals(m.me.optString("role"))){
   String move=TicketAction.moveNotice(m.state,e);
   if(!move.isEmpty()){
    String place=e.optString("place");
    m.text(move.replace(place,CampusProfile.current().venue(place)),16,0xff924012);
    if(m.isStudent()&&ResumeTasks.move(m.me.optString("user"),m.state,e.optInt("id"))!=null){
     String directions=TicketAction.find(m.state,"moveTasks","event_id",e.optInt("id")).optString("directions");
     if(!directions.isEmpty())m.text(directions,16,m.INK);
     m.text("仅记录答复，不会退票、签到或安排替代。",15,m.GRAY);
     for(String choice:new String[]{"ack","decline","help"})
      m.button(ResumeTasks.label(choice),()->acknowledgeMove(e,choice));
    }else if(m.isStudent()){
     JSONObject saved=TicketAction.find(m.state,"moveReceipts","event_id",e.optInt("id"));
     if(saved!=null)m.text("换场已答复 · "+ResumeTasks.label(saved.optString("choice")),16,m.INK);
    }
   }
   JSONObject t=TicketAction.find(m.state,"mine","event_id",e.optInt("id"));
   if(t!=null){
    String st=t.optString("state");
    if("in".equals(st)||"booked".equals(st)){
     m.button("in".equals(st)?"查看回执":"电子票与签到",()->m.entry(e,false));
     m.roundLink(e);
    }
    if("offered".equals(st)){
     m.text("候补确认截止 "+m.stamp(t.optLong("expires")),16,m.BRAND);
     String reason=TicketAction.blocked(e,t,m.state.optLong("updated")/1000,true);
     if(reason.isEmpty())m.button(TicketAction.label(t,true),()->manage(e,t,true));
     else if(!reason.equals(TicketAction.blocked(e,t,m.state.optLong("updated")/1000,false)))m.text(reason,15,m.GRAY);
    }
    if(!"in".equals(st)){
     String reason=TicketAction.blocked(e,t,m.state.optLong("updated")/1000,false);
     if(reason.isEmpty()){
      long stop="offered".equals(st)?Math.min(t.optLong("expires"),e.optLong("ends")):e.optLong("ends");
      m.text("办理截止 "+m.stamp(stop)+" 前，以服务端复核为准。",14,m.GRAY);
      m.button(TicketAction.label(t,false),()->manage(e,t,false)).setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff873526));
     }else m.text(reason,15,m.GRAY);
    }
   }
  }else if("gate".equals(m.me.optString("role"))&&e.optBoolean("can_checkin"))m.button("核验与入口统计",()->m.entry(e,true));
  m.button("添加到系统日历",()->calendar(e));
  m.button("返回",m::home);
 }

}
