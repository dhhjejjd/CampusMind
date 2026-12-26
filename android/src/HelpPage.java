package app.campusmind.mobile;

import android.app.AlertDialog;
import android.content.res.ColorStateList;
import android.text.InputFilter;
import android.view.View;
import android.widget.*;
import java.util.*;
import java.util.concurrent.Executor;
import java.util.function.*;
import org.json.*;

/** A draft is held only by this page. Request text never accompanies the selected topic. */
final class HelpPage {
 private static final String[] KEYS={"boundary","containment","travel","literature","other"};
 private static final String[] LABELS={"时间首尾相接","时段包含关系","转场是否来得及","文献检索式","还没想清楚"};
 private static final int INK=0xff232136,GRAY=0xff575567,BRAND=0xff513ca1;
 private final Main host;
 private final HelpApi api;
 private final Executor io;
 private final Runnable denied,peers;
 private final IntConsumer event;
 private final TextView status,instructions;
 private final EditText text;
 private final LessonPanel lesson;
 private final LinearLayout records;
 final HelpCapture capture;
 private AlertDialog dialog;
 private volatile long epoch;
 private boolean busy,closed,visible;
 private String pendingKey="",pendingId="";

 HelpPage(Main h,Api client,String uid,Executor io,Runnable back,Runnable peers,IntConsumer event,Runnable denied){
  this.host=h;this.api=new HelpApi(client,uid);this.io=io;this.peers=peers;this.denied=denied;this.event=event;
  h.page("学习求助");
  instructions=h.text("写下卡住的一步，也可以直接选问题。离开本页会清除草稿。",15,GRAY);
  text=new EditText(h);text.setMinHeight(h.dp(54));text.setMinLines(2);text.setMaxLines(5);text.setHint("例如，两节课首尾相接，为什么不算冲突？");
  text.setFilters(new InputFilter[]{new InputFilter.LengthFilter(500)});
  text.setSaveEnabled(false);h.col.addView(text);
  status=h.text("",15,BRAND);status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  TextView feedback=h.text("可拍照提取文字，也可直接输入。先核对内容，再选择下一步。",14,GRAY);
  capture=new HelpCapture(h,h.col,text,feedback);
  h.text("先在站内分析，不发往云端。看到结果后，可以单独同意一次云端补充。",14,GRAY);
  h.button("先在站内分析",()->analyze(false));
  lesson=new LessonPanel(h,()->visible&&!closed&&!busy,this::practice,()->analyze(true));
  text.addTextChangedListener(new android.text.TextWatcher(){
   public void beforeTextChanged(CharSequence s,int i,int n,int a){}
   public void onTextChanged(CharSequence s,int i,int b,int n){}
   public void afterTextChanged(android.text.Editable s){
    if(!closed)lesson.reset();
   }
  });
  h.button("找人讲 15 分钟",()->create("peer"));
  PeerPage.secondary(h.button("等小班答疑",()->create("group")));
  h.text("我的进展",20,INK);
  PeerPage.secondary(h.button("核对最新进展",this::read));
  records=new LinearLayout(h);records.setOrientation(LinearLayout.VERTICAL);h.col.addView(records);
  PeerPage.secondary(h.button("预约回执与学习室",()->{if(!busy)peers.run();}));
  PeerPage.secondary(h.button("返回",back));
  resume();
 }
 void reviewShared(String value){
  if(!visible||closed||!ShareDraft.valid(value)||text.length()!=0)return;
  text.setText(value);text.setSelection(text.length());
  instructions.setText("来自系统分享。请先核对并删去个人信息，离开本页会清空草稿。");
  text.post(()->{
   if(!closed&&visible&&text.isAttachedToWindow()){
    text.requestFocus();
    text.requestRectangleOnScreen(new android.graphics.Rect(0,0,text.getWidth(),text.getHeight()));
   }
  });
 }
 private static String label(String key){
  for(int i=0;i<KEYS.length;i++)if(KEYS[i].equals(key))return LABELS[i];
  return LABELS[4];
 }
 // One confirmation state for tap-to-select, explanations and an explicit return to manual selection.
 static final class LessonPanel {
  final HelpApi.Lesson state=new HelpApi.Lesson();
  final LinearLayout panel;
  private final Main h;
  private final Consumer<Integer> practice;
  private final BooleanSupplier ready;
  private final Runnable supplement;
  private final TextView question;
  LessonPanel(Main host,BooleanSupplier ready,Consumer<Integer> practice,Runnable supplement){
   this.h=host;this.ready=ready;this.practice=practice;this.supplement=supplement;
   question=h.text("",16,INK);
   question.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
   panel=new LinearLayout(h);panel.setOrientation(LinearLayout.VERTICAL);h.col.addView(panel);
   render();
  }
  private static String title(String key){
   if("and".equals(key))return "同时满足";
   if("or".equals(key))return "至少一项";
   return label(key);
  }
  private static String example(String key){
   switch(key){
    case "and":return "两组关键词必须同时出现。";
    case "or":return "只出现一组关键词也可以。";
    case "boundary":return "一项刚结束，另一项同时开始。";
    case "containment":return "值班期间插入十分钟面谈。";
    default:return "间隔五分钟，步行需要八分钟。";
   }
  }
  private void info(String msg){
   TextView t=new TextView(h);t.setText(msg);t.setTextSize(16);t.setTextColor(INK);
   t.setPadding(0,h.dp(8),0,h.dp(8));panel.addView(t);
  }
  private Button action(String msg,Runnable act){
   Button b=new Button(h);b.setAllCaps(false);b.setText(msg);b.setTextSize(16);b.setMinHeight(h.dp(48));
   b.setSingleLine(false);b.setPadding(h.dp(10),h.dp(10),h.dp(10),h.dp(10));
   b.setBackgroundTintList(ColorStateList.valueOf(0xffeeeaf9));b.setTextColor(BRAND);
   long version=state.revision();
   b.setOnClickListener(v->{if(ready.getAsBoolean()&&state.revision()==version)act.run();});
   panel.addView(b,new LinearLayout.LayoutParams(-1,-2));return b;
  }
  void reset(){state.clear();render();}
  void close(){state.clear();panel.removeAllViews();question.setText("");}
  void render(){
   panel.removeAllViews();
   if(state.maySupplement)action("这次允许云端补充",supplement);
   JSONObject pair=state.contrast;
   boolean suggested=pair!=null&&!"manual".equals(pair.optString("mode"));
   if(suggested&&state.key.isEmpty()){
    String source="rule".equals(pair.optString("mode"))?"站内规则":"云端建议";
    question.setText(source+" · "+(pair.optBoolean("clarify")?"需要你确认一下":"两种可能")+
                    "\n"+pair.optString("uncertainty")+"\n"+pair.optString("question"));
    for(int i=0;i<2;i++){
     JSONObject c=pair.optJSONArray("candidates").optJSONObject(i);
     String key=c.optString("key");
     String why=state.unsure?example(key):"“"+c.optString("evidence")+"”";
     action(c.optString("label")+"\n"+why,()->pick(key));
    }
    action("是",()->pick("yes"));action("否",()->pick("no"));
    action("不确定，看看例子",()->pick("unsure"));
    action("都不是，我自己选",this::reset);
   }else if(state.selectedTopic.isEmpty()){
    question.setText(pair==null?"哪一项最接近你的问题？":pair.optString("question"));
    for(String topic:KEYS)action(label(topic),()->{state.choose(topic);render();});
   }else{
    String chosen=title(state.key.isEmpty()?state.selectedTopic:state.key);
    question.setText("已选「"+chosen+"」 · 尚未登记求助");
    if(suggested)action("重新核对建议",()->{state.clear();state.contrast=pair;render();});
    action("改选其他疑点",this::reset);
    if("literature".equals(state.selectedTopic)&&!suggested){
     info("想练哪一种检索？也可以跳过练习，直接求助。");
     for(String key:new String[]{"and","or"}){
      action((key.equals(state.key)?"已选 · ":"")+title(key),()->{state.choose(key);render();});
     }
    }
    if(state.key.isEmpty())return;
    if(state.exercise==null){
     action("练一题 · "+chosen,()->practice.accept(null));return;
    }
    JSONObject exercise=state.exercise;
    info(exercise.optString("prompt"));
    JSONArray options=exercise.optJSONArray("options");
    for(int i=0;i<3;i++){
     int choice=i;
     if(state.attempt==null)action(options.optString(i),()->practice.accept(choice));
     else if(state.attempt==i)info("你的选择 · "+options.optString(i));
    }
    if(state.attempt!=null){
     int answer=exercise.optInt("answer");
     info((state.attempt==answer?"答对了":"再想想")+" · "+options.optString(answer)+"\n"+exercise.optString("why"));
    }
   }
  }
  private void pick(String key){state.select(key);render();}
 }
 private void confirm(String title,String body,Runnable action){
  if(busy){host.note("正在核对进展，请稍候再试。");return;}
  if(!visible||closed||dialog!=null)return;
  long token=epoch;
  dialog=new AlertDialog.Builder(host).setTitle(title).setMessage(body).setNegativeButton("返回修改",null)
   .setPositiveButton("确认",(d,i)->{if(epoch==token)action.run();}).create();
  dialog.setOnDismissListener(d->{if(d==dialog)dialog=null;});
  dialog.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
  dialog.show();
 }
 private interface Job{JSONObject run(BooleanSupplier live)throws Exception;}
 private void run(String message,Job job,Consumer<JSONObject> done,boolean write){
  run(message,job,done,write,false);
 }
 private void run(String message,Job job,Consumer<JSONObject> done,boolean write,boolean advice){
  if(closed||!visible||busy)return;
  busy=true;long token=++epoch,version=lesson.state.revision();
  status.setText(message);
  io.execute(()->{
   try{
    JSONObject answer=job.run(()->epoch==token);
    host.runOnUiThread(()->{
     if(epoch!=token)return;
     busy=false;if(write)text.setEnabled(true);done.accept(answer);
    });
   }catch(Exception error){
    host.runOnUiThread(()->{
     if(epoch!=token)return;
     busy=false;if(write)text.setEnabled(true);
     // Only /compat/demand can report this item-specific denial. A sign-in failure still
     // invalidates the entire page, even if the student edited the draft in flight.
     boolean unavailable=error instanceof Api.RequestUnavailable;
     if(error instanceof SecurityException&&!unavailable){
      denied.run();return;
     }
     if(advice&&version!=lesson.state.revision()){
      status.setText("文字或选择已变化，请重新分析。");return;
     }
     if(unavailable){
      records.removeAllViews();host.note("求助可能已在其他设备结束，正在核对。");read();return;
     }
     if(advice&&error instanceof Api.Rejected){
      int statusCode=((Api.Rejected)error).status;
      if(lesson.state.fallback(version,statusCode)){
       lesson.render();
       status.setText(statusCode==400?"请核对输入并移除个人信息，也可以手选疑点。":"当前暂不支持分析或练习，请手选疑点。");
       return;
      }
     }
     String messageText=write?"结果待确认，请先核对最新进展。":"暂时无法读取，请重试。也可自行选择疑点。";
     if(error instanceof IllegalArgumentException)messageText="请核对输入后继续。";
     if(error instanceof Api.Rejected){
      int code=((Api.Rejected)error).status;
      if(code==400)messageText="请核对选择，并移除文字中的个人信息。";
      if(code==403||code==409)messageText="进展已变化，请核对是否已提交或已到期。";
      if(code==429)messageText="请求较多，请稍后再试。";
     }
     if(advice&&!(error instanceof Api.Rejected&&((Api.Rejected)error).status==429))
      messageText="分析或练习暂不可用。可重试，也可直接选疑点求助。";
     if(advice&&error instanceof java.io.InterruptedIOException&&!(error instanceof java.net.SocketTimeoutException))
      messageText="文字或选择已变化，请重新分析。";
     status.setText(messageText);host.note(messageText);
     if(write)records.removeAllViews();
    });
   }
  });
 }
 private void analyze(boolean once){
  if(!visible||busy||closed)return;
  String input=Api.strip(text.getText().toString());
  if(input.isEmpty()){text.setError("请先输入一句话，或直接选择下方疑点。");return;}
  final long before=lesson.state.revision();
  Runnable analyze=()->{
   if(before!=lesson.state.revision()||!input.equals(Api.strip(text.getText().toString()))){
    host.note("文字已更改，请重新确认。");return;
   }
   if(!lesson.state.begin(once))return;
   lesson.render();
   final long version=lesson.state.revision();
   run("正在梳理这句话…",live->api.contrast(()->live.getAsBoolean()&&version==lesson.state.revision(),input,once),data->{
    if(!input.equals(Api.strip(text.getText().toString()))||!lesson.state.suggest(version,data,once)){
     status.setText("文字已变化，请重新分析。");return;
    }
    status.setText("只给建议，尚未发起求助。");lesson.render();
   },false,true);
  };
  if(once)confirm("仅这一次允许云端补充？","以下文字可能发往云端。不会发送照片，请先移除个人信息。\n\n"+input,analyze);
  else analyze.run();
 }
 private void practice(Integer choice){
  final long version=lesson.state.revision();
  final String key=lesson.state.key;
  final JSONObject issued=lesson.state.exercise;
  if(key.isEmpty()||lesson.state.attempt!=null)return;
  run(choice==null?"正在准备练习…":"正在核对答案…",live->api.variant(()->live.getAsBoolean()&&version==lesson.state.revision(),key,choice,issued),reply->{
   if(!lesson.state.accept(version,choice,reply)){status.setText("选择已变化，请重新练习。");return;}
   status.setText(choice==null?"只练习，不会登记求助。":"已核对答案，未提交求助。");
   lesson.render();
  },false,true);
 }
 private void create(String channel){
  String topic=lesson.state.selectedTopic;
  if(topic.isEmpty()){host.note("请先确认疑点，或选择还没想清楚。");return;}
  long version=lesson.state.revision();
  String key=topic+"-"+channel;
  boolean peer=channel.equals("peer");
  confirm(label(topic), (peer?"登记后可在本机选择时段，暂留后再接受或拒绝预约。":"登记小班意向后，可单独选择是否参与人数统计。")+
   "\n仅提交疑点类别和求助方式。七天内可撤回，不自动报名。",()->{
    if(version!=lesson.state.revision())return;
    text.setEnabled(false);
    if(!key.equals(pendingKey)){pendingKey=key;pendingId=UUID.randomUUID().toString();}
    String id=pendingId;
    run("正在提交…",live->api.request(live,id,topic,channel),result->{
     pendingKey=pendingId="";text.setText("");lesson.reset();host.note("求助已登记，请查看进展。");read();
    },true);
   });
 }
 private void read(){
  if(busy||closed||!visible)return;
  records.removeAllViews();
  run("正在核对进展…",api::read,reply->{
   capture.verified();
   JSONArray rows=reply.optJSONArray("items");
   status.setText("已核对 · "+PeerPage.at(reply.optLong("now"))+" 北京时间");
   if(rows.length()==0)line("暂无有效求助。",false);
   for(int i=0;i<rows.length();i++){
    JSONObject row=rows.optJSONObject(i);
    String rid=row.optString("id"),name=label(row.optString("topic"));
    if(rid.equals(pendingId))pendingKey=pendingId="";
    boolean group="group".equals(row.optString("channel"));
    line(name+"  ·  "+(group?"等小班":"短讲意向"),true);
    line("有效至 "+PeerPage.at(row.optLong("expires")),false);
    if(group)button("查看相关场次与统计授权",()->demand(rid,"read"));
    else button("查看预约与学习室",peers);
    button("撤回这条求助",()->confirm("撤回「"+name+"」？","关联的未来互助预约也会取消。不会替你取消已报名活动。",
     ()->run("正在撤回…",live->api.withdraw(live,rid),ok->{pendingKey=pendingId="";read();},true)));
   }
  },false);
 }
 private void demand(String rid,String action){
  boolean write=!"read".equals(action);
  run("核对小班进展…",live->api.demand(live,action,rid),reply->{
   if(write){host.note("小班意向已更新。");read();return;}
   status.setText("只列相关公开场次。请打开详情核对可报名时间和余位。");
   records.removeAllViews();
   boolean shared=reply.optBoolean("shared");
   line(label(reply.optString("topic"))+(shared?" · 已参与统计":" · 未参与统计"),true);
   JSONArray list=reply.optJSONArray("events");
   if(list.length()==0)line("未来七天暂未找到相关公开场次。",false);
   for(int i=0;i<list.length();i++){
    JSONObject row=list.optJSONObject(i);
    button(row.optString("title")+" · "+PeerPage.at(row.optLong("starts")),()->event.accept(row.optInt("id")));
   }
   if(!"other".equals(reply.optString("topic")))button(shared?"撤回统计授权":"同意计入小班人数",()->confirm("更新统计选择？",
    shared?"停止参与统计，继续保留求助。":"只统计仍有效的同类求助，满五人后向社团和校方展示人数区间。可随时撤回。",
    ()->demand(rid,shared?"optout":"optin")));
   button("我会了",()->confirm("结束这条求助？","同时退出统计。此操作不计入测验成绩。",()->demand(rid,"solve")));
   button("查看所有进展",this::read);
  },write);
 }
 private void line(String msg,boolean title){
  TextView t=new TextView(host);t.setText(msg);t.setTextSize(title?18:15);t.setTextColor(title?INK:GRAY);
  t.setPadding(0,20,0,8);records.addView(t);
 }
 private void button(String label,Runnable action){
  Button b=new Button(host);b.setAllCaps(false);b.setText(label);b.setTextColor(BRAND);
  b.setMinHeight(host.dp(48));b.setSingleLine(false);
  b.setBackgroundTintList(ColorStateList.valueOf(0xffeeeaf9));b.setOnClickListener(v->{if(!busy&&visible&&!closed)action.run();});records.addView(b);
 }
 void pause(){visible=false;++epoch;busy=false;text.setEnabled(true);if(dialog!=null){dialog.dismiss();dialog=null;}}
 void resume(){if(closed||visible)return;visible=true;read();}
 void close(){closed=true;pause();capture.close();lesson.close();text.setText("");pendingKey=pendingId="";records.removeAllViews();}
}
