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

public class Main extends Activity {
 private final ExecutorService io=Executors.newSingleThreadExecutor();
 private LinearLayout root;
 LinearLayout col;
 private TaskNotice notice;
 private EntryPass passPage;
 private RoundPage rounds;
 private PeerPage peers;
 private int awaitingPeer;
 private JSONObject dailyPick;
 private long lastPeerTime;
 private Button peerReminder;
 private HelpPage help;
 private HelpCapture poster;
 private void leavePoster(){if(poster!=null){poster.close();poster=null;}}
 private boolean inLibrary;
 private PlanPage plan;
 private AlertDialog ticketConfirm;
 private Today today;
 private String syncError="";
 private boolean foreground,reading;
 private volatile int readSerial;
 private final Handler ticker=new Handler(Looper.getMainLooper());
 private final Runnable reread=this::readToday;
 private TextView syncStatus;
 private boolean isStudent(){
  return api!=null&&ChatTurn.supported(me)&&"student".equals(me.opt("role"));
 }
 private void stopReading(){
  readSerial++;
  reading=false;
  ticker.removeCallbacks(reread);
  syncStatus=null;resetCard();
 }
 private void readToday(){
  ticker.removeCallbacks(reread);
  if(!foreground||!isStudent()||tab!=0||detail||syncStatus==null)return;
  if(reading)return;
  if(working){ticker.postDelayed(reread,1000L);return;}
  reading=true;
  final int revision=++readSerial;
  final LinearLayout target=col;
  final Api current=api;
  final PlanApi plans=new PlanApi(current,me.optString("user"));
  final PeerApi appointments=new PeerApi(current,me.optString("user"));
   EdgeRoute.Decision route=EdgeRoute.decide("今日行程与票夹",true);
   syncStatus.setText("正在核对网页计划与票夹 · "+EdgeRoute.label(route));
  final long started=SystemClock.elapsedRealtime();
  io.execute(()->{
   if(revision!=readSerial)return;
   Today result=null;
   boolean sessionChanged=false;
   PeerApi.Snapshot snapshot=null;
   if(revision==readSerial)try{snapshot=appointments.appointments();}
   catch(SecurityException denied){sessionChanged=true;}
   catch(Exception unavailable){/* An incomplete round cannot replace an earlier one. */}
   final PeerApi.Snapshot peer=snapshot;
   if(!sessionChanged&&revision==readSerial)try {result=new Today(plans.read());}
   catch(SecurityException denied){sessionChanged=true;}
   catch(Exception offline){/* Leave the last complete view intact. */}
   final long received=SystemClock.elapsedRealtime();
   final Today update=result;
   final boolean denied=sessionChanged;
   runOnUiThread(()->{
    if(isDestroyed()||isFinishing()||current!=api||target!=col||revision!=readSerial||!foreground)return;
    reading=false;
    if(denied){login(false);note("身份已改变，请重新登录核对。");return;}
    if(working){ticker.postDelayed(reread,1000L);return;}
    // Publish this round exactly once, after both reads and the current page guard.
    long dispatched=SystemClock.elapsedRealtime();
    HomeCard.Round round=HomeCard.combine(peer,update,today,state,lastPeerTime,
      dispatched-started,dispatched-received);
    if(round==null){
     syncError=today==null?"本轮未能读取行程，请检查网络后重试。":"本轮同步未完成 · 显示上次记录，请检查网络后重试。";
     updateCard();syncStatus.setText(syncError);syncStatus.setTextColor(0xff924012);
     ticker.postDelayed(reread,60000L);
     return;
    }
    boolean changed=today!=null&&today.snapshot.revision!=update.snapshot.revision;
    awaitingPeer=round.held;lastPeerTime=peer.now;
    dailyPick=null;today=update;state=update.snapshot.state;syncError="";
    notice.plan(update);
    updateCard();
    syncStatus.setTextColor(GRAY);
    syncStatus.setText((changed?"计划已更新。":"")+"推理源 · "+EdgeRoute.label(route)+" · 停留首页每 60 秒更新，后台不保证提醒。");
    ticker.postDelayed(reread,round.refreshAfterMs);
    // Optional suggestion must not delay publication of the verified snapshot.
    io.execute(()->{
     try{
      JSONArray picks=current.get("/api/student-chat?view=today&paused=1").getJSONArray("picks");
      JSONObject pick=picks.optJSONObject(0);
      if(pick==null)return;
      JSONObject event=TicketAction.find(update.snapshot.state,"events","id",pick.optInt("id"));
      if(event==null||event.optLong("starts")!=pick.optLong("epoch"))return;
      runOnUiThread(()->{
       if(current!=api||target!=col||revision!=readSerial||!foreground||today!=update)return;
       dailyPick=event;updateTodayCards();
      });
     }catch(Exception unavailable){ /* Keep the verified next event. */ }
    });
   });
  });
 }
 // Keep the controls mounted across foreground reads. Replacing the page would lose focus.
 private TextView change,impact,detailsText;
 private TextView copilotTimeTitle,copilotTimeDetail,copilotConflictTitle,copilotConflictDetail;
 private TextView copilotPendingTitle,copilotPendingDetail,copilotReviewTitle,copilotReviewDetail;
 private Button copilotTimeAction,copilotConflictAction,copilotPendingAction,copilotReviewAction;
 private LinearLayout details;
 private Button primary,expand;
 private HomeCard card;
 private boolean confirmChangedAction;
 private long targetId,targetVersion;
 private void resetCard(){
  confirmChangedAction=false;targetId=targetVersion=0;
  change=impact=detailsText=null;primary=expand=peerReminder=null;details=null;card=null;
  dailyPick=null;
  copilotTimeTitle=copilotTimeDetail=copilotConflictTitle=copilotConflictDetail=null;
  copilotPendingTitle=copilotPendingDetail=copilotReviewTitle=copilotReviewDetail=null;
  copilotTimeAction=copilotConflictAction=copilotPendingAction=copilotReviewAction=null;
 }
 private void updateCard(){
  if(primary==null)return;
  String uid=me==null?"":me.optString("user");
  JSONObject data=state==null?new JSONObject():state;
  Today valid=today!=null&&(state==null||state==today.snapshot.state)?today:null;
  HomeCard fresh=HomeCard.choose(uid,data,valid,awaitingPeer,!syncError.isEmpty(),this::stamp);
  JSONObject next=fresh.action==HomeCard.Action.NEXT?valid.next:null;
  long id=next!=null?next.optLong("id"):0,version=next!=null?next.optLong("revision"):0;
  if(card!=null&&(!card.sameAction(fresh)||targetId!=id||targetVersion!=version)){
   confirmChangedAction|=primary.isFocused()||primary.isAccessibilityFocused()||primary.isPressed();
  }
  card=fresh;targetId=id;targetVersion=version;
  change.setText(HomeCard.brief(card.change,16));
  impact.setText(HomeCard.brief(card.impact,36));
  primary.setText(card.label);
  StringBuilder info=new StringBuilder();
  if(!syncError.isEmpty())info.append("以下是上次记录，请联网后核对。\n");
  if(card.task!=null||card.action==HomeCard.Action.REVIEW)info.append(card.impact).append('\n');
  if(valid!=null&&valid.next!=null){
   JSONObject e=valid.next;
   info.append("下一场 · ").append(e.optString("title")).append('\n').append(valid.status)
    .append(" · ").append(stamp(e.optLong("starts"))).append(" · ").append(CampusProfile.current().venue(e.optString("place"))).append('\n');
  }
  int waiting=ResumeTasks.pending(uid,data).size();
  if(waiting>0)info.append("日程中有 ").append(waiting).append(" 项待核对。\n");
  if(valid!=null)info.append("上次同步 · ").append(stamp(valid.snapshot.now)).append(" 北京时间\n");
  info.append("回到首页或返回前台时核对，停留首页每 60 秒更新。后台不保证提醒。");
  detailsText.setText(info);
  updateTodayCards();
  showReminder();
 }
 private void primaryAction(){
  if(!isStudent()||!foreground||tab!=0||detail||card==null)return;
  if(reading){note("正在核对行程，请稍候。");return;}
  if(confirmChangedAction){
   confirmChangedAction=false;
   String message="安排刚刚更新，请核对后再点「"+card.label+"」。";
   note(message);primary.announceForAccessibility(message);return;
  }
  switch(card.action){
   case TASK:resumeTask(card.task);break;
   case PEER:openPeers();break;
   case REVIEW:openPlan();break;
   case NEXT:
    if(today==null||today.snapshot.state!=state||today.next==null||!syncError.isEmpty()){
     note("请稍候，正在核对行程。");readToday();return;
    }
    show(today.next);break;
   case REFRESH:readToday();break;
   case DISCOVER:tab=1;home();break;
  }
 }
 private void nextCard(){
  change=text("",21,INK);
  impact=text("",16,GRAY);
  primary=button("",this::primaryAction);
  syncStatus=text(syncError.isEmpty()?"停留首页每 60 秒更新，后台不保证提醒。":syncError,14,syncError.isEmpty()?GRAY:0xff924012);
  syncStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  expand=button("展开详情与更多服务",()->{
   boolean open=details.getVisibility()!=View.VISIBLE;
   details.setVisibility(open?View.VISIBLE:View.GONE);
   expand.setText(open?"收起详情与更多服务":"展开详情与更多服务");
   expand.announceForAccessibility(open?"已展开，可向下查看":"已收起");
  });
  PeerPage.secondary(expand);
  LinearLayout outer=col;
  details=new LinearLayout(this);details.setOrientation(LinearLayout.VERTICAL);details.setVisibility(View.GONE);
  col.addView(details,new LinearLayout.LayoutParams(-1,-2));col=details;
  detailsText=text("",15,GRAY);
  peerReminder=PeerPage.secondary(button("核对预约",this::openPeers));
  PeerPage.secondary(button("学习求助与进展",this::openHelp));
  PeerPage.secondary(button("我的计划",this::openPlan));
  PeerPage.secondary(button("票夹与签到",()->{tab=3;home();refresh();}));
  PeerPage.secondary(button("我的隐私库",()->{detail=true;inLibrary=true;Library.open(this,api,this::home);}));
  PeerPage.secondary(button("重新同步",this::readToday));
  col=outer;
  updateCard();
  buildTodayCards();
  updateTodayCards();
 }
 private TextView[] copilotCard(String label,Runnable action,Button[] buttonOut){
  LinearLayout outer=col;LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);
  card.setPadding(dp(12),dp(10),dp(12),dp(10));
  GradientDrawable bg=new GradientDrawable();bg.setCornerRadius(dp(14));bg.setColor(0xffffffff);bg.setStroke(dp(1),0xffdedad4);
  card.setBackground(bg);col.addView(card,new LinearLayout.LayoutParams(-1,-2));
  col=card;text(label,13,BRAND);
  TextView title=text("",17,INK),detail=text("",14,GRAY);
  Button button=PeerPage.secondary(button("",action));buttonOut[0]=button;
  col=outer;return new TextView[]{title,detail};
 }
 private void buildTodayCards(){
  if(copilotTimeTitle!=null||!isStudent())return;
  Button[] b=new Button[1];
  TextView[] time=copilotCard("时间窗推荐",()->{if(dailyPick!=null)show(dailyPick);else if(today!=null&&today.next!=null)show(today.next);else{tab=1;home();}},b);
  copilotTimeTitle=time[0];copilotTimeDetail=time[1];copilotTimeAction=b[0];
  TextView[] conflict=copilotCard("冲突预警",this::openPlan,b);
  copilotConflictTitle=conflict[0];copilotConflictDetail=conflict[1];copilotConflictAction=b[0];
  TextView[] pending=copilotCard("待确认通知",()->{
   if(card!=null&&(card.action==HomeCard.Action.TASK||card.action==HomeCard.Action.PEER||
     card.action==HomeCard.Action.REFRESH))primaryAction();
   else reminders();
  },b);
  copilotPendingTitle=pending[0];copilotPendingDetail=pending[1];copilotPendingAction=b[0];
  TextView[] review=copilotCard("复习笔记续读",this::openHelp,b);
  copilotReviewTitle=review[0];copilotReviewDetail=review[1];copilotReviewAction=b[0];
 }
 private void updateTodayCards(){
  if(copilotTimeTitle==null)return;
  JSONObject next=dailyPick!=null?dailyPick:today==null?null:today.next;
  if(next!=null){
   copilotTimeTitle.setText(next.optString("title"));copilotTimeDetail.setText(stamp(next.optLong("starts"))+" · "+CampusProfile.current().venue(next.optString("place")));
   copilotTimeAction.setText(dailyPick==null?"查看场次":"查看空档推荐");
  }else{
   copilotTimeTitle.setText("当前没有已确认的下一场");copilotTimeDetail.setText("可以让小知按兴趣和时间窗寻找活动。");copilotTimeAction.setText("发现活动");
  }
  String warning=today==null?"":today.warning();
  if(warning.isEmpty()){copilotConflictTitle.setText("当前未发现已同步冲突");copilotConflictDetail.setText("仅检查已同步的报名与计划，不替代个人日历核对。");copilotConflictAction.setText("检查我的计划");}
  else{copilotConflictTitle.setText("计划需要核对");copilotConflictDetail.setText(warning);copilotConflictAction.setText("查看计划");}
  if(card!=null&&card.action==HomeCard.Action.TASK){
   int count=ResumeTasks.pending(me.optString("user"),state).size();
   copilotPendingTitle.setText(count+" 项日程待核对"+(awaitingPeer>0?" · "+awaitingPeer+" 项互助预约":""));
   copilotPendingDetail.setText(card.change+" · "+card.task.title);
   copilotPendingAction.setText(card.label);
  }else if(card==null||card.action==HomeCard.Action.REFRESH){
   copilotPendingTitle.setText("待办有待核对");
   copilotPendingDetail.setText("同步后查看最新的日程和预约。");
   copilotPendingAction.setText("重新同步");
  }else if(awaitingPeer>0){copilotPendingTitle.setText(awaitingPeer+" 个互助预约待确认");copilotPendingDetail.setText("请在保留期内核对，确认前不会占用席位。");copilotPendingAction.setText("核对预约");}
  else{copilotPendingTitle.setText("目前没有待确认事项");copilotPendingDetail.setText("任何报名、改签和删除都需要你亲自确认。");copilotPendingAction.setText("查看提醒");}
  copilotReviewTitle.setText("继续上次复习");copilotReviewDetail.setText("打开学习求助与复习本，资料不会出现在首页。");copilotReviewAction.setText("打开复习本");
 }
 private void askAgent(String text){
  if(!isStudent()||text==null||text.trim().isEmpty())return;
  chatDraft=text.trim();
  tab=2;home();
 }
 private void todayBubbles(){
  if(!isStudent())return;
  text("一键情境",17,INK);
  HorizontalScrollView scroll=new HorizontalScrollView(this);
  scroll.setHorizontalScrollBarEnabled(false);
  LinearLayout row=new LinearLayout(this);row.setOrientation(LinearLayout.HORIZONTAL);
  for(String prompt:new String[]{"帮我安排今天","检查下一场冲突","推荐适合我的活动","继续上次复习","处理待确认邀请"}){
   Button bubble=new Button(this);bubble.setAllCaps(false);bubble.setText(prompt);bubble.setTextSize(14);bubble.setTextColor(BRAND);
   bubble.setMinHeight(dp(44));bubble.setPadding(dp(14),dp(6),dp(14),dp(6));bubble.setSingleLine(true);
   GradientDrawable shape=new GradientDrawable();shape.setCornerRadius(dp(22));shape.setColor(0xffeeeaf9);bubble.setBackground(shape);
   bubble.setOnClickListener(v->askAgent(prompt));
   LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-2,-2);lp.rightMargin=dp(8);row.addView(bubble,lp);
  }
  scroll.addView(row,new LinearLayout.LayoutParams(-2,-2));
  col.addView(scroll,new LinearLayout.LayoutParams(-1,-2));
  text("这些入口只把问题带入小知；任何报名、改签或删除都需要你在详情页确认。",13,GRAY);
 }
 private void openPlan(){
  if(!isStudent())return;
  detail=true;
  plan=new PlanPage(this,api,me.optString("user"),this::home,fresh->state=fresh);
  plan.open();
 }
 private void closeTicket(){if(ticketConfirm!=null){ticketConfirm.dismiss();ticketConfirm=null;}}
 private void planLink(){
  if(!isStudent())return;
  button("我的计划",this::openPlan);
 }
 private String chatDraft="";
 private ScrollView chatScroll;
 private EditText chatInput;
 private LinearLayout chatList;
 private int draftVersion;
 private boolean unreadReply;
 private int chatOffset;
 private AlertDialog chatApproval;
 private volatile int chatEpoch;
 private void closeChatApproval(){
  chatEpoch++;
  if(chatApproval!=null){chatApproval.dismiss();chatApproval=null;}
 }
 private void leavePass(){if(passPage!=null){passPage.close();passPage=null;}}
 private void leaveRounds(){if(rounds!=null){rounds.close();rounds=null;}}
 private void leavePeers(){if(peers!=null){peers.close();peers=null;}}
 private void leaveHelp(){if(help!=null){help.close();help=null;}}
 private void openHelp(){
  if(!foreground||working||!isStudent()||help!=null)return;
  detail=true;
  help=new HelpPage(this,api,me.optString("user"),io,this::home,this::openPeers,this::helpEvent,
    ()->{login(false);note("账号已变化，请重新登录。");});
 }
 private void helpEvent(int id){
  final HelpPage source=help;final Api expected=api;
  if(source==null||!foreground||!isStudent()||working)return;
  job(()->{
   JSONObject data=expected.get("/api/state");
   JSONObject item=TicketAction.find(data,"events","id",id);
   return ()->{
    if(source!=help||expected!=api||!isStudent()||!foreground)return;
    state=data;
    if(item==null)note("活动状态已变化，请重新核对。");
    else show(item);
   };
  });
 }
 private void showReminder(){
  if(peerReminder==null)return;
  peerReminder.setVisibility(awaitingPeer==0||card!=null&&card.action==HomeCard.Action.PEER?View.GONE:View.VISIBLE);
  peerReminder.setText(awaitingPeer>0?"上次同步 · "+awaitingPeer+" 条预约待核对":"预约暂未同步，点此核对");
 }
 private void openPeers(){
  if(!foreground||!isStudent()||peers!=null)return;
  detail=true;
  peers=new PeerPage(this,api,me.optString("user"),io,this::home,
    ()->{login(false);note("请重新登录，核对互助权限和本人预约。");});
 }
 private void openCurrentTicket(int id){
  final RoundPage source=rounds;
  final Api expected=api;
  if(source==null||!foreground||!isStudent())return;
  job(()->{
   JSONObject data=expected.get("/api/state");
   JSONObject current=TicketAction.find(data,"events","id",id);
   return ()->{
    if(source!=rounds||expected!=api||!isStudent()||!foreground)return;
    state=data;
    leaveRounds();
    if(current!=null&&("已报名".equals(ticket(current))||"已签到".equals(ticket(current))))entry(current,false);
    else {tab=3;home();note("原票状态已变化，请核对最新日程。");}
   };
  });
 }
 private void roundLink(JSONObject event){
  if(!isStudent()||event.optLong("ends")<=state.optLong("updated")/1000)return;
  Button link=button("工位分轮与回执",()->{
   if(!foreground||!isStudent()||rounds!=null)return;
   detail=true;
   rounds=new RoundPage(this,api,me.optString("user"),io,event,
     ()->openCurrentTicket(event.optInt("id")),
     ()->{tab=3;home();refresh();},
     ()->{login(false);note("身份已变化，请重新登录核对。");});
  });
  link.setTextColor(BRAND);link.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xffeeeaf9));
 }
 @Override protected void onPause(){
  dropShare();stopPair();foreground=false;
  reading=false;
  readSerial++;ticker.removeCallbacks(reread);
  closeTicket();closeChatApproval();
  if(passPage!=null)passPage.pause();
  if(rounds!=null)rounds.pause();
  if(help!=null)help.pause();
  if(peers!=null)peers.pause();
  if(plan!=null)plan.close();
  notice.pause();super.onPause();
 }
 @Override protected void onResume(){
  super.onResume();foreground=true;notice.resume();promptShare();
  if(passPage!=null){passPage.resume();return;}
  if(rounds!=null){rounds.resume();return;}
  if(poster!=null){poster.verified();return;}
  if(help!=null){help.resume();return;}
  if(peers!=null){peers.resume();return;}
  if(isStudent()&&!inLibrary){
   if(!detail&&tab==0)readToday();
   else if(!working&&plan!=null)plan.open();
   else if(!working&&!detail&&tab==3)refresh();
  }
 }
 private ShareDraft incoming;
 private AlertDialog incomingDialog;
 private final Runnable expireShare=()->{
  if(incoming!=null){dropShare();note("这次分享已过期，请重新分享。");}
 };
 private void dropShare(){
  ticker.removeCallbacks(expireShare);
  if(incoming!=null)incoming.clear();
  incoming=null;
  if(incomingDialog!=null){incomingDialog.dismiss();incomingDialog=null;}
 }
 static String plainShare(Intent intent){
  try{
   if(intent==null||!Intent.ACTION_SEND.equals(intent.getAction())||!"text/plain".equals(intent.getType())||
      intent.getData()!=null||intent.hasExtra(Intent.EXTRA_STREAM)||intent.hasExtra(Intent.EXTRA_HTML_TEXT)||
      (intent.getFlags()&Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY)!=0)return null;
   Object value=intent.getExtras()==null?null:intent.getExtras().get(Intent.EXTRA_TEXT);
   if(!(value instanceof String)||!ShareDraft.valid((String)value))return null;
   android.content.ClipData clip=intent.getClipData();
   if(clip!=null){
    if(clip.getItemCount()!=1)return null;
    android.content.ClipData.Item item=clip.getItemAt(0);
    if(item.getUri()!=null||item.getIntent()!=null||item.getHtmlText()!=null||!value.equals(item.getText()))return null;
   }
   return (String)value;
  }catch(RuntimeException bad){return null;}
 }
 private boolean acceptShare(Intent intent){
  if(intent==null||!Intent.ACTION_SEND.equals(intent.getAction()))return false;
  setIntent(new Intent(this,Main.class).setAction(Intent.ACTION_MAIN));
  if(!isStudent()){note("请先用学生账号登录，再从原应用重新分享。");return true;}
  if(incoming!=null||working||tab!=0||detail||help!=null||passPage!=null||inLibrary){
   note("先完成当前操作并返回首页，再重新分享。原有内容未改动。");return true;
  }
  String body=plainShare(intent);
  if(body==null){note("请缩短至 500 个字符内，部分表情占多个字符。仅支持纯文字。");return true;}
  incoming=new ShareDraft(api,me.optString("user"),SystemClock.elapsedRealtime(),body);
  ticker.postDelayed(expireShare,ShareDraft.TTL_MS);
  if(foreground)promptShare();
  return true;
 }
 private void promptShare(){
  if(incoming==null||incomingDialog!=null||!foreground)return;
  if(!isStudent()||working||tab!=0||detail||!incoming.current(api,me.optString("user"),SystemClock.elapsedRealtime())){
   dropShare();note("分享已失效，请重新分享。");return;
  }
  ShareDraft request=incoming;
  incomingDialog=new AlertDialog.Builder(this).setTitle("核对分享的文字？")
   .setMessage("文字来自其他应用，来源未经核实。核对当前学生身份后，只填入学习求助草稿。请先删去个人信息，不会自动分析或发送。")
   .setNegativeButton("放弃",(d,w)->dropShare())
   .setPositiveButton("核对文字",(d,w)->verifyShare(request))
   .setOnCancelListener(d->dropShare()).create();
  incomingDialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  incomingDialog.show();
 }
 private void verifyShare(ShareDraft request){
  if(request!=incoming)return;
  if(!foreground||!isStudent()||working||tab!=0||detail){dropShare();return;}
  Api origin=api;
  String uid=me.optString("user");
  if(!request.current(origin,uid,SystemClock.elapsedRealtime())){expireShare.run();return;}
  job(()->{
   try{request.verify(()->origin.get("/api/auth/me"));}
   catch(SecurityException denied){return ()->{
    if(request==incoming&&origin==api){login(false);note("身份已改变，请重新登录后分享。");}
   };}
   catch(Exception noConnection){return ()->{
    if(request==incoming){dropShare();note("无法核实当前账号，请联网后重新分享。");}
   };}
   return ()->{
    if(request!=incoming)return;
    String value=isStudent()?request.take(api,me.optString("user"),SystemClock.elapsedRealtime()):null;
    dropShare();
    if(value==null||!foreground||tab!=0||detail||help!=null){note("未导入这次分享，请重试。");return;}
    openHelp();
    if(help!=null)help.reviewShared(value);
   };
  });
 }
 @Override protected void onNewIntent(Intent i){
  super.onNewIntent(i);
  if(acceptShare(i))return;
  if(!working&&passPage==null&&!inLibrary&&isStudent()&&notice.acceptPlan(i)){tab=0;home();return;}
  if(api!=null&&!working&&passPage==null&&!inLibrary&&notice.accept(i)){
   if(plan!=null)plan.close();plan=null;tab=3;
   if(rounds!=null||peers!=null||help!=null)home();
   reminders();
  }
 }
 @Override protected void onActivityResult(int requestCode,int resultCode,Intent data){
  super.onActivityResult(requestCode,resultCode,data);
  if(poster!=null&&poster.result(requestCode,resultCode,data))return;
  if(help!=null&&help.capture.result(requestCode,resultCode,data))return;
  if(requestCode==Library.PICK&&resultCode==RESULT_OK&&data!=null&&api!=null&&inLibrary)
   Library.picked(this,api,data,this::home);
 }
 @Override public void onRequestPermissionsResult(int c,String[] p,int[] r){
  super.onRequestPermissionsResult(c,p,r);notice.permission(c);
  if(c==PAIR_CAMERA){
   Runnable pending=pairPermission;pairPermission=null;
   if(pending!=null&&r.length>0&&r[0]==android.content.pm.PackageManager.PERMISSION_GRANTED)pending.run();
   else note("未开启相机，仍可手动输入校园地址。");
   return;
  }
  if(poster!=null&&poster.permission(c,r))return;
  if(help!=null&&help.capture.permission(c,r))return;
  if(c==EntryPass.CAMERA&&passPage!=null)passPage.permission(r.length>0&&r[0]==android.content.pm.PackageManager.PERMISSION_GRANTED);
 }
 private void entry(JSONObject event,boolean worker){
  leavePass();detail=true;
  passPage=new EntryPass(this,api,io,event,worker,()->{leavePass();home();refresh();});
 }

 private Api api;
 private JSONObject state,me;
 private int tab;
 private boolean working,detail;
 private String query="",thread=UUID.randomUUID().toString(),revision="0";
 private final List<String> conversation=new ArrayList<>();
 private static final int INK=0xff232136,BRAND=0xff513ca1,GRAY=0xff575567;
 int dp(int x){return Math.round(x*getResources().getDisplayMetrics().density);}
 public void onCreate(Bundle b){
  super.onCreate(b);notice=new TaskNotice(this,io);
  CampusProfile.load(this);
  getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  getWindow().setStatusBarColor(INK);
  login(false);acceptShare(getIntent());
 }
 public void onDestroy(){leavePoster();dropShare();closeChatApproval();stopPair();stopReading();closeTicket();if(plan!=null)plan.close();leavePass();leaveRounds();leavePeers();leaveHelp();notice.reset();io.shutdownNow();super.onDestroy();}
 void page(String title){
  leavePoster();
  dropShare();closeChatApproval();
  if(chatScroll!=null){chatOffset=chatScroll.getScrollY();chatScroll=null;}
  chatInput=null;chatList=null;
  leaveHelp();
  leavePeers();
  leaveRounds();
  stopReading();
  closeTicket();
  if(plan!=null)plan.close();
  root=new LinearLayout(this);root.setOrientation(1);root.setBackgroundColor(0xfffaf8f3);
  ScrollView scroll=new ScrollView(this);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
  col=new LinearLayout(this);col.setOrientation(1);col.setPadding(dp(20),dp(24),dp(20),dp(20));scroll.addView(col);
  setContentView(root);
  boolean compact=tab==0&&isStudent()&&!detail;
  TextView brand=text(compact?"知行 · 今天":"CampusMind",15,BRAND);
  brand.setTypeface(Typeface.DEFAULT_BOLD);
  Drawable logo=getApplicationInfo().loadIcon(getPackageManager());logo.setBounds(0,0,dp(27),dp(27));
  brand.setCompoundDrawables(logo,null,null,null);brand.setCompoundDrawablePadding(dp(10));
  if(!compact)text(title,28,INK);
 }
 TextView text(String msg,int size,int color){
  TextView t=new TextView(this);t.setText(msg);t.setTextSize(size);t.setTextColor(color);
  t.setPadding(0,dp(8),0,dp(8));t.setLineSpacing(dp(3),1);
  if(size>=20)t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
  col.addView(t);return t;
 }
 Button button(String msg,Runnable f){
  Button b=new Button(this);b.setAllCaps(false);b.setText(msg);b.setTextColor(Color.WHITE);b.setTextSize(16);
  b.setSingleLine(false);b.setMinHeight(dp(52));b.setPadding(dp(14),dp(10),dp(14),dp(10));
  GradientDrawable bg=new GradientDrawable();bg.setCornerRadius(dp(14));bg.setColor(BRAND);
  b.setBackground(new RippleDrawable(android.content.res.ColorStateList.valueOf(0x44ffffff),bg,null));
  LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.topMargin=dp(8);lp.bottomMargin=dp(4);b.setLayoutParams(lp);
  if(f!=null)b.setOnClickListener(v->{if(!working)f.run();});
  col.addView(b);return b;
 }
 EditText field(String label,boolean secret){
  EditText e=new EditText(this);e.setHint(label);e.setTextColor(INK);e.setHintTextColor(GRAY);e.setSingleLine();e.setMinHeight(dp(54));
  if(secret)e.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
  e.setSaveEnabled(false);if(secret)e.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);col.addView(e);return e;
 }
 void note(String msg){Toast.makeText(this,msg,Toast.LENGTH_LONG).show();}
 interface Job{Runnable run()throws Exception;}
 void job(Job j){
  if(working)return;working=true;
  ProgressBar bar=new ProgressBar(this);root.addView(bar,0,new LinearLayout.LayoutParams(-1,dp(32)));
  io.execute(()->{
   Runnable next;
   try{next=j.run();}
   catch(Api.Rejected ex){next=()->note(ex.status==429?"操作过于频繁，请稍后再试":"操作未获通过，请刷新核对当前状态。");}
   catch(SecurityException ex){next=()->note("请核对登录身份和操作权限，登录过期请重新登录。");}
   catch(Exception ex){next=()->note("请求未确认，请检查服务地址和网络。涉及报名请先刷新日程核对。");}
   Runnable done=next;
   runOnUiThread(()->{if(!isDestroyed()&&!isFinishing()){working=false;root.removeView(bar);done.run();}});
  });
 }
 private static final int PAIR_CAMERA=3243;
 private CameraScan pairCamera;
 private Runnable pairPermission;
 private boolean pairing,pairRegistration;
 private void stopPair(){
  if(pairCamera!=null)pairCamera.close();
  pairCamera=null;
 }
 private void chooseSite(boolean registration){
  pairing=true;pairRegistration=registration;
  page("连接校园");
  text("扫描学校提供的连接码，或输入学校公布的地址。请从另一个可信渠道取得地址核对码。",15,GRAY);
  EditText address=field("学校服务地址",false),code=field("12 位地址核对码",false);
  code.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS|InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS);
  Runnable scan=()->{
   if(!pairing||!address.isAttachedToWindow())return;
   stopPair();
   pairCamera=CameraScan.open(this,raw->{
    pairCamera=null;
    if(!pairing||!address.isAttachedToWindow())return;
    address.setText("");code.setText("");
    try{address.setText(SitePair.scan(raw));}catch(Exception e){note("这不是校园连接码。请核对来源或手动输入。");}
   },()->pairCamera=null);
  };
  button("扫描校园连接码",()->{
   if(checkSelfPermission(android.Manifest.permission.CAMERA)==android.content.pm.PackageManager.PERMISSION_GRANTED)scan.run();
   else{pairPermission=scan;requestPermissions(new String[]{android.Manifest.permission.CAMERA},PAIR_CAMERA);}
  });
  TextView result=siteMessage();
  button("核对并连接",()->{
   try{checkSite(SitePair.verify(address.getText().toString().trim(),code.getText().toString()),registration,result,address,code);}
   catch(SecurityException wrong){siteFeedback(result,"核对码与地址不符，请从学校公布的独立渠道重新核对。");}
   catch(Exception bad){siteFeedback(result,"请输入学校公布的 HTTPS 根地址，不含页面路径。");}
  });
  Button debug=button("本机调试连接",()->{});
  int first=col.getChildCount();
  text("仅限开发调试。选择连接方式后可修改端口。跨设备请使用学校的 HTTPS 地址。",15,GRAY);
  EditText custom=field("调试地址和端口",false);
  custom.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_URI);
  String saved=getPreferences(0).getString("pairedSite","");
  custom.setText(SitePair.debug(saved)?saved:SitePair.USB);
  TextView feedback=siteMessage();
  button("数据线 · 127.0.0.1",()->preset(custom,feedback,SitePair.USB));
  button("模拟器 · 10.0.2.2",()->preset(custom,feedback,SitePair.EMULATOR));
  button("连接调试服务",()->{
   try{checkSite(SitePair.debugOrigin(custom.getText().toString()),registration,feedback,custom);}
   catch(Exception invalid){
    siteFeedback(feedback,"请使用数据线或模拟器地址，端口范围为 1–65535，不含路径。");
    custom.requestFocus();
   }
  });
  int last=col.getChildCount();
  LinearLayout panel=col;
  for(int i=first;i<last;i++)panel.getChildAt(i).setVisibility(View.GONE);
  debug.setOnClickListener(v->{
   if(working)return;
   boolean open=custom.getVisibility()!=View.VISIBLE;
   for(int i=first;i<last;i++)panel.getChildAt(i).setVisibility(open?View.VISIBLE:View.GONE);
   if(open&&feedback.length()==0)feedback.setVisibility(View.GONE);
   debug.setText(open?"收起本机调试":"本机调试连接");
   if(open)custom.requestFocus();
  });
  button("返回",()->login(registration));
 }
 private TextView siteMessage(){
  TextView label=text("",15,INK);
  label.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  label.setVisibility(View.GONE);
  return label;
 }
 private void siteFeedback(TextView label,String message){
  label.setText(message);label.setVisibility(View.VISIBLE);
  label.post(()->label.requestRectangleOnScreen(new Rect(0,0,label.getWidth(),label.getHeight())));
 }
 private void preset(EditText input,TextView feedback,String value){
  input.setText(value);
  input.requestFocus();
  input.setSelection(value.lastIndexOf(':')+1,value.length());
  feedback.setText("");feedback.setVisibility(View.GONE);
 }
 private void checkSite(String base,boolean registration,TextView label,EditText... inputs){
  LinearLayout owner=col;
  int generation=readSerial;
  for(EditText input:inputs)input.setEnabled(false);
  siteFeedback(label,"正在检查校园服务…");
  job(()->{
   String problem;
   try{SitePair.probe(base);problem=null;}
   catch(Exception error){problem=SitePair.guidance(error);}
   final String failure=problem;
   return ()->{
    if(owner!=col)return;
    for(EditText input:inputs)input.setEnabled(true);
    if(!foreground||generation!=readSerial){siteFeedback(label,"检查已中断，请重新连接。");return;}
    if(failure!=null){siteFeedback(label,failure+" 连接设置未更改。");return;}
    getPreferences(0).edit().putString("pairedSite",base).remove("base").apply();
    login(registration);note("已连接，请核对学校后再登录。");
   };
  });
 }
 private void login(boolean registration){
  pairing=false;pairPermission=null;stopPair();
  awaitingPeer=0;lastPeerTime=0;today=null;syncError="";
  leavePass();if(plan!=null)plan.close();plan=null;notice.reset();chatDraft="";inLibrary=false;state=me=null;api=null;conversation.clear();thread=UUID.randomUUID().toString();revision="0";detail=false;tab=0;
  chatScroll=null;chatOffset=0;draftVersion=0;unreadReply=false;
  if (ReviewLogin.PACKAGE.equals(getPackageName())) {
   reviewLogin();
   return;
  }
  page(registration?"创建校园账号":"你好，欢迎回来");
  text("连接你信任的校园服务。仅在本次使用中保留登录状态。",15,GRAY);
  String site=getPreferences(0).getString("pairedSite","");
  if(!site.isEmpty())text((SitePair.debug(site)?"调试连接 · ":"当前学校 · ")+site,14,GRAY);
  button(site.isEmpty()?"连接校园":"更换校园",()->chooseSite(registration));
  if(!site.isEmpty())button("检查连接",()->job(()->{
   try{SitePair.probe(site);return ()->note("校园服务可用。");}
   catch(Exception e){return ()->note(SitePair.guidance(e));}
  }));
  EditText user=field("账号",false),pass=field(registration?"密码 · 至少 12 位":"密码",true);
  EditText invite=registration?field("邀请码（可选）",true):null;
  button(registration?"创建账号":"登录",()->{
   String u=user.getText().toString().trim(),p=pass.getText().toString(),i=invite==null?"":invite.getText().toString().trim();
   if(u.isEmpty()||p.length()<(registration?12:1)){note("请填写账号并检查密码长度");return;}
   if(site.isEmpty()){note("请先连接校园，再输入账号和密码。");return;}
   Api a;try{a=new Api(SitePair.debug(site)?site:SitePair.origin(site));}catch(Exception ex){note("请重新选择学校。");return;}
   job(()->{
    if(registration){
     String code=(i.isEmpty()?a.post("/api/auth/register","user",u,"password",p):a.post("/api/auth/register","user",u,"password",p,"invite",i)).getString("recovery");
     return ()->{login(false);AlertDialog safe=new AlertDialog.Builder(this).setTitle("注册完成，请安全保存恢复凭证").setMessage(code).setCancelable(false).setPositiveButton("已保存",null).create();safe.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);safe.show();};
    }
    a.login(u,p);
    JSONObject who=a.get("/api/auth/me"),data=a.get("/api/state");
    return ()->{api=a;me=who;state=data;notice.bind(api);home();};
   });
  });
  button(registration?"返回登录":"注册新账号",()->login(!registration));
  if(site.isEmpty()){
   // Keep fields focusable so the form never feels frozen. The submit action
   // still explains that a campus connection must be selected first.
   user.setHint("连接校园后输入账号");
   pass.setHint(registration?"连接校园后输入密码 · 至少 12 位":"连接校园后输入密码");
   if(invite!=null)invite.setHint("连接校园后填写邀请码（可选）");
  }
 }
 private void reviewLogin() {
  page("知行校园 · 线上评审");
  final String origin;
  try (java.io.InputStream input = getAssets().open("review-origin.txt")) {
   origin = ReviewLogin.origin(input);
  } catch (Exception invalid) {
   text("评审配置有误，请联系项目团队。", 16, GRAY);
   return;
  }
  text("请使用评审说明中的体验账号登录。", 15, GRAY);
  EditText user = field("账号", false), pass = field("密码", true);
  TextView result = siteMessage();
  final LinearLayout source = col;
  final ReviewLogin[] retry = new ReviewLogin[1];
  Button submit = button("登录", null);
  submit.setOnClickListener(v -> {
   if (working || col != source) return;
   String name = user.getText().toString().trim(), input = pass.getText().toString();
   if (retry[0] == null && (name.isEmpty() || input.isEmpty())) {
    siteFeedback(result, "请填写体验账号和密码。");
    return;
   }
   final ReviewLogin attempt;
   try {
    attempt = retry[0] != null ? retry[0] : new ReviewLogin(new Api(origin), name);
   } catch (Exception invalid) {
    siteFeedback(result, "评审配置有误，请联系项目团队。");
    return;
   }
   user.setEnabled(false);
   pass.setEnabled(false);
   submit.setEnabled(false);
   siteFeedback(result, attempt.canReload() ? "正在加载日程…" : "正在登录…");
   job(() -> {
    String problem = "";
    boolean expired = attempt.canReload();
    try {
     attempt.load(input);
    } catch (SecurityException denied) {
     problem = expired ? "登录已过期，请重新登录。" : "请核对体验账号和密码。";
    } catch (Api.Rejected rejected) {
     problem = rejected.status == 429 ? "操作过于频繁，请稍后重试。" :
       rejected.status == 400 ? "请核对体验账号和密码。" : "评审服务暂时不可用，请稍后重试。";
    } catch (java.net.SocketTimeoutException | java.net.UnknownHostException | java.net.ConnectException offline) {
     problem = "网络连接失败，请检查网络后重试。";
    } catch (Exception unavailable) {
     problem = "评审服务暂时不可用，请稍后重试。";
    }
    String feedback = problem;
    return () -> {
     if (col != source) return;
     if (feedback.isEmpty()) {
      pass.setText("");
      api = attempt.api;
      me = attempt.identity;
      state = attempt.state;
      notice.bind(api);
      home();
      return;
     }
     submit.setEnabled(true);
     if (attempt.canReload()) {
      retry[0] = attempt;
      pass.setText("");
      siteFeedback(result, "暂时无法加载日程，请重新加载。");
      submit.setText("重新加载");
     } else {
      retry[0] = null;
      user.setEnabled(true);
      pass.setEnabled(true);
      if (expired) pass.setText("");
      siteFeedback(result, feedback);
      submit.setText("重试");
     }
    };
   });
  });
 }
 String stamp(long seconds){
  SimpleDateFormat f=new SimpleDateFormat("M月d日 HH:mm",Locale.CHINA);f.setTimeZone(TimeZone.getTimeZone("Asia/Shanghai"));return f.format(new Date(seconds*1000));
 }
 private String ticket(JSONObject e){
  JSONArray mine=state.optJSONArray("mine");
  if(mine!=null)for(int i=0;i<mine.length();i++){
   JSONObject t=mine.optJSONObject(i);
   if(t!=null&&t.optInt("event_id")==e.optInt("id"))switch(t.optString("state")){
    case "booked":return "已报名";case "offered":return t.optLong("expires")<=state.optLong("updated")/1000?"候补已过期":"候补待确认";case "waiting":return "候补中";case "in":return "已签到";
   }
  }
  return "";
 }
 private void refresh(){job(()->{JSONObject data=api.get("/api/state");return ()->{state=data;home();};});}
 private void home(){home(true);}
 private void home(boolean update){
  leavePass();if(plan!=null)plan.close();plan=null;inLibrary=false;
  detail=false;
  boolean gate="gate".equals(me.optString("role"));
  boolean student=isStudent();
  boolean assistant=ChatTurn.supported(me);
  if((tab==2&&!assistant)||(tab==3&&!student&&!gate))tab=0;
  String[] labels={"首页","发现","小知",gate?"核验":"日程","我的"};
  page(new String[]{gate?"现场工作台":student?"今日副驾驶":"校园今天","发现活动","问问小知",gate?"我的核验场次":"日程与电子票","个人中心"}[tab]);
  LinearLayout nav=new LinearLayout(this);
  for(int n=0;n<5;n++){
   if((n==2&&!assistant)||(n==3&&!student&&!gate))continue;
   int index=n;Button b=new Button(this);b.setText(labels[n]);b.setTextSize(14);b.setTextColor(n==tab?Color.WHITE:INK);
   b.setSingleLine(false);b.setPadding(0,0,0,0);b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(n==tab?BRAND:Color.WHITE));
   b.setOnClickListener(v->{if(!working){tab=index;home();if(index==3)refresh();}});
   b.setSelected(n==tab);b.setContentDescription(labels[n]+(n==tab?"，当前页面":""));
   b.setTypeface(n==tab?Typeface.DEFAULT_BOLD:Typeface.DEFAULT);b.setMinHeight(dp(58));
   nav.addView(b,new LinearLayout.LayoutParams(0,-2,1));
  }
  root.addView(nav);
  if(tab==4){
   JSONObject profile=me.optJSONObject("profile");
   text(profile==null?"我的账号":profile.optString("display_name","我的账号"),21,INK);
   if(student){
    button("我的隐私库",()->{detail=true;inLibrary=true;Library.open(this,api,this::home);});
    planLink();
    button("我的电子票",()->{tab=3;home();refresh();});
   }
   button("我的提醒",this::reminders);
   notice.controls(col);
   text("账号信息与日程仅在内存中使用。退出将清除本机登录信息。",15,GRAY);
   button("退出登录",()->job(()->{try{api.post("/api/auth/logout");}catch(Exception ex){return ()->{login(false);note("已退出本机，服务端未确认注销");};}return ()->login(false);}));
   return;
  }
  if(tab==2){chat();return;}
  if(isStudent()&&tab==0){
   todayBubbles();
   nextCard();
   if(foreground)ticker.postDelayed(reread,update?0L:60000L);
   return;
  }else{
  text("北京时间 · "+stamp(state.optLong("updated")/1000)+" 同步",14,GRAY);
  button("刷新",this::refresh);
  if(tab==1&&student)button("从海报找活动",this::posterSearch);
  if(tab==0||tab==3)planLink();
  if(tab==3&&isStudent()){
   renderPending();
   button("学习求助与进展",this::openHelp);
  }
  if(tab==3&&isStudent())button("15 分钟互助",this::openPeers);
  if(tab==0) {
   if(student||gate)button(gate?"我的核验场次":"日程与电子票",()->{tab=3;home();refresh();});
   if(student)button("我的隐私库",()->{detail=true;inLibrary=true;Library.open(this,api,this::home);});
   text("近期活动",20,INK);
  }
  if(tab==3)button("查看个人提醒",this::reminders);
  }
  List<JSONObject> events=new ArrayList<>();JSONArray all=state.optJSONArray("events");
  if(all!=null)for(int i=0;i<all.length();i++){
   JSONObject e=all.optJSONObject(i);
   if(!"live".equals(e.optString("phase")))continue;
   if(tab==3){
    if(gate?!e.optBoolean("can_checkin"):ticket(e).isEmpty())continue;
    if(gate&&e.optLong("ends")<=state.optLong("updated")/1000)continue;
   }else if(e.optInt("public_catalog",1)==0||e.optLong("ends")<=state.optLong("updated")/1000)continue;
   events.add(e);
  }
  events.sort(Comparator.comparingLong(e->e.optLong("starts")));
  if(events.isEmpty())text(tab==3?(gate?"暂无授权核验场次":"暂无有效票或候补记录"):"暂无开放活动",17,GRAY);
  for(JSONObject e:events){
   View rule=new View(this);rule.setBackgroundColor(0xffdedad4);
   LinearLayout.LayoutParams divider=new LinearLayout.LayoutParams(-1,dp(1));
   divider.topMargin=dp(16);divider.bottomMargin=dp(4);col.addView(rule,divider);
   text(stamp(e.optLong("starts"))+"   /   "+CampusProfile.current().venue(e.optString("place"))+"  "+ticket(e),14,GRAY);
   TextView card=text(e.optString("title")+"   ›",18,INK);card.setMinHeight(dp(54));card.setOnClickListener(v->{if(!working)show(e);});
   if(tab==3){
    if(!gate&&!TicketAction.moveNotice(state,e).isEmpty())text("场地已调整 · 待回执",15,0xff924012);
    if(gate)button("核验与入口统计",()->entry(e,true));
    else if("已报名".equals(ticket(e))||"已签到".equals(ticket(e))){
     button("已签到".equals(ticket(e))?"查看回执":"电子票与签到",()->entry(e,false));
     roundLink(e);
    }
   }
   if(tab==0&&events.indexOf(e)==2)break;
  }
 }
 private void calendar(JSONObject original){
  job(()->{
   JSONObject latest=api.get("/api/state");
   JSONArray events=latest.getJSONArray("events");
   JSONObject found=null;
   for(int i=0;i<events.length();i++){
    JSONObject e=events.getJSONObject(i);
    if(e.getInt("id")==original.getInt("id"))found=e;
   }
   final JSONObject e=found;
   return ()->{
    state=latest;
    if(e==null||e.optInt("public_catalog",1)==0||!"live".equals(e.optString("phase"))||
       e.optLong("ends")<=latest.optLong("updated")/1000||e.optLong("revision")!=original.optLong("revision")){
     home();note("场次有变化，请重新查看");return;
    }
    new AlertDialog.Builder(this).setTitle("交给系统日历？")
     .setMessage(e.optString("title")+" · "+CampusProfile.current().venue(e.optString("place"))+"\n"+stamp(e.optLong("starts"))+"\n仅传递标题、地点和起止时间。请在日历内核对并保存。改址后需自行更新。")
     .setNegativeButton("取消",null).setPositiveButton("打开日历",(d,w)->{
      Intent intent=new Intent(Intent.ACTION_INSERT,CalendarContract.Events.CONTENT_URI)
       .putExtra(CalendarContract.Events.TITLE,e.optString("title"))
       .putExtra(CalendarContract.Events.EVENT_LOCATION,CampusProfile.current().venue(e.optString("place")))
       .putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME,e.optLong("starts")*1000L)
       .putExtra(CalendarContract.EXTRA_EVENT_END_TIME,e.optLong("ends")*1000L);
      try{startActivity(intent);}catch(android.content.ActivityNotFoundException|SecurityException ex){note("没有可用的日历应用，请手动记录时间");}
     }).show();
   };
  });
 }
 private void reminders(){
  job(()->{
   JSONObject data=api.get("/api/todo");
   JSONArray tasks=data.getJSONArray("tasks");long now=data.getLong("now");
   return ()->{
    detail=true;page("我的提醒");notice.controls(col);
    if(tasks.length()==0)text("暂时没有个人提醒",16,GRAY);
    for(int i=0;i<tasks.length();i++){
     JSONObject t=tasks.optJSONObject(i);
     text((t.optLong("due_at")<=now?"已到时 · ":"")+stamp(t.optLong("due_at")),14,BRAND);
     text(t.optString("title"),18,INK);
    }
    button("刷新提醒",this::reminders);button("返回日程",this::home);
   };
  });
 }
 private void manage(JSONObject e,JSONObject ticket,boolean accept){
  if(working||ticketConfirm!=null)return;
  Api origin=api;
  LinearLayout source=col;
  String label=TicketAction.label(ticket,accept);
  ticketConfirm=new AlertDialog.Builder(this).setTitle(label+"？")
   .setMessage(e.optString("title")+"\n"+CampusProfile.current().venue(e.optString("place"))+" · "+stamp(e.optLong("starts"))+
     (accept?"\n确认后将占用一个正式席位。":"\n取消后可能失去队伍资格，名额也可能立即递补给他人。"))
   .setNegativeButton("返回",null).setPositiveButton(label,(d,w)->{
    if(working||d!=ticketConfirm||api!=origin||col!=source)return;
    job(()->{
     JSONObject data=origin.get("/api/state");
     String reason=TicketAction.preflight(e,ticket,data,accept);
     if(!reason.isEmpty())return ()->{state=data;tab=3;home();note(reason);};
     String feedback;
     try{TicketAction.submit(origin,e,ticket,accept);feedback=label+"已处理，请核对最新日程。";}
     catch(Api.Rejected rejected){feedback="场次或席位可能已变化，本次操作未获通过。请核对日程。";}
     catch(SecurityException denied){throw denied;}
     catch(Exception unknown){feedback="提交结果未确认，请核对最新票据。未自动重试。";}
     String result=feedback;
     JSONObject updated=origin.get("/api/state");
     return ()->{if(api==origin&&col==source){state=updated;tab=3;home();note(result);}};
    });
   }).create();
  ticketConfirm.setOnDismissListener(d->{if(d==ticketConfirm)ticketConfirm=null;});
  ticketConfirm.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);ticketConfirm.show();
 }
 private void renderPending(){
  String uid=me.optString("user");
  List<ResumeTasks.Task> tasks=ResumeTasks.pending(uid,state);
  if(tasks.isEmpty())return;
  text("需要你核对 · "+tasks.size()+" 项",17,BRAND);
  for(ResumeTasks.Task row:tasks){
   text(row.title+" · "+row.place,16,INK);
   String hint=row.notice>0?"活动开始 "+stamp(row.starts):"席位保留至 "+stamp(row.due());
   button(row.label()+" · "+hint,()->resumeTask(row));
  }
 }
 private void resumeTask(ResumeTasks.Task row){
  if(!isStudent()||!foreground||working)return;
  final Api origin=api;
  final String uid=me.optString("user");
  final LinearLayout source=col;
  final int epoch=readSerial;
  job(()->{
   JSONObject latest;
   try{latest=ResumeTasks.read(origin,uid);}
   catch(SecurityException denied){return ()->{if(api==origin){login(false);note("身份已变更，请重新登录。");}};}
   catch(Exception unavailable){return ()->note("未能核对最新安排，请检查网络后再试。未提交任何操作。");}
   return ()->{
    if(!foreground||epoch!=readSerial||api!=origin||col!=source||!isStudent())return;
    state=latest;
    if(!ResumeTasks.current(uid,row,latest)){
     tab=3;home();
     note(row.notice>0&&TicketAction.acknowledged(latest,row.id,row.notice)?
      "其他设备已确认，已同步回执。":"待办已变化，请查看最新日程。");
     return;
    }
    show(TicketAction.find(latest,"events","id",row.id));
   };
  });
 }
 private void acknowledgeMove(JSONObject e,String choice){
  if(working||ticketConfirm!=null||!isStudent()||!TicketAction.sameMove(state,state,e))return;
  final Api origin=api;
  final LinearLayout source=col;
  final JSONObject displayed=state;
  final int epoch=readSerial,id=e.optInt("id");
  final String uid=me.optString("user");
  final ResumeTasks.Task task=ResumeTasks.move(uid,displayed,id);
  if(task==null){note("票据或场次已变化，请刷新日程。");return;}
  ticketConfirm=new AlertDialog.Builder(this).setTitle(ResumeTasks.label(choice))
   .setMessage(e.optString("title")+"\n"+stamp(e.optLong("starts"))+" · "+CampusProfile.current().venue(e.optString("place"))+
    "\n仅向组织者反馈，发送后不能更改。不会签到、退票或安排替代。已添加的系统日历需自行更新。")
   .setNegativeButton("返回",null).setPositiveButton("发送回执",(dialog,which)->{
    if(working||!foreground||dialog!=ticketConfirm||api!=origin||col!=source||readSerial!=epoch)return;
    job(()->{
     final JSONObject updated;
     try{updated=ResumeTasks.answer(origin,task,choice,()->readSerial==epoch);}
     catch(java.io.IOException interrupted){
      return ()->{
       if(readSerial==epoch&&foreground&&api==origin&&col==source)
        note("结果待核对。恢复网络后请刷新日程，查看最新答复。");
      };
     }
     return ()->{
      if(readSerial!=epoch||!foreground||api!=origin||col!=source)return;
      state=updated;tab=3;home();
      String saved=ResumeTasks.reply(updated,task);
      note(saved.isEmpty()?"未查到答复，请查看最新日程。":
       (saved.equals(choice)?"已核对答复 · ":"已保留先前答复 · ")+ResumeTasks.label(saved));
     };
    });
   }).create();
  ticketConfirm.setOnDismissListener(dialog->{if(dialog==ticketConfirm)ticketConfirm=null;});
  ticketConfirm.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);ticketConfirm.show();
 }
 private void posterSearch(){
  if(!foreground||!isStudent())return;
  detail=true;
  page("从海报找活动");
  text("拍下海报或选择图片，框选标题并提取文字。也可直接输入标题关键词。",16,INK);
  EditText words=field("核对活动标题或关键词",false);
  words.setSingleLine(false);words.setMaxLines(5);
  words.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(500)});
  TextView status=text("只在本机匹配标题，场次时间与地点以校园最新信息为准。",14,GRAY);
  status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  HelpCapture capture=poster=new HelpCapture(this,col,words,status);
  capture.verified();
  LinearLayout matches=new LinearLayout(this);matches.setOrientation(LinearLayout.VERTICAL);
  words.addTextChangedListener(new android.text.TextWatcher(){
   public void beforeTextChanged(CharSequence t,int a,int b,int c){}
   public void onTextChanged(CharSequence t,int a,int b,int c){matches.removeAllViews();}
   public void afterTextChanged(android.text.Editable t){}
  });
  button("查找最新场次",()->{
   String draft=words.getText().toString();
   if(PosterMatch.normalize(draft).length()<2){words.setError("请至少输入两个标题文字");return;}
   Api origin=api;int epoch=readSerial;
   matches.removeAllViews();
   job(()->{
    JSONObject fresh=origin.get("/api/state");
    List<JSONObject> options=PosterMatch.matches(fresh.getJSONArray("events"),fresh.getLong("updated")/1000,draft);
    return ()->{
     if(epoch!=readSerial||poster!=capture||origin!=api||!foreground||!isStudent()||!draft.contentEquals(words.getText()))return;
     state=fresh;
     status.setText(options.isEmpty()?"未找到公开场次。请核对错字，或只保留标题关键词。":
       "找到 "+options.size()+" 场。"+(options.size()>8?"仅展示最前 8 场，可继续缩小范围。":"")+"点选核对日程，不会自动报名。");
     for(JSONObject e:options.subList(0,Math.min(8,options.size()))){
      Button row=new Button(this);row.setAllCaps(false);row.setSingleLine(false);
      row.setMinHeight(dp(56));row.setTextSize(16);row.setTextColor(INK);
      row.setText(e.optString("title")+"\n"+stamp(e.optLong("starts"))+" · "+CampusProfile.current().venue(e.optString("place"))+" · 核对日程");
      row.setOnClickListener(v->{if(!working&&poster==capture&&draft.contentEquals(words.getText()))checkSchedule(e,row);});
      matches.addView(row,new LinearLayout.LayoutParams(-1,-2));
     }
    };
   });
  });
  col.addView(matches);
  PeerPage.secondary(button("返回发现",this::home));
 }
 private void checkSchedule(JSONObject original){checkSchedule(original,null);}
 private void checkSchedule(JSONObject original,View selectedRow){
  LinearLayout source=col;
  if(!foreground||!isStudent())return;
  Api origin=api;int epoch=readSerial;
  PlanApi client=new PlanApi(origin,me.optString("user"));
  job(()->{
   PlanApi.Snapshot current=client.read();
   JSONObject event=TicketAction.find(current.state,"events","id",original.optInt("id"));
   return ()->{
    if(epoch!=readSerial||origin!=api||!foreground||!isStudent()||source!=col
        ||(selectedRow!=null&&!selectedRow.isAttachedToWindow()))return;
    state=current.state;
    if(!ScheduleCheck.unchanged(original,event,current.now)){
     home();note("场次已变化，请重新选择并核对。");return;
    }
    show(event,current);
   };
  });
 }
 private void show(JSONObject e){show(e,null);}
 private void show(JSONObject e,PlanApi.Snapshot current){
  detail=true;page(e.optString("title"));
  text(CampusProfile.current().venue(e.optString("place")),21,BRAND);text(stamp(e.optLong("starts"))+" — "+stamp(e.optLong("ends")),16,INK);
  text("名额 "+e.optInt("capacity")+" 人 · 已确认 "+e.optInt("booked")+" 人",16,GRAY);
  text("报名截止 "+stamp(e.optLong("deadline"))+"  "+ticket(e),16,GRAY);
  if(isStudent()&&ScheduleCheck.visible(e,state.optLong("updated")/1000)){
   if(current!=null){
    List<String> notes=ScheduleCheck.warnings(current,e);
    text(notes.isEmpty()?"已核对的活动没有重叠":String.join("\n",notes),16,notes.isEmpty()?INK:0xff924012);
    text(stamp(current.now)+" 核对 · 仅含校园计划与有效票，不含系统日历和实际路程。",14,GRAY);
   }
   PeerPage.secondary(button(current==null?"检查日程冲突":"重新核对日程",()->checkSchedule(e)));
  }
  if("student".equals(me.optString("role"))&&ticket(e).isEmpty()&&e.optLong("register_at")<=state.optLong("updated")/1000&&e.optLong("deadline")>state.optLong("updated")/1000)
   button("报名或加入候补",()->new AlertDialog.Builder(this).setTitle("确认参加？").setMessage(e.optString("title")+"\n名额已满时将加入候补，以服务端状态为准。").setNegativeButton("取消",null).setPositiveButton("确认", (d,w)->job(()->{
    api.post("/api/join","id",e.optString("id"));
    JSONObject updated=api.get("/api/state");return ()->{state=updated;tab=3;home();};
   })).show());
  if("student".equals(me.optString("role"))){
   String move=TicketAction.moveNotice(state,e);
   if(!move.isEmpty()){
    text(move,16,0xff924012);
    if(isStudent()&&ResumeTasks.move(me.optString("user"),state,e.optInt("id"))!=null){
     String directions=TicketAction.find(state,"moveTasks","event_id",e.optInt("id")).optString("directions");
     if(!directions.isEmpty())text(directions,16,INK);
     text("仅记录答复，不会退票、签到或安排替代。",15,GRAY);
     for(String choice:new String[]{"ack","decline","help"})
      button(ResumeTasks.label(choice),()->acknowledgeMove(e,choice));
    }else if(isStudent()){
     JSONObject saved=TicketAction.find(state,"moveReceipts","event_id",e.optInt("id"));
     if(saved!=null)text("换场已答复 · "+ResumeTasks.label(saved.optString("choice")),16,INK);
    }
   }
   JSONObject t=TicketAction.find(state,"mine","event_id",e.optInt("id"));
   if(t!=null){
    String st=t.optString("state");
    if("in".equals(st)||"booked".equals(st)){
     button("in".equals(st)?"查看回执":"电子票与签到",()->entry(e,false));
     roundLink(e);
    }
    if("offered".equals(st)){
     text("候补确认截止 "+stamp(t.optLong("expires")),16,BRAND);
     String reason=TicketAction.blocked(e,t,state.optLong("updated")/1000,true);
     if(reason.isEmpty())button(TicketAction.label(t,true),()->manage(e,t,true));
     else if(!reason.equals(TicketAction.blocked(e,t,state.optLong("updated")/1000,false)))text(reason,15,GRAY);
    }
    if(!"in".equals(st)){
     String reason=TicketAction.blocked(e,t,state.optLong("updated")/1000,false);
     if(reason.isEmpty()){
      long stop="offered".equals(st)?Math.min(t.optLong("expires"),e.optLong("ends")):e.optLong("ends");
      text("办理截止 "+stamp(stop)+" 前，以服务端复核为准。",14,GRAY);
      button(TicketAction.label(t,false),()->manage(e,t,false)).setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff873526));
     }else text(reason,15,GRAY);
    }
   }
  }else if("gate".equals(me.optString("role"))&&e.optBoolean("can_checkin"))button("核验与入口统计",()->entry(e,true));
  button("添加到系统日历",()->calendar(e));
  button("返回",this::home);
 }
 private TextView chatLine(LinearLayout list,String line){
  TextView t=new TextView(this);t.setText(line);t.setTextColor(INK);t.setTextSize(16);
  t.setPadding(0,dp(8),0,dp(8));t.setLineSpacing(dp(3),1);
  list.addView(t);return t;
 }
 // A submitted turn belongs to a conversation, never to a detached input or reply list.
 private void receiveChat(Api origin,ChatTurn turn,int draft,JSONObject result){
  if(api!=origin||!turn.current(me,thread,revision))return;
  if(!turn.matches(result)){note("回复未能确认，请稍后再试。");return;}
  final ScrollView scroll=chatScroll;
  final LinearLayout list=chatList;
  if(draftVersion==draft&&turn.question.equals(Api.strip(chatDraft))){
   chatDraft="";
   if(scroll!=null&&chatInput!=null)chatInput.setText("");
  }
  String mine="我 · "+turn.question,response="小知 · "+result.optString("reply");
  revision=result.optString("seq");conversation.add(mine);conversation.add(response);
  if(scroll==null||list==null){unreadReply=true;return;}
  chatLine(list,mine);
  TextView latest=chatLine(list,response);
  latest.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  scroll.post(()->{if(chatScroll==scroll)scroll.smoothScrollTo(0,list.getTop()+latest.getTop());});
 }
 private void chat(){
  if(!ChatTurn.supported(me))return;
  final Api origin=api;
  final String session=thread;
  final ScrollView scroll=(ScrollView)col.getParent();
  chatScroll=scroll;
  if(isStudent()){
   button("哪一步没想通？",this::openHelp);
   text("校园咨询 · 涉及报名请在活动详情中确认。",15,GRAY);
  }else text("工作简报 · 只查询本账号可见的汇总，不代办业务。",15,GRAY);
  LinearLayout list=new LinearLayout(this);list.setOrientation(LinearLayout.VERTICAL);col.addView(list);
  for(String line:conversation)chatLine(list,line);
  EditText input=field(ChatTurn.prompt(me.optString("role")),false);
  chatList=list;chatInput=input;
  input.setSingleLine(false);input.setMaxLines(4);input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
  input.setImeOptions(input.getImeOptions()|android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
  input.setText(chatDraft);input.setSelection(input.length());
  input.addTextChangedListener(new android.text.TextWatcher(){
   public void beforeTextChanged(CharSequence s,int i,int n,int a){}
   public void onTextChanged(CharSequence s,int i,int b,int n){
    if(api==origin&&session.equals(thread)&&chatScroll==scroll){draftVersion++;chatDraft=s.toString();}
   }
   public void afterTextChanged(android.text.Editable s){}
  });
  scroll.post(()->{
   if(chatScroll!=scroll)return;
   int offset=unreadReply&&list.getChildCount()>0?list.getTop()+list.getChildAt(list.getChildCount()-1).getTop():chatOffset;
   scroll.scrollTo(0,offset);unreadReply=false;
  });
  button("发送",()->{
   String q=Api.strip(input.getText().toString());if(q.isEmpty()||q.length()>600){note("问题限 1 至 600 字");return;}
   if(!foreground||api!=origin||!session.equals(thread)||chatScroll!=scroll||!ChatTurn.supported(me))return;
   final ChatTurn turn=new ChatTurn(me,session,revision,q);
   final int pageVersion=chatEpoch,draft=draftVersion;
   job(()->{
    String model=turn.provider(origin);
    if(model.isEmpty())return ()->note("当前服务暂不支持云端问答，已保留问题。");
    return ()->{
     if(pageVersion!=chatEpoch||draftVersion!=draft||!foreground||api!=origin||!turn.current(me,thread,revision)||!input.isAttachedToWindow()||!q.equals(Api.strip(chatDraft))){note("输入已变化，请重新发送。");return;}
     String context=isStudent()?"相关校园查询结果":"当前角色可见的工作汇总";
     AlertDialog approval=new AlertDialog.Builder(this).setTitle("确认发送给小知")
       .setMessage("以下问题、最近五轮对话与"+context+"将发送至 "+model+"，请勿提供敏感信息。\n\n"+q)
       .setNegativeButton("取消",null).setPositiveButton("同意发送",(d,w)->{
        if(pageVersion!=chatEpoch||draftVersion!=draft||!foreground||api!=origin||!turn.current(me,thread,revision)||!input.isAttachedToWindow()||!q.equals(Api.strip(chatDraft))){note("请重新确认当前问题。");return;}
        job(()->{
         JSONObject result=turn.send(origin,model,()->chatEpoch==pageVersion);
         return ()->receiveChat(origin,turn,draft,result);
        });
       }).create();
     approval.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
     chatApproval=approval;approval.setOnDismissListener(d->{if(chatApproval==approval)chatApproval=null;});
     approval.show();
    };
   });
  });
 }
 @Override public void onBackPressed(){if(working)return;if(pairing){login(pairRegistration);return;}if(passPage!=null){leavePass();home();refresh();return;}if(api!=null&&(detail||tab!=0)){if(!detail)tab=0;home();}else super.onBackPressed();}
}
