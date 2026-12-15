package app.campusmind.mobile;

import android.app.AlertDialog;
import android.os.*;
import android.view.WindowManager;
import android.widget.*;
import java.io.IOException;
import java.util.concurrent.Executor;
import static app.campusmind.mobile.PeerPage.at;
import static app.campusmind.mobile.PeerPage.secondary;

/** A booking-scoped child of PeerPage. Never save question choices to disk or replay a write. */
final class StudyRoom {
 private static final int INK=0xff232136,BRAND=0xff513ca1,GRAY=0xff575567;
 private final Main host;
 private final PeerApi service;
 private final PeerApi.Booking booking;
 private final Executor io;
 private final TextView status;
 private final LinearLayout content;
 private final Handler ui=new Handler(Looper.getMainLooper());
 private final Runnable poll=()->load(new String[]{"action","read"});
 private final Runnable expire=this::expire;
 private volatile long epoch;
 private boolean closed,active,busy;
 private long until;
 private StudyRoomState state;
 private AlertDialog prompt;
 private final StudyRoomState.Draft draft=new StudyRoomState.Draft();

 StudyRoom(Main host,PeerApi service,PeerApi.Booking booking,Executor io,TextView status,
           LinearLayout container,Runnable back){
  this.host=host;this.service=service;this.booking=booking;this.io=io;this.status=status;
  LinearLayout parent=host.col;
  host.col=container;
  try{
   secondary(host.button("返回我的预约",()->{if(active&&!closed)back.run();}));
   secondary(host.button("刷新学习室",poll));
   content=new LinearLayout(host);
   content.setOrientation(LinearLayout.VERTICAL);
   container.addView(content,new LinearLayout.LayoutParams(-1,-2));
  }finally{host.col=parent;}
 }
 void resume(){
  if(active||closed)return;
  active=true;poll.run();
 }
 void pause(){
  active=false;epoch++;busy=false;
  ui.removeCallbacks(poll);
  hide();draft.clear();status.setText("返回后重新核对学习室。");
 }
 void close(){closed=true;pause();}
 private void hide(){
  ui.removeCallbacks(expire);
  if(prompt!=null){AlertDialog old=prompt;prompt=null;old.dismiss();}
  state=null;draft.suspend();
  content.removeAllViews();
 }
 private void expire(){
  hide();
  status.setText("正在重新核对时段与权限…");
  ui.removeCallbacks(poll);
  if(!busy)ui.postDelayed(poll,1100);
 }
 private boolean current(StudyRoomState shown){
  return active&&!closed&&shown!=null&&state==shown&&SystemClock.elapsedRealtime()<until;
 }
 private interface Command{String[] make()throws IOException;}
 private void send(StudyRoomState shown,Command command){
  if(!current(shown)||busy||prompt!=null){host.note("请等待同步后再试。");return;}
  try{load(command.make());}catch(IOException invalid){host.note("请核对当前选项。");}
 }
 private void load(String[] command){
  if(!active||closed||busy||prompt!=null)return;
  final boolean write=!"read".equals(command[1]);
  final long start=SystemClock.elapsedRealtime(),serial=++epoch,cutoff=until;
  busy=true;
  if("answer".equals(command[1])){
   draft.suspend();
   for(int i=0;i<content.getChildCount();i++){
    var child=content.getChildAt(i);
    if(child instanceof Button)child.setEnabled(false);
    if(child instanceof RadioGroup group){
     for(int j=0;j<group.getChildCount();j++)group.getChildAt(j).setEnabled(false);
    }
   }
  }
  ui.removeCallbacks(poll);
  if(write||state==null)status.setText(write?"正在提交…":"正在同步学习室…");
  io.execute(()->{
   if(serial!=epoch)return;
   try{
    var raw=service.study(booking,()->serial==epoch&&(!write||SystemClock.elapsedRealtime()<cutoff),command);
    var view=new StudyRoomState(raw,booking.topic,booking.starts,booking.mentor);
    ui.post(()->received(serial,start,write,view,null));
   }catch(Exception error){
    ui.post(()->received(serial,start,write,null,error));
   }
  });
 }
 private void received(long serial,long start,boolean write,StudyRoomState view,Exception error){
  if(!active||closed||serial!=epoch||host.isFinishing()||host.isDestroyed())return;
  busy=false;
  if(error!=null||view==null||SystemClock.elapsedRealtime()-start>=25000){
   hide();
   if(error instanceof SecurityException||error instanceof Api.Rejected e&&(e.status==401||e.status==403)){
    draft.clear();
    status.setText("预约或访问权限已变化。请返回核对预约和登录身份。");return;
   }
   boolean conflict=error instanceof Api.Rejected&&((Api.Rejected)error).status==409;
   status.setText(conflict?"记录已变化，将重新核对。":write?
    "提交结果尚未确认，将读取最新记录，不会重发。":"暂时无法同步，请检查网络后刷新。");
   ui.postDelayed(poll,write?2000:15000);
   return;
  }
  ui.removeCallbacks(expire);
  until=start+Math.min(30,view.refreshAt-view.now)*1000-999;
  long left=until-SystemClock.elapsedRealtime();
  if(left<=0){expire();return;}
  boolean same=view.quiz!=null&&view.quiz.sameAttempt(state==null?null:state.quiz);
  draft.show(view.quiz);
  // Keep a live answer form in place while polling. Its callbacks still refer to this attempt.
  if(write||!same||!state.window.equals(view.window)){
   state=view;render(view);
  }
  status.setText("学习室 · 已同步 "+at(view.now));
  ui.postDelayed(expire,left);
  long interval=view.window.equals("open")&&view.quiz==null?5000:15000;
  if(interval<left)ui.postDelayed(poll,interval);
 }

 private void confirm(StudyRoomState view,String title,String message,Command command){
  if(!current(view)||prompt!=null||busy){host.note("请等待同步后再试。");return;}
  ui.removeCallbacks(poll);
  prompt=new AlertDialog.Builder(host).setTitle(title).setMessage(message)
   .setNegativeButton("返回",null).setPositiveButton("确认",(d,w)->{
    if(prompt!=d||!current(view))return;
    prompt=null;send(view,command);
   }).create();
  prompt.setOnDismissListener(d->{if(prompt==d){prompt=null;ui.post(poll);}});
  prompt.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  prompt.show();
  prompt.getButton(AlertDialog.BUTTON_POSITIVE).setFilterTouchesWhenObscured(true);
 }
 private void render(StudyRoomState view){
  LinearLayout parent=host.col;
  content.removeAllViews();host.col=content;
  try{
   host.text(PeerPage.title(booking)+"\n"+PeerPage.range(booking)+"（北京时间） · 尾号 "+booking.id.substring(28),15,GRAY);
   if(view.quiz!=null){quiz(view);return;}
   boolean open=view.window.equals("open");
   host.text(open?"互助白板":view.window.equals("before")?"尚未开始":"讲解时段已结束",20,INK);
   host.text(open?"仅可发送下方预设文字，双方在本预约中可见。":
    view.window.equals("before")?"白板将于 "+at(booking.starts)+" 开放。":"白板已转为只读。",15,GRAY);
   if(!view.lines.isEmpty()){
    int start=Math.max(0,view.lines.size()-12);
    if(start>0)host.text("最近 12 条消息",14,GRAY);
    for(int i=start;i<view.lines.size();i++)host.text(view.lines.get(i),16,INK);
   }
   if(booking.mentor)host.text("引导提问",20,BRAND);
   if(!open)for(String card:view.prompts)host.text(card,16,INK);
   if(view.lines.size()>=60)host.text("本场白板已满。",15,GRAY);
   else for(int i=0;i<view.options.size();i++){
    final int index=i;
    secondary(host.button("发送 · "+view.options.get(i),()->send(view,()->view.say(index))))
      .setFilterTouchesWhenObscured(true);
   }
   if(view.canFinish)host.button("我已听完，开始独立检测",()->confirm(view,"结束讲解？",
    "开始后不能再发送白板反馈。独立完成两题后再提交。",view::finish));
   if(!booking.mentor&&booking.topic.equals("other"))host.text("此主题仅提供讲解，暂无检测。",15,GRAY);
  }finally{host.col=parent;}
 }
 private void quiz(StudyRoomState view){
  StudyRoomState.Quiz test=view.quiz;
  host.text((test.round==1?"即时检测":"次日复测")+(test.score>=0?" · 首答回执":""),20,INK);
  if(test.opens>0)host.text("复测窗口（北京时间）\n"+at(test.opens)+" 至 "+at(test.closes),15,BRAND);
  if(test.round==2)host.text("即时检测首答 "+test.firstScore+" / 2",16,GRAY);
  if(test.stage.equals("missed")){host.text("复测已过期，未作答不记错。",16,GRAY);return;}
  if(test.stage.equals("waiting"))host.text("次日复测尚未开放，请在上述时段从这条预约返回。",16,INK);
  if(test.ready)host.text("两题一次提交，首答不能修改。离开或切到后台会清空未提交的选择。"+
   (test.round==1?"提交后 20 至 28 小时可复测。":""),15,GRAY);
  else host.text("本次答对 "+test.score+" / 2 · 仅作练习，不计入成绩。",16,BRAND);
  for(int i=0;i<test.questions.size();i++){
   var question=test.questions.get(i);
   host.text((i+1)+" · "+question.prompt,17,INK);
   if(!test.ready){host.text(test.receipts.get(i),16,GRAY);continue;}
   final int index=i;
   RadioGroup group=new RadioGroup(host);
   group.setSaveEnabled(false);
   content.addView(group);
   for(int j=0;j<question.choices.size();j++){
    RadioButton option=new RadioButton(host);
    option.setText(question.choices.get(j));option.setTextSize(16);option.setTextColor(INK);
    option.setMinHeight(Math.round(48*host.getResources().getDisplayMetrics().density));
    option.setId(android.view.View.generateViewId());
    option.setSaveEnabled(false);option.setFilterTouchesWhenObscured(true);
    group.addView(option);
    if(draft.choice(i)==j)group.check(option.getId());
   }
   group.setOnCheckedChangeListener((g,id)->{
    if(current(view))draft.choose(index,g.indexOfChild(g.findViewById(id)));
   });
  }
  if(test.ready)host.button("核对并提交首答",()->{
   int a=draft.choice(0),b=draft.choice(1);
   if(a<0||b<0){host.note("请先完成两题。");return;}
   confirm(view,"确认提交这两项首答？","1 · "+test.questions.get(0).choices.get(a)+"\n2 · "+
    test.questions.get(1).choices.get(b)+"\n提交后无法修改。",()->test.answer(a,b));
  }).setFilterTouchesWhenObscured(true);
 }
}
