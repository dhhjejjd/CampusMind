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


final class MainTodayUi {
 final Main m;
 MainTodayUi(Main owner){this.m=owner;}
 void leavePoster(){if(m.poster!=null){m.poster.close();m.poster=null;}}

 boolean isStudent(){
  return m.api!=null&&ChatTurn.supported(m.me)&&"student".equals(m.me.opt("role"));
 }

 void stopReading(){
  m.readSerial++;
  m.reading=false;
  m.ticker.removeCallbacks(m.reread);
  m.syncStatus=null;resetCard();
 }

 void readToday(){
  m.ticker.removeCallbacks(m.reread);
  if(!m.foreground||!isStudent()||m.tab!=0||m.detail||m.syncStatus==null)return;
  if(m.reading)return;
  if(m.working){m.ticker.postDelayed(m.reread,1000L);return;}
  m.reading=true;
  final int revision=++m.readSerial;
  final LinearLayout target=m.col;
  final Api current=m.api;
  final PlanApi plans=new PlanApi(current,m.me.optString("user"));
  final PeerApi appointments=new PeerApi(current,m.me.optString("user"));
   EdgeRoute.Decision route=EdgeRoute.decide("今日行程与票夹",true);
   m.syncStatus.setText("正在核对网页计划与票夹 · "+EdgeRoute.label(route));
  final long started=SystemClock.elapsedRealtime();
  m.io.execute(()->{
   if(revision!=m.readSerial)return;
   Today result=null;
   boolean sessionChanged=false;
   PeerApi.Snapshot snapshot=null;
   if(revision==m.readSerial)try{snapshot=appointments.appointments();}
   catch(SecurityException denied){sessionChanged=true;}
   catch(Exception unavailable){/* An incomplete round cannot replace an earlier one. */}
   final PeerApi.Snapshot peer=snapshot;
   if(!sessionChanged&&revision==m.readSerial)try {result=new Today(plans.read());}
   catch(SecurityException denied){sessionChanged=true;}
   catch(Exception offline){/* Leave the last complete view intact. */}
   final long received=SystemClock.elapsedRealtime();
   final Today update=result;
   final boolean denied=sessionChanged;
   m.runOnUiThread(()->{
    if(m.isDestroyed()||m.isFinishing()||current!=m.api||target!=m.col||revision!=m.readSerial||!m.foreground)return;
    m.reading=false;
    if(denied){m.login(false);m.note("身份已改变，请重新登录核对。");return;}
    if(m.working){m.ticker.postDelayed(m.reread,1000L);return;}
    // Publish this round exactly once, after both reads and the current page guard.
    long dispatched=SystemClock.elapsedRealtime();
    HomeCard.Round round=HomeCard.combine(peer,update,m.today,m.state,m.lastPeerTime,
      dispatched-started,dispatched-received);
    if(round==null){
     m.syncError=m.today==null?"本轮未能读取行程，请检查网络后重试。":"本轮同步未完成 · 显示上次记录，请检查网络后重试。";
     updateCard();m.syncStatus.setText(m.syncError);m.syncStatus.setTextColor(0xff924012);
     m.ticker.postDelayed(m.reread,60000L);
     return;
    }
    boolean changed=m.today!=null&&m.today.snapshot.revision!=update.snapshot.revision;
    m.awaitingPeer=round.held;m.lastPeerTime=peer.now;
    m.dailyPick=null;m.today=update;m.state=update.snapshot.state;m.syncError="";
    m.notice.plan(update);
    updateCard();
    m.syncStatus.setTextColor(m.GRAY);
    m.syncStatus.setText((changed?"计划已更新。":"")+"推理源 · "+EdgeRoute.label(route)+" · 停留首页每 60 秒更新，后台不保证提醒。");
    m.ticker.postDelayed(m.reread,round.refreshAfterMs);
    // Optional suggestion must not delay publication of the verified snapshot.
    m.io.execute(()->{
     try{
      JSONArray picks=current.get("/api/student-chat?view=today&paused=1").getJSONArray("picks");
      JSONObject pick=picks.optJSONObject(0);
      if(pick==null)return;
      JSONObject event=TicketAction.find(update.snapshot.state,"events","id",pick.optInt("id"));
      if(event==null||event.optLong("starts")!=pick.optLong("epoch"))return;
      m.runOnUiThread(()->{
       if(current!=m.api||target!=m.col||revision!=m.readSerial||!m.foreground||m.today!=update)return;
       m.dailyPick=event;updateTodayCards();
      });
     }catch(Exception unavailable){ /* Keep the verified next event. */ }
    });
   });
  });
 }

 void resetCard(){
  m.confirmChangedAction=false;m.targetId=m.targetVersion=0;
  m.change=m.impact=m.detailsText=null;m.primary=m.expand=m.peerReminder=null;m.details=null;m.card=null;
  m.dailyPick=null;
  m.copilotTimeTitle=m.copilotTimeDetail=m.copilotConflictTitle=m.copilotConflictDetail=null;
  m.copilotPendingTitle=m.copilotPendingDetail=m.copilotReviewTitle=m.copilotReviewDetail=null;
  m.copilotTimeAction=m.copilotConflictAction=m.copilotPendingAction=m.copilotReviewAction=null;
 }

 void updateCard(){
  if(m.primary==null)return;
  String uid=m.me==null?"":m.me.optString("user");
  JSONObject data=m.state==null?new JSONObject():m.state;
  Today valid=m.today!=null&&(m.state==null||m.state==m.today.snapshot.state)?m.today:null;
  HomeCard fresh=HomeCard.choose(uid,data,valid,m.awaitingPeer,!m.syncError.isEmpty(),m::stamp);
  JSONObject next=fresh.action==HomeCard.Action.NEXT?valid.next:null;
  long id=next!=null?next.optLong("id"):0,version=next!=null?next.optLong("revision"):0;
  if(m.card!=null&&(!m.card.sameAction(fresh)||m.targetId!=id||m.targetVersion!=version)){
   m.confirmChangedAction|=m.primary.isFocused()||m.primary.isAccessibilityFocused()||m.primary.isPressed();
  }
  m.card=fresh;m.targetId=id;m.targetVersion=version;
  m.change.setText(HomeCard.brief(m.card.change,16));
  String impact=m.card.impact;
  if(m.card.task!=null&&m.card.task.notice>0)
   impact="改至"+CampusProfile.current().venue(m.card.task.place)+" · "+m.card.task.title;
  m.impact.setText(HomeCard.brief(impact,36));
  m.primary.setText(m.card.label);
  StringBuilder info=new StringBuilder();
  if(!m.syncError.isEmpty())info.append("以下是上次记录，请联网后核对。\n");
  if(m.card.task!=null||m.card.action==HomeCard.Action.REVIEW)info.append(impact).append('\n');
  if(valid!=null&&valid.next!=null){
   JSONObject e=valid.next;
   info.append("下一场 · ").append(e.optString("title")).append('\n').append(valid.status)
    .append(" · ").append(m.stamp(e.optLong("starts"))).append(" · ").append(CampusProfile.current().venue(e.optString("place"))).append('\n');
  }
  int waiting=ResumeTasks.pending(uid,data).size();
  if(waiting>0)info.append("日程中有 ").append(waiting).append(" 项待核对。\n");
  if(valid!=null)info.append("上次同步 · ").append(m.stamp(valid.snapshot.now)).append(" 北京时间\n");
  info.append("回到首页或返回前台时核对，停留首页每 60 秒更新。后台不保证提醒。");
  m.detailsText.setText(info);
  updateTodayCards();
  showReminder();
 }

 void primaryAction(){
  if(!isStudent()||!m.foreground||m.tab!=0||m.detail||m.card==null)return;
  if(m.reading){m.note("正在核对行程，请稍候。");return;}
  if(m.confirmChangedAction){
   m.confirmChangedAction=false;
   String message="安排刚刚更新，请核对后再点「"+m.card.label+"」。";
   m.note(message);m.primary.announceForAccessibility(message);return;
  }
  switch(m.card.action){
   case TASK:m.resumeTask(m.card.task);break;
   case PEER:m.openPeers();break;
   case REVIEW:openPlan();break;
   case NEXT:
    if(m.today==null||m.today.snapshot.state!=m.state||m.today.next==null||!m.syncError.isEmpty()){
     m.note("请稍候，正在核对行程。");readToday();return;
    }
    m.show(m.today.next);break;
   case REFRESH:readToday();break;
   case DISCOVER:m.tab=1;m.home();break;
  }
 }

 void nextCard(){
  m.change=m.text("",21,m.INK);
  m.impact=m.text("",16,m.GRAY);
  m.primary=m.button("",m::primaryAction);
  m.syncStatus=m.text(m.syncError.isEmpty()?"停留首页每 60 秒更新，后台不保证提醒。":m.syncError,14,m.syncError.isEmpty()?m.GRAY:0xff924012);
  m.syncStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  m.expand=m.button("展开详情与更多服务",()->{
   boolean open=m.details.getVisibility()!=View.VISIBLE;
   m.details.setVisibility(open?View.VISIBLE:View.GONE);
   m.expand.setText(open?"收起详情与更多服务":"展开详情与更多服务");
   m.expand.announceForAccessibility(open?"已展开，可向下查看":"已收起");
  });
  PeerPage.secondary(m.expand);
  LinearLayout outer=m.col;
  m.details=new LinearLayout(m);m.details.setOrientation(LinearLayout.VERTICAL);m.details.setVisibility(View.GONE);
  m.col.addView(m.details,new LinearLayout.LayoutParams(-1,-2));m.col=m.details;
  m.detailsText=m.text("",15,m.GRAY);
  m.peerReminder=PeerPage.secondary(m.button("核对预约",m::openPeers));
  PeerPage.secondary(m.button("学习求助与进展",m::openHelp));
  PeerPage.secondary(m.button("我的计划",m::openPlan));
  PeerPage.secondary(m.button("票夹与签到",()->{m.tab=3;m.home();m.refresh();}));
  PeerPage.secondary(m.button("我的隐私库",()->{m.detail=true;m.inLibrary=true;Library.open(m,m.api,m::home);}));
  PeerPage.secondary(m.button("重新同步",m::readToday));
  m.col=outer;
  updateCard();
  buildTodayCards();
  updateTodayCards();
 }

 TextView[] copilotCard(String label,Runnable action,Button[] buttonOut){
  LinearLayout outer=m.col;LinearLayout card=new LinearLayout(m);card.setOrientation(LinearLayout.VERTICAL);
  card.setPadding(m.dp(12),m.dp(10),m.dp(12),m.dp(10));
  GradientDrawable bg=new GradientDrawable();bg.setCornerRadius(m.dp(14));bg.setColor(0xffffffff);bg.setStroke(m.dp(1),0xffdedad4);
  card.setBackground(bg);m.col.addView(card,new LinearLayout.LayoutParams(-1,-2));
  m.col=card;m.text(label,13,m.BRAND);
  TextView title=m.text("",17,m.INK);
  TextView detail=m.text("",14,m.GRAY);
  Button button=PeerPage.secondary(m.button("",action));buttonOut[0]=button;
  m.col=outer;return new TextView[]{title,detail};
 }

 void buildTodayCards(){
  if(m.copilotTimeTitle!=null||!isStudent())return;
  Button[] b=new Button[1];
  TextView[] time=copilotCard("时间窗推荐",()->{if(m.dailyPick!=null)m.show(m.dailyPick);else if(m.today!=null&&m.today.next!=null)m.show(m.today.next);else{m.tab=1;m.home();}},b);
  m.copilotTimeTitle=time[0];m.copilotTimeDetail=time[1];m.copilotTimeAction=b[0];
  TextView[] conflict=copilotCard("冲突预警",m::openPlan,b);
  m.copilotConflictTitle=conflict[0];m.copilotConflictDetail=conflict[1];m.copilotConflictAction=b[0];
  TextView[] pending=copilotCard("待确认通知",()->{
   if(m.card!=null&&(m.card.action==HomeCard.Action.TASK||m.card.action==HomeCard.Action.PEER||
     m.card.action==HomeCard.Action.REFRESH))primaryAction();
   else m.reminders();
  },b);
  m.copilotPendingTitle=pending[0];m.copilotPendingDetail=pending[1];m.copilotPendingAction=b[0];
  TextView[] review=copilotCard("复习笔记续读",m::openHelp,b);
  m.copilotReviewTitle=review[0];m.copilotReviewDetail=review[1];m.copilotReviewAction=b[0];
 }

 void updateTodayCards(){
  if(m.copilotTimeTitle==null)return;
  JSONObject next=m.dailyPick!=null?m.dailyPick:m.today==null?null:m.today.next;
  if(next!=null){
   m.copilotTimeTitle.setText(next.optString("title"));m.copilotTimeDetail.setText(m.stamp(next.optLong("starts"))+" · "+CampusProfile.current().venue(next.optString("place")));
   m.copilotTimeAction.setText(m.dailyPick==null?"查看场次":"查看空档推荐");
  }else{
   m.copilotTimeTitle.setText("当前没有已确认的下一场");m.copilotTimeDetail.setText("可以让小知按兴趣和时间窗寻找活动。");m.copilotTimeAction.setText("发现活动");
  }
  String warning=m.today==null?"":m.today.warning();
  if(warning.isEmpty()){m.copilotConflictTitle.setText("当前未发现已同步冲突");m.copilotConflictDetail.setText("仅检查已同步的报名与计划，不替代个人日历核对。");m.copilotConflictAction.setText("检查我的计划");}
  else{m.copilotConflictTitle.setText("计划需要核对");m.copilotConflictDetail.setText(warning);m.copilotConflictAction.setText("查看计划");}
  if(m.card!=null&&m.card.action==HomeCard.Action.TASK){
   int count=ResumeTasks.pending(m.me.optString("user"),m.state).size();
   m.copilotPendingTitle.setText(count+" 项日程待核对"+(m.awaitingPeer>0?" · "+m.awaitingPeer+" 项互助预约":""));
   m.copilotPendingDetail.setText(m.card.change+" · "+m.card.task.title);
   m.copilotPendingAction.setText(m.card.label);
  }else if(m.card==null||m.card.action==HomeCard.Action.REFRESH){
   m.copilotPendingTitle.setText("待办有待核对");
   m.copilotPendingDetail.setText("同步后查看最新的日程和预约。");
   m.copilotPendingAction.setText("重新同步");
  }else if(m.awaitingPeer>0){m.copilotPendingTitle.setText(m.awaitingPeer+" 个互助预约待确认");m.copilotPendingDetail.setText("请在保留期内核对，确认前不会占用席位。");m.copilotPendingAction.setText("核对预约");}
  else{m.copilotPendingTitle.setText("目前没有待确认事项");m.copilotPendingDetail.setText("任何报名、改签和删除都需要你亲自确认。");m.copilotPendingAction.setText("查看提醒");}
  m.copilotReviewTitle.setText("继续上次复习");m.copilotReviewDetail.setText("打开学习求助与复习本，资料不会出现在首页。");m.copilotReviewAction.setText("打开复习本");
 }

 void askAgent(String text){
  if(!isStudent()||text==null||text.trim().isEmpty())return;
  m.chatDraft=text.trim();
  m.tab=2;m.home();
 }

 void todayBubbles(){
  if(!isStudent())return;
  m.text("一键情境",17,m.INK);
  HorizontalScrollView scroll=new HorizontalScrollView(m);
  scroll.setHorizontalScrollBarEnabled(false);
  LinearLayout row=new LinearLayout(m);row.setOrientation(LinearLayout.HORIZONTAL);
  for(String prompt:new String[]{"帮我安排今天","检查下一场冲突","推荐适合我的活动","继续上次复习","处理待确认邀请"}){
   Button bubble=new Button(m);bubble.setAllCaps(false);bubble.setText(prompt);bubble.setTextSize(14);bubble.setTextColor(m.BRAND);
   bubble.setMinHeight(m.dp(44));bubble.setPadding(m.dp(14),m.dp(6),m.dp(14),m.dp(6));bubble.setSingleLine(true);
   GradientDrawable shape=new GradientDrawable();shape.setCornerRadius(m.dp(22));shape.setColor(0xffeeeaf9);bubble.setBackground(shape);
   bubble.setOnClickListener(v->askAgent(prompt));
   LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-2,-2);lp.rightMargin=m.dp(8);row.addView(bubble,lp);
  }
  scroll.addView(row,new LinearLayout.LayoutParams(-2,-2));
  m.col.addView(scroll,new LinearLayout.LayoutParams(-1,-2));
  m.text("这些入口只把问题带入小知；任何报名、改签或删除都需要你在详情页确认。",13,m.GRAY);
 }

 void openPlan(){
  if(!isStudent())return;
  m.detail=true;
  m.plan=new PlanPage(m,m.api,m.me.optString("user"),m::home,fresh->m.state=fresh);
  m.plan.open();
 }

 void planLink(){
  if(!isStudent())return;
  m.button("我的计划",m::openPlan);
 }

 void showReminder(){
  if(m.peerReminder==null)return;
  m.peerReminder.setVisibility(m.awaitingPeer==0||m.card!=null&&m.card.action==HomeCard.Action.PEER?View.GONE:View.VISIBLE);
  m.peerReminder.setText(m.awaitingPeer>0?"上次同步 · "+m.awaitingPeer+" 条预约待核对":"预约暂未同步，点此核对");
 }

}
