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
 final ExecutorService io=Executors.newSingleThreadExecutor();
 LinearLayout root;
 LinearLayout col;
 TaskNotice notice;
 EntryPass passPage;
 RoundPage rounds;
 PeerPage peers;
 int awaitingPeer;
 JSONObject dailyPick;
 long lastPeerTime;
 Button peerReminder;
 HelpPage help;
 HelpCapture poster;
 boolean inLibrary;
 PlanPage plan;
 AlertDialog ticketConfirm;
 Today today;
 String syncError="";
 boolean foreground,reading;
 volatile int readSerial;
 final Handler ticker=new Handler(Looper.getMainLooper());
 final Runnable reread=this::readToday;
 TextView syncStatus;
 // Keep the controls mounted across foreground reads. Replacing the page would lose focus.
 TextView change,impact,detailsText;
 TextView copilotTimeTitle,copilotTimeDetail,copilotConflictTitle,copilotConflictDetail;
 TextView copilotPendingTitle,copilotPendingDetail,copilotReviewTitle,copilotReviewDetail;
 Button copilotTimeAction,copilotConflictAction,copilotPendingAction,copilotReviewAction;
 LinearLayout details;
 Button primary,expand;
 HomeCard card;
 boolean confirmChangedAction;
 long targetId,targetVersion;
 void closeTicket(){if(ticketConfirm!=null){ticketConfirm.dismiss();ticketConfirm=null;}}
 String chatDraft="";
 ScrollView chatScroll;
 EditText chatInput;
 LinearLayout chatList;
 int draftVersion;
 boolean unreadReply;
 int chatOffset;
 AlertDialog chatApproval;
 volatile int chatEpoch;
 void leavePass(){if(passPage!=null){passPage.close();passPage=null;}}
 void leaveRounds(){if(rounds!=null){rounds.close();rounds=null;}}
 void leavePeers(){if(peers!=null){peers.close();peers=null;}}
 void leaveHelp(){if(help!=null){help.close();help=null;}}
 void openHelp(){
  if(!foreground||working||!isStudent()||help!=null)return;
  detail=true;
  help=new HelpPage(this,api,me.optString("user"),io,this::home,this::openPeers,this::helpEvent,
    ()->{login(false);note("账号已变化，请重新登录。");});
 }
 void helpEvent(int id){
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
 void openPeers(){
  if(!foreground||!isStudent()||peers!=null)return;
  detail=true;
  peers=new PeerPage(this,api,me.optString("user"),io,this::home,
    ()->{login(false);note("请重新登录，核对互助权限和本人预约。");});
 }
 void openCurrentTicket(int id){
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
 void roundLink(JSONObject event){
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
 ShareDraft incoming;
 AlertDialog incomingDialog;
 final Runnable expireShare=()->{
  if(incoming!=null){dropShare();note("这次分享已过期，请重新分享。");}
 };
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
 void entry(JSONObject event,boolean worker){
  leavePass();detail=true;
  passPage=new EntryPass(this,api,io,event,worker,()->{leavePass();home();refresh();});
 }

 Api api;
 JSONObject state,me;
 int tab;
 boolean working,detail;
 String query="",thread=UUID.randomUUID().toString(),revision="0";
 final List<String> conversation=new ArrayList<>();
 static final int INK=0xff232136,BRAND=0xff513ca1,GRAY=0xff575567;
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
 static final int PAIR_CAMERA=3243;
 CameraScan pairCamera;
 Runnable pairPermission;
 boolean pairing,pairRegistration;
 String stamp(long seconds){
  SimpleDateFormat f=new SimpleDateFormat("M月d日 HH:mm",Locale.CHINA);f.setTimeZone(TimeZone.getTimeZone("Asia/Shanghai"));return f.format(new Date(seconds*1000));
 }
 String ticket(JSONObject e){
  JSONArray mine=state.optJSONArray("mine");
  if(mine!=null)for(int i=0;i<mine.length();i++){
   JSONObject t=mine.optJSONObject(i);
   if(t!=null&&t.optInt("event_id")==e.optInt("id"))switch(t.optString("state")){
    case "booked":return "已报名";case "offered":return t.optLong("expires")<=state.optLong("updated")/1000?"候补已过期":"候补待确认";case "waiting":return "候补中";case "in":return "已签到";
   }
  }
  return "";
 }
 void refresh(){job(()->{JSONObject data=api.get("/api/state");return ()->{state=data;home();};});}
 void home(){home(true);}
 void home(boolean update){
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
    if(student){
     if(!TicketAction.moveNotice(state,e).isEmpty())text("场地已调整 · 待回执",15,0xff924012);
     String receipt=ResumeTasks.receiptLabel(state,e);
     if(!receipt.isEmpty())text(receipt,15,BRAND);
    }
    if(gate)button("核验与入口统计",()->entry(e,true));
    else if("已报名".equals(ticket(e))||"已签到".equals(ticket(e))){
     button("已签到".equals(ticket(e))?"查看回执":"电子票与签到",()->entry(e,false));
     roundLink(e);
    }
   }
   if(tab==0&&events.indexOf(e)==2)break;
  }
 }
 // A submitted turn belongs to a conversation, never to a detached input or reply list.
 @Override public void onBackPressed(){if(working)return;if(pairing){login(pairRegistration);return;}if(passPage!=null){leavePass();home();refresh();return;}if(api!=null&&(detail||tab!=0)){if(!detail)tab=0;home();}else super.onBackPressed();}

 MainTodayUi todayUi; MainLoginUi loginUi; MainTicketUi ticketUi; MainShareUi shareUi; MainChatUi chatUi;
 MainTodayUi todayUi(){if(todayUi==null)todayUi=new MainTodayUi(this);return todayUi;}
 MainLoginUi loginUi(){if(loginUi==null)loginUi=new MainLoginUi(this);return loginUi;}
 MainTicketUi ticketUi(){if(ticketUi==null)ticketUi=new MainTicketUi(this);return ticketUi;}
 MainShareUi shareUi(){if(shareUi==null)shareUi=new MainShareUi(this);return shareUi;}
 MainChatUi chatUi(){if(chatUi==null)chatUi=new MainChatUi(this);return chatUi;}
 void leavePoster(){todayUi().leavePoster();}
 boolean isStudent(){return todayUi().isStudent();}
 void stopReading(){todayUi().stopReading();}
 void readToday(){todayUi().readToday();}
 void nextCard(){todayUi().nextCard();}
 void todayBubbles(){todayUi().todayBubbles();}
 void planLink(){todayUi().planLink();}
 void primaryAction(){todayUi().primaryAction();}
 void openPlan(){todayUi().openPlan();}
 void resumeTask(ResumeTasks.Task row){ticketUi().resumeTask(row);}
 void closeChatApproval(){chatUi().closeChatApproval();}
 void dropShare(){shareUi().dropShare();}
 boolean acceptShare(Intent intent){return shareUi().acceptShare(intent);}
 void promptShare(){shareUi().promptShare();}
 void stopPair(){loginUi().stopPair();}
 void login(boolean registration){loginUi().login(registration);}
 void reminders(){ticketUi().reminders();}
 void renderPending(){ticketUi().renderPending();}
 void posterSearch(){ticketUi().posterSearch();}
 void show(JSONObject e){ticketUi().show(e);}
 void show(JSONObject e,PlanApi.Snapshot current){ticketUi().show(e,current);}
 void chat(){chatUi().chat();}
}
