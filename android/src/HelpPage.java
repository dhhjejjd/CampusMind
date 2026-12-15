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
 private final TextView status,question;
 private final EditText text;
 private final Spinner topics;
 private final LinearLayout records;
 final HelpCapture capture;
 private AlertDialog dialog;
 private volatile long epoch;
 private int suggested=-1;
 private boolean busy,closed,visible;
 private String pendingKey="",pendingId="";

 HelpPage(Main h,Api client,String uid,Executor io,Runnable back,Runnable peers,IntConsumer event,Runnable denied){
  this.host=h;this.api=new HelpApi(client,uid);this.io=io;this.peers=peers;this.denied=denied;this.event=event;
  h.page("学习求助");
  h.text("写下卡住的一步，也可以直接选问题。离开本页会清除草稿。",15,GRAY);
  text=new EditText(h);text.setMinLines(2);text.setMaxLines(5);text.setHint("例如，两节课首尾相接，为什么不算冲突？");
  text.setFilters(new InputFilter[]{new InputFilter.LengthFilter(500)});
  text.setSaveEnabled(false);h.col.addView(text);
  status=h.text("",15,BRAND);status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  TextView feedback=h.text("可拍照提取文字，也可直接输入。先核对内容，再选择下一步。",14,GRAY);
  capture=new HelpCapture(h,h.col,text,feedback);
  PeerPage.secondary(h.button("帮我理清问题",this::diagnose));
  question=h.text("自己确认疑点后再选择求助方式。",16,INK);
  topics=new Spinner(h);
  topics.setAdapter(new ArrayAdapter<String>(h,android.R.layout.simple_spinner_dropdown_item,LABELS));
  topics.setSelection(KEYS.length-1);topics.setSaveEnabled(false);
  topics.setMinimumHeight(Math.round(48*h.getResources().getDisplayMetrics().density));h.col.addView(topics);
  text.addTextChangedListener(new android.text.TextWatcher(){
   public void beforeTextChanged(CharSequence s,int i,int n,int a){}
   public void onTextChanged(CharSequence s,int i,int b,int n){}
   public void afterTextChanged(android.text.Editable s){
    if(closed)return;
    if(suggested!=-1&&suggested==topics.getSelectedItemPosition())topics.setSelection(KEYS.length-1);
    suggested=-1;question.setText("请核对当前疑点，或重新分析修改后的文字。");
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
 private static String label(String key){
  for(int i=0;i<KEYS.length;i++)if(KEYS[i].equals(key))return LABELS[i];
  return LABELS[4];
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
  if(closed||!visible||busy)return;
  busy=true;long token=++epoch;
  status.setText(message);
  io.execute(()->{
   try{
    JSONObject answer=job.run(()->epoch==token);
    host.runOnUiThread(()->{
     if(epoch!=token)return;
     busy=false;topics.setEnabled(true);done.accept(answer);
    });
   }catch(Exception error){
    host.runOnUiThread(()->{
     if(epoch!=token)return;
     busy=false;topics.setEnabled(true);
     if(error instanceof Api.RequestUnavailable){
      records.removeAllViews();host.note("求助可能已在其他设备结束，正在核对。");read();return;
     }
     if(error instanceof SecurityException||error instanceof Api.Rejected&&((Api.Rejected)error).status==401){
      denied.run();return;
     }
     String messageText=write?"结果待确认，请先核对最新进展。":"暂时无法读取，请重试。也可自行选择疑点。";
     if(error instanceof IllegalArgumentException)messageText="请核对输入后继续。";
     if(error instanceof Api.Rejected){
      int code=((Api.Rejected)error).status;
      if(code==400)messageText="请核对选择，并移除文字中的个人信息。";
      if(code==403||code==409)messageText="进展已变化，请核对是否已提交或已到期。";
      if(code==429)messageText="请求较多，请稍后再试。";
     }
     status.setText(messageText);host.note(messageText);
     if(write)records.removeAllViews();
    });
   }
  });
 }
 private void diagnose(){
  String input=text.getText().toString().trim();
  if(input.isEmpty()){text.setError("请先输入一句话，或直接选择下方疑点。");return;}
  confirm("仅分析这段文字？","本次会将下面的文字交给云端分析，不发送照片。请先移除个人信息。\n\n"+input,
   ()->{
    if(!input.equals(text.getText().toString().trim())){host.note("文字已更改，请重新确认。");return;}
    topics.setEnabled(false);
    run("正在梳理这句话…",live->api.diagnose(live,input),data->{
    status.setText("未发起求助。");
    if(!input.equals(text.getText().toString().trim())){question.setText("文字已变化，请重新分析。");return;}
    String key=data.optString("topic"),quote=data.optString("evidence");
    question.setText((quote.isEmpty()?"请手动选择问题。\n":"你提到「"+quote+"」\n")+data.optString("question")+"\n请确认或修改下方选项。");
    suggested=Arrays.asList(KEYS).indexOf(key);topics.setSelection(suggested);
   },false);});
 }
 private void create(String channel){
  String topic=KEYS[topics.getSelectedItemPosition()];
  if("other".equals(topic)){question.setText("请先选一个具体问题，也可以补充描述后请小知分析。");return;}
  String key=topic+"-"+channel;
  boolean peer=channel.equals("peer");
  confirm(label(topic), (peer?"登记后可在本机选择时段，暂留后再接受或拒绝预约。":"登记小班意向后，可单独选择是否参与人数统计。")+
   "\n仅提交疑点类别和求助方式。七天内可撤回，不自动报名。",()->{
    if(!key.equals(pendingKey)){pendingKey=key;pendingId=UUID.randomUUID().toString();}
    String id=pendingId;
    run("正在提交…",live->api.request(live,id,topic,channel),result->{
     pendingKey=pendingId="";host.note("求助已登记，请查看进展。");read();
    },true);
   });
 }
 private void read(){
  if(busy||closed||!visible)return;
  records.removeAllViews();
  run("正在核对进展…",api::read,reply->{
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
  b.setBackgroundTintList(ColorStateList.valueOf(0xffeeeaf9));b.setOnClickListener(v->{if(!busy&&visible&&!closed)action.run();});records.addView(b);
 }
 void pause(){topics.setEnabled(true);visible=false;++epoch;busy=false;if(dialog!=null){dialog.dismiss();dialog=null;}}
 void resume(){if(closed||visible)return;visible=true;read();}
 void close(){closed=true;pause();capture.close();text.setText("");records.removeAllViews();}
}
