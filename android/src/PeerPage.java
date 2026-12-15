package app.campusmind.mobile;

import android.app.AlertDialog;
import android.content.res.ColorStateList;
import android.os.*;
import android.view.View;
import android.view.WindowManager;
import android.widget.*;
import java.text.SimpleDateFormat;
import java.util.*;
import java.util.concurrent.Executor;

/** Rebuild from the server after each decision, on resume and when a hold expires. */
final class PeerPage {
 private static final int INK=0xff232136,BRAND=0xff513ca1,GRAY=0xff575567;
 private final Main host;
 private final PeerApi service;
 private final Executor io;
 private final Runnable denied;
 private final Handler ui=new Handler(Looper.getMainLooper());
 private final Runnable poll=()->load(null,null);
 private final Runnable expire=this::expire;
 private final TextView status,intro;
 private StudyRoom room;
 private final Button refresh;
 private final LinearLayout list;
 private AlertDialog prompt;
 private PeerApi.Snapshot displayed;
 private volatile long epoch;
 private long until;
 private boolean active,closed,busy;

 PeerPage(Main host,Api api,String uid,Executor io,Runnable back,Runnable denied){
  this.host=host;this.io=io;this.denied=denied;
  service=new PeerApi(api,uid);
  host.page("15 分钟互助");
  intro=host.text("在网页端「伙伴」预留时段。确认后可进入学习室，结束后可从原预约复测。时间均为北京时间。",15,GRAY);
  status=host.text("",15,BRAND);
  status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  refresh=secondary(host.button("刷新我的预约",poll));
  secondary(host.button("返回",back));
  list=new LinearLayout(host);
  list.setOrientation(LinearLayout.VERTICAL);
  host.col.addView(list,new LinearLayout.LayoutParams(-1,-2));
  resume();
 }
 static Button secondary(Button b){
  b.setTextColor(BRAND);
  b.setBackgroundTintList(ColorStateList.valueOf(0xffeeeaf9));
  return b;
 }
 static String at(long seconds){
  SimpleDateFormat fmt=new SimpleDateFormat("yyyy-MM-dd HH:mm:ss",Locale.CHINA);
  fmt.setTimeZone(TimeZone.getTimeZone("Asia/Shanghai"));
  return fmt.format(new Date(seconds*1000L));
 }
 static String range(PeerApi.Booking b){
  String from=at(b.starts),to=at(b.starts+900);
  return from+" – "+(from.regionMatches(0,to,0,10)?to.substring(11):to);
 }
 static String title(PeerApi.Booking b){
  String topic;
  switch(b.topic){
   case "boundary":topic="首尾相接";break;
   case "containment":topic="时段包含";break;
   case "travel":topic="转场时间";break;
   case "literature":topic="文献检索";break;
   default:topic="其他问题";
  }
  return (b.mentor?"我来讲解":"我要求助")+" · "+topic;
 }
 private static String label(PeerApi.Booking b){
  switch(b.state){
   case "held":return (b.mentor?"等待对方确认":"待我确认")+"\n答复截止 "+at(b.expires);
   case "accepted":return "已确认";
   case "declined":return "已拒绝";
   case "cancelled":return "已取消";
   case "expired":return "预留已过期";
   default:return "已结束";
  }
 }
 private void clear(){
  ui.removeCallbacks(poll);
  ui.removeCallbacks(expire);
  if(prompt!=null){AlertDialog old=prompt;prompt=null;old.dismiss();}
  displayed=null;until=0;
  list.removeAllViews();
 }
 void pause(){
  active=false;epoch++;busy=false;
  if(room!=null){room.pause();return;}
  clear();status.setText("返回后将重新核对预约。");
 }
 void close(){
  closed=true;
  if(room!=null){room.close();room=null;}
  pause();
 }
 void resume(){
  if(active||closed)return;
  active=true;
  if(room!=null)room.resume();else load(null,null);
 }
 private void enter(PeerApi.Booking row){
  if(!active||closed||room!=null||busy||prompt!=null||displayed==null||
    displayed.bookings.get(row.id)!=row||!row.canStudy()||SystemClock.elapsedRealtime()>=until)return;
  epoch++;clear();refresh.setVisibility(View.GONE);
  intro.setVisibility(View.GONE);
  room=new StudyRoom(host,service,row,io,status,list,this::leave);
  room.resume();
  ((View)host.col.getParent()).scrollTo(0,0);
 }
 private void leave(){
  if(!active||room==null||closed)return;
  room.close();room=null;
  intro.setVisibility(View.VISIBLE);
  refresh.setVisibility(View.VISIBLE);load(null,null);
 }
 private void expire(){
  clear();
  status.setText("正在核对最新状态…");
  if(!busy)ui.postDelayed(poll,1100L);
 }
 private boolean valid(PeerApi.Booking b,String action){
  return active&&!busy&&displayed!=null&&displayed.bookings.get(b.id)==b&&
    SystemClock.elapsedRealtime()<until&&b.permits(action);
 }
 private void load(PeerApi.Booking row,String action){
  if(!active||busy||prompt!=null||room!=null)return;
  boolean submit=row!=null;
  if(submit&&!valid(row,action))return;
  final long serial=++epoch,cutoff=until,start=SystemClock.elapsedRealtime();
  busy=true;refresh.setEnabled(false);
  ui.removeCallbacks(poll);
  if(submit)clear();
  status.setText(submit?"正在核对并提交…":"正在同步我的预约…");
  io.execute(()->{
   if(serial!=epoch)return;
   try{
    PeerApi.Snapshot result=submit?service.respond(row,action,
      ()->serial==epoch&&SystemClock.elapsedRealtime()<cutoff):service.read();
    ui.post(()->finish(serial,start,result,submit,null));
   }catch(Exception error){
    ui.post(()->finish(serial,start,null,submit,error));
   }
  });
 }
 private void finish(long serial,long start,PeerApi.Snapshot data,boolean submit,Exception error){
  if(serial!=epoch||!active||host.isFinishing()||host.isDestroyed())return;
  busy=false;refresh.setEnabled(true);clear();
  if(error instanceof SecurityException){denied.run();return;}
  if(error!=null||data==null||SystemClock.elapsedRealtime()-start>=25000L){
   boolean conflict=error instanceof Api.Rejected&&((Api.Rejected)error).status==409;
   status.setText(conflict?"预约或日程已有变化，请核对最新安排。":
     submit?"结果尚未确认。将重新查询，不会重复提交。":"暂时无法同步。请检查网络后刷新。");
   ui.postDelayed(poll,submit?3000L:30000L);return;
  }
  displayed=data;
  until=start+30000L;
  for(PeerApi.Booking b:data.bookings.values()){
   if(b.deadline()>0)until=Math.min(until,start+(b.deadline()-data.now)*1000L-999);
  }
  long remaining=until-SystemClock.elapsedRealtime();
  if(remaining<=0){expire();return;}
  status.setText(data.bookings.isEmpty()?"暂无互助预约":"已同步 · "+at(data.now));
  LinearLayout parent=host.col;
  host.col=list;
  try{
   // Pending answers first, then scheduled meetings and recent history.
   ArrayList<PeerApi.Booking> rows=new ArrayList<>(data.bookings.values());
   rows.sort(Comparator.comparingInt(b->b.permits("accept")?0:b.deadline()>0?1:2));
   for(PeerApi.Booking b:rows){
    host.text(title(b),20,INK);
    host.text(range(b),16,INK);
    host.text(label(b)+"  ·  预约尾号 "+b.id.substring(28),15,b.deadline()>0?BRAND:GRAY);
    if(b.canStudy())host.button("ended".equals(b.state)&&!b.mentor&&!"other".equals(b.topic)?
      "检测、复测与回执":"进入学习室",()->enter(b));
    if(b.permits("accept")){
     host.button("接受预约",()->ask(b,"accept"));
     secondary(host.button("拒绝预约",()->ask(b,"decline")));
    }else if(b.permits("cancel"))secondary(host.button("取消预约",()->ask(b,"cancel")));
   }
  }finally{host.col=parent;}
  if(submit)host.note("已读取最新预约，请核对状态。");
  ui.postDelayed(expire,remaining);
  if(remaining>15000L)ui.postDelayed(poll,12000L);
 }
 private void ask(PeerApi.Booking b,String action){
  if(prompt!=null)return;
  if(!valid(b,action)){host.note("正在核对预约，请稍后再试。");return;}
  String verb="accept".equals(action)?"接受":"decline".equals(action)?"拒绝":"取消";
  String effect="accept".equals(action)?"确认后请预留这 15 分钟。":"这条预约将作废，原活动和电子票不变。";
  ui.removeCallbacks(poll);
  prompt=new AlertDialog.Builder(host).setTitle(verb+"这条预约？")
    .setMessage(title(b)+"\n"+range(b)+"（北京时间）\n"+label(b)+"\n预约尾号 "+b.id.substring(28)+"\n"+effect)
    .setNegativeButton("返回",null)
    .setPositiveButton("确认"+verb,(d,w)->{
     if(prompt!=d||!valid(b,action))return;
     prompt=null;load(b,action);
    }).create();
  prompt.setOnDismissListener(d->{if(prompt==d){prompt=null;ui.post(poll);}});
  prompt.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  prompt.show();
  prompt.getButton(AlertDialog.BUTTON_POSITIVE).setFilterTouchesWhenObscured(true);
 }
}
