package app.campusmind.mobile;

import android.app.AlertDialog;
import android.content.res.ColorStateList;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.TextView;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;
import java.util.concurrent.Executor;
import java.util.concurrent.FutureTask;
import org.json.JSONObject;

/** One wallet detail. A reply only follows a live, explicit confirmation on this screen. */
final class RoundPage {
 private static final int INK=0xff232136, BRAND=0xff513ca1, GRAY=0xff575567, ALERT=0xff924012;
 private final Main host;
 private final RoundApi rounds;
 private final Executor executor;
 private final Runnable denied;
 private final int eventId;
 private final String title;
 private final Handler ui=new Handler(Looper.getMainLooper());
 private final Runnable tick=this::tick, poll=()->load(null);
 private final TextView headline,slot,attendance,warning,explanation,proof,remaining,sync;
 private final Button agree,decline,refresh;
 private AlertDialog prompt;
 private RoundApi.Snapshot displayed;
 private FutureTask<Void> request;
 private volatile long epoch;
 private long deadline,validUntil,observed;
 private boolean active,closed,writing;
 private int errors;

 RoundPage(Main host,Api api,String uid,Executor executor,JSONObject event,Runnable ticket,Runnable back,Runnable denied){
  this.host=host;this.executor=executor;this.denied=denied;
  rounds=new RoundApi(api,uid);
  eventId=event.optInt("id");title=event.optString("title");
  host.page("工位分轮与回执");
  host.text(title,19,INK);
  host.text("以下均为北京时间，地点以最新电子票为准。",14,GRAY);
  headline=host.text("",22,BRAND);
  headline.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  slot=host.text("",18,INK);
  attendance=host.text("",16,INK);
  warning=host.text("",16,ALERT);
  explanation=host.text("",15,GRAY);
  proof=host.text("",14,GRAY);
  remaining=host.text("",15,INK);
  agree=host.button("同意调整",()->ask("agree"));
  decline=host.button("无法参加",()->ask("decline"));
  secondary(decline);
  sync=host.text("",14,GRAY);
  refresh=host.button("刷新进度",poll);
  secondary(refresh);
  host.button("查看原票与签到",ticket);
  Button returnToWallet=host.button("返回票夹",back);
  secondary(returnToWallet);
  resume();
 }

 private static void secondary(Button button){
  button.setTextColor(BRAND);
  button.setBackgroundTintList(ColorStateList.valueOf(0xffeeeaf9));
 }
 private static String at(long seconds){
  SimpleDateFormat fmt=new SimpleDateFormat("yyyy-MM-dd HH:mm:ss",Locale.CHINA);
  fmt.setTimeZone(TimeZone.getTimeZone("Asia/Shanghai"));
  return fmt.format(new Date(seconds*1000L));
 }
 private static String range(long start,long end){
  String a=at(start),b=at(end);
  return a+" – "+(a.regionMatches(0,b,0,10)?b.substring(11):b);
 }
 private static void show(TextView label,String value){
  label.setText(value);
  label.setVisibility(value.isEmpty()?View.GONE:View.VISIBLE);
 }
 private void dismiss(){
  if(prompt!=null){AlertDialog old=prompt;prompt=null;old.dismiss();}
 }
 private void hide(){
  dismiss();displayed=null;deadline=validUntil=0;
  agree.setVisibility(View.GONE);decline.setVisibility(View.GONE);
  for(TextView t:new TextView[]{slot,attendance,warning,explanation,proof,remaining})show(t,"");
  ui.removeCallbacks(tick);
 }
 void pause(){
  active=false;epoch++;
  ui.removeCallbacks(poll);
  if(request!=null){request.cancel(false);request=null;}
  hide();headline.setText("已暂停");
  sync.setText("返回前台后重新核对。");
 }
 void resume(){
  if(active||closed)return;
  active=true;errors=0;
  headline.setText(writing?"正在核对答复结果…":"正在核对工位…");
  writing=false;load(null);
 }
 void close(){closed=true;pause();}

 private void schedule(long delay){
  ui.removeCallbacks(poll);
  if(active)ui.postDelayed(poll,delay);
 }
 private void load(String action){
  if(!active||closed||request!=null||prompt!=null)return;
  final RoundApi.Snapshot source=displayed;
  final boolean submit=action!=null;
  if(submit&&!canReply(action))return;
  ui.removeCallbacks(poll);
  refresh.setEnabled(false);
  agree.setEnabled(false);decline.setEnabled(false);
  final long requestEpoch=++epoch, start=SystemClock.elapsedRealtime();
  final long cutoff=Math.min(deadline,validUntil);
  writing=submit;
  if(submit){hide();headline.setText("正在核对并提交答复…");}
  sync.setText(submit?"仅提交本次答复，不自动重发。":"正在与网页端同步…");
  request=new FutureTask<>(()->{
   if(requestEpoch!=epoch)return null;
   try{
    RoundApi.Snapshot result=submit
      ?rounds.respond(source,action,()->requestEpoch==epoch&&SystemClock.elapsedRealtime()<cutoff)
      :rounds.read(eventId);
    ui.post(()->finish(requestEpoch,result,start,submit,null));
   }catch(Exception error){
    ui.post(()->finish(requestEpoch,null,start,submit,error));
   }
   return null;
  });
  executor.execute(request);
 }
 private void finish(long serial,RoundApi.Snapshot data,long start,boolean submit,Exception error){
  if(serial!=epoch||!active||closed||host.isFinishing()||host.isDestroyed())return;
  request=null;writing=false;refresh.setEnabled(true);
  agree.setEnabled(true);decline.setEnabled(true);
  if(error instanceof SecurityException){hide();denied.run();return;}
  if(error!=null||data==null||SystemClock.elapsedRealtime()-start>25000L){
   hide();
   boolean conflict=error instanceof Api.Rejected&&((Api.Rejected)error).status==409;
   headline.setText(conflict?"征询已变化":submit?"答复结果待核对":"暂时无法核对工位");
   sync.setText(submit?"请查看最新答复，系统只会刷新进度，不会重发。":"请检查网络后刷新。原票不变。");
   long delay=Math.min(60000L,4000L<<Math.min(4,errors++));
   schedule(submit?1000L:delay);
   return;
  }
  errors=0;
  render(data,start);
  if(submit)host.note("答复已记录，请查看最新进度。");
 }
 private void render(RoundApi.Snapshot data,long start){
  hide();displayed=data;observed=start;
  validUntil=start+30000L;
  // API time has whole-second resolution. Stop offering actions before the uncertain final fraction.
  deadline=data.open()?start+(data.replyUntil-data.now)*1000L-999:0;
  sync.setText("最近同步 · "+at(data.now));
  switch(data.stage){
   case "none":headline.setText("暂无需要答复的分轮安排");break;
   case "pending":case "ready":
    boolean consented="agree".equals(data.choice);
    headline.setText("ready".equals(data.stage)?"全员已同意，待负责人确认":consented?"你已同意，等待其他成员":"能参加第二轮吗？");
    show(slot,"第二轮 · "+range(data.split,data.ends));
    show(explanation,"原票和签到时间不变。每个人单独答复，任一人拒绝或在确认前撤回同意，本次调整即终止。");
    show(remaining,"答复截止 · "+at(data.replyUntil));
    agree.setVisibility(data.canAgree()?View.VISIBLE:View.GONE);
    decline.setVisibility(data.canDecline()?View.VISIBLE:View.GONE);
    decline.setText(consented?"撤回同意":"无法参加");
    break;
   case "confirmed":
    headline.setText("我的分轮回执");
    show(slot,(data.round==1?"首轮":"第二轮")+" · 工位 "+data.deviceKey+"\n"+
        (data.round==1?range(data.starts,data.split):range(data.split,data.ends)));
    show(explanation,"原票和签到时间不变。回执仅用于核对工位，不能用于签到。");
    show(proof,"确认于 "+at(data.confirmedAt)+"\n回执编号 · "+data.receiptId);
    break;
   case "stale":headline.setText("分轮安排已失效");break;
   case "declined":headline.setText("decline".equals(data.choice)?"你已拒绝，本次征询已终止":"有成员拒绝，本次征询已终止");break;
   case "withdrawn":headline.setText("负责人已撤回征询");break;
   case "expired":headline.setText("答复已截止，本次调整未生效");break;
   default:throw new IllegalStateException();
  }
  if(!data.open()&&!"confirmed".equals(data.stage))
   show(explanation,"请以原票和最新活动详情为准。");
  schedule(12000L);
  tick();
 }
 private void tick(){
  ui.removeCallbacks(tick);
  if(!active||displayed==null)return;
  long now=SystemClock.elapsedRealtime();
  if(now>=validUntil||deadline>0&&now>=deadline){
   boolean due=deadline>0&&now>=deadline;
   hide();headline.setText(due?"正在核对截止状态…":"正在核对最新安排…");
   if(request==null)schedule(due?1100L:1000L);
   return;
  }
  RoundApi.Snapshot s=displayed;
  if(s.open()||"confirmed".equals(s.stage)){
   if(attendance.getVisibility()!=View.VISIBLE)show(attendance,"原签到时段 · "+range(s.checkinStart,s.checkinStop));
   String alert=s.now+(now-observed)/1000>=s.checkinStop?"原签到已截止，分轮不会延长签到时间。":
     s.round==2&&s.checkinStop<=s.split?"第二轮开始时签到已截止，请提前签到。":"";
   show(warning,alert);
  }
  if(s.open()){
   long left=(deadline-now+999L)/1000;
   String hint=left>3600?"":" · 剩余 "+left/60+" 分 "+left%60+" 秒";
   show(remaining,"答复截止 · "+at(s.replyUntil)+hint);
  }
  ui.postDelayed(tick,1000L);
 }
 private boolean canReply(String action){
  long now=SystemClock.elapsedRealtime();
  return active&&request==null&&displayed!=null&&now<validUntil&&now<deadline&&
    ("agree".equals(action)?displayed.canAgree():"decline".equals(action)&&displayed.canDecline());
 }
 private void ask(String action){
  if(prompt!=null)return;
  if(!canReply(action)){host.note("正在核对最新状态，请稍后再试。");return;}
  final RoundApi.Snapshot source=displayed;
  boolean yes="agree".equals(action);
  String decision=yes?"同意":"agree".equals(source.choice)?"撤回同意":"拒绝";
  String early=source.checkinStop<=source.split?"\n第二轮开始时签到已截止，请提前签到。":"";
  String effect=yes?"只记录你本人的同意。负责人确认前可撤回。":"这会终止整次调整，所有人保留原安排。";
  ui.removeCallbacks(poll);
  prompt=new AlertDialog.Builder(host).setTitle(yes?"同意改到第二轮？":decision+"？")
   .setMessage(title+"\n第二轮 · "+range(source.split,source.ends)+"\n原签到时段 · "+
       range(source.checkinStart,source.checkinStop)+"（北京时间）"+early+"\n"+effect+"原票不变。")
   .setNegativeButton("返回",null)
   .setPositiveButton("确认"+decision,(dialog,which)->{
    if(dialog!=prompt||displayed!=source||!canReply(action))return;
    prompt=null;
    load(action);
   }).create();
  prompt.setOnDismissListener(dialog->{
   if(prompt==dialog){prompt=null;schedule(0L);}
  });
  prompt.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  prompt.show();
  prompt.getButton(AlertDialog.BUTTON_POSITIVE).setFilterTouchesWhenObscured(true);
 }
}
