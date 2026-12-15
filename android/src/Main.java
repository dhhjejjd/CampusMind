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
 private LinearLayout root,col;
 private Api api;
 private JSONObject state,me;
 private int tab;
 private boolean working,detail;
 private String query="",thread=UUID.randomUUID().toString(),revision="0";
 private final List<String> conversation=new ArrayList<>();
 private static final int INK=0xff232136,BRAND=0xff513ca1,GRAY=0xff575567;
 private int dp(int x){return Math.round(x*getResources().getDisplayMetrics().density);}
 public void onCreate(Bundle b){
  super.onCreate(b);
  getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  getWindow().setStatusBarColor(INK);
  login(false);
 }
 public void onDestroy(){io.shutdownNow();super.onDestroy();}
 private void page(String title){
  root=new LinearLayout(this);root.setOrientation(1);root.setBackgroundColor(0xfffaf8f3);
  ScrollView scroll=new ScrollView(this);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
  col=new LinearLayout(this);col.setOrientation(1);col.setPadding(dp(20),dp(24),dp(20),dp(20));scroll.addView(col);
  setContentView(root);
  text("C A M P U S   /   M I N D",13,BRAND);
  text(title,28,INK);
 }
 private TextView text(String msg,int size,int color){
  TextView t=new TextView(this);t.setText(msg);t.setTextSize(size);t.setTextColor(color);
  t.setPadding(0,dp(8),0,dp(8));t.setLineSpacing(dp(3),1);
  if(size>=20)t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
  col.addView(t);return t;
 }
 private Button button(String msg,Runnable f){
  Button b=new Button(this);b.setAllCaps(false);b.setText(msg);b.setTextColor(Color.WHITE);b.setTextSize(16);
  b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(BRAND));b.setMinHeight(dp(56));
  b.setOnClickListener(v->{if(!working)f.run();});col.addView(b);return b;
 }
 private EditText field(String label,boolean secret){
  EditText e=new EditText(this);e.setHint(label);e.setTextColor(INK);e.setHintTextColor(GRAY);e.setSingleLine();e.setMinHeight(dp(54));
  if(secret)e.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
  e.setSaveEnabled(false);col.addView(e);return e;
 }
 private void note(String msg){Toast.makeText(this,msg,Toast.LENGTH_LONG).show();}
 interface Job{Runnable run()throws Exception;}
 private void job(Job j){
  if(working)return;working=true;
  ProgressBar bar=new ProgressBar(this);root.addView(bar,0,new LinearLayout.LayoutParams(-1,dp(32)));
  io.execute(()->{
   Runnable next;
   try{next=j.run();}
   catch(SecurityException ex){next=()->note("请核对登录身份和操作权限，登录过期请重新登录。");}
   catch(Exception ex){next=()->note("请求未确认，请检查服务地址和网络。涉及报名请先刷新日程核对。");}
   Runnable done=next;
   runOnUiThread(()->{if(!isDestroyed()&&!isFinishing()){working=false;root.removeView(bar);done.run();}});
  });
 }
 private void login(boolean registration){
  state=me=null;api=null;conversation.clear();thread=UUID.randomUUID().toString();revision="0";detail=false;tab=0;
  page(registration?"创建校园账号":"你好，欢迎回来");
  text("连接你信任的校园服务。仅在本次使用中保留登录状态。",15,GRAY);
  EditText server=field("HTTPS 服务地址",false);
  server.setText(getPreferences(0).getString("base","http://127.0.0.1:18088"));
  EditText user=field("账号",false),pass=field(registration?"密码 · 至少 12 位":"密码",true);
  EditText invite=registration?field("邀请码（可选）",true):null;
  button(registration?"创建账号":"登录",()->{
   String u=user.getText().toString().trim(),p=pass.getText().toString(),i=invite==null?"":invite.getText().toString().trim();
   if(u.isEmpty()||p.length()<(registration?12:1)){note("请填写账号并检查密码长度");return;}
   Api a;try{a=new Api(server.getText().toString());}catch(Exception ex){note("请使用 HTTPS 或本机调试地址");return;}
   getPreferences(0).edit().putString("base",a.base).apply();
   job(()->{
    if(registration){
     String code=(i.isEmpty()?a.post("/api/auth/register","user",u,"password",p):a.post("/api/auth/register","user",u,"password",p,"invite",i)).getString("recovery");
     return ()->{login(false);new AlertDialog.Builder(this).setTitle("注册完成，请安全保存恢复凭证").setMessage(code).setCancelable(false).setPositiveButton("已保存",null).show();};
    }
    a.login(u,p);
    JSONObject who=a.get("/api/auth/me"),data=a.get("/api/state");
    return ()->{api=a;me=who;state=data;home();};
   });
  });
  button(registration?"返回登录":"注册新账号",()->login(!registration));
  text("调试连接可使用 USB 端口转发。请勿输入第三方服务密钥。",13,GRAY);
 }
 private String stamp(long seconds){
  SimpleDateFormat f=new SimpleDateFormat("M月d日 HH:mm",Locale.CHINA);f.setTimeZone(TimeZone.getTimeZone("Asia/Shanghai"));return f.format(new Date(seconds*1000));
 }
 private String ticket(JSONObject e){
  JSONArray mine=state.optJSONArray("mine");
  if(mine!=null)for(int i=0;i<mine.length();i++){
   JSONObject t=mine.optJSONObject(i);
   if(t.optInt("event_id")==e.optInt("id"))switch(t.optString("state")){
    case "booked":return "已报名";case "offered":return "候补待确认";case "waiting":return "候补中";case "in":return "已签到";
   }
  }
  return "";
 }
 private void refresh(){job(()->{JSONObject data=api.get("/api/state");return ()->{state=data;home();};});}
 private void home(){
  detail=false;
  String[] labels={"首页","发现","小知","日程","我的"};
  page(new String[]{"校园今天","发现活动","问问小知","我的日程","个人中心"}[tab]);
  LinearLayout nav=new LinearLayout(this);
  for(int n=0;n<5;n++){
   int index=n;Button b=new Button(this);b.setText(labels[n]);b.setTextSize(14);b.setTextColor(n==tab?Color.WHITE:INK);
   b.setPadding(0,0,0,0);b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(n==tab?BRAND:Color.WHITE));
   b.setOnClickListener(v->{if(!working){tab=index;home();}});
   nav.addView(b,new LinearLayout.LayoutParams(0,dp(60),1));
  }
  root.addView(nav);
  if(tab==4){
   text(me.optJSONObject("profile").optString("display_name"),21,INK);
   text("账号信息与日程仅在内存中使用。退出将清除本机登录信息。",15,GRAY);
   button("退出登录",()->job(()->{try{api.post("/api/auth/logout");}catch(Exception ex){return ()->{login(false);note("已退出本机，服务端未确认注销");};}return ()->login(false);}));
   return;
  }
  if(tab==2){chat();return;}
  text("北京时间 · "+stamp(state.optLong("updated")/1000)+" 同步",14,GRAY);
  button("刷新",this::refresh);if(tab==3)button("查看个人提醒",this::reminders);
  List<JSONObject> events=new ArrayList<>();JSONArray all=state.optJSONArray("events");
  if(all!=null)for(int i=0;i<all.length();i++){
   JSONObject e=all.optJSONObject(i);
   if(e.optInt("public_catalog",1)==0||!"live".equals(e.optString("phase"))||e.optLong("ends")<=state.optLong("updated")/1000)continue;
   if(tab==3&&ticket(e).isEmpty())continue;
   events.add(e);
  }
  events.sort(Comparator.comparingLong(e->e.optLong("starts")));
  if(events.isEmpty())text(tab==3?"暂无即将参加的活动":"暂无开放活动",17,GRAY);
  for(JSONObject e:events){
   text(stamp(e.optLong("starts"))+"   /   "+e.optString("place")+"  "+ticket(e),14,GRAY);
   TextView card=text(e.optString("title")+"   ›",18,INK);card.setMinHeight(dp(54));card.setOnClickListener(v->{if(!working)show(e);});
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
     .setMessage(e.optString("title")+" · "+e.optString("place")+"\n"+stamp(e.optLong("starts"))+"\n仅传递标题、地点和起止时间。请在日历内核对并保存。改址后需自行更新。")
     .setNegativeButton("取消",null).setPositiveButton("打开日历",(d,w)->{
      Intent intent=new Intent(Intent.ACTION_INSERT,CalendarContract.Events.CONTENT_URI)
       .putExtra(CalendarContract.Events.TITLE,e.optString("title"))
       .putExtra(CalendarContract.Events.EVENT_LOCATION,e.optString("place"))
       .putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME,e.optLong("starts")*1000L)
       .putExtra(CalendarContract.EXTRA_EVENT_END_TIME,e.optLong("ends")*1000L);
      try{startActivity(intent);}catch(android.content.ActivityNotFoundException|SecurityException ex){note("没有可用的日历应用，请手动记录时间");}
     }).show();
   };
  });
 }
 private void reminders(){
  job(()->{
   JSONObject data=api.get("/todo.jsp");
   JSONArray tasks=data.getJSONArray("tasks");long now=data.getLong("now");
   return ()->{
    detail=true;page("我的提醒");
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
 private void show(JSONObject e){
  detail=true;page(e.optString("title"));
  text(e.optString("place"),21,BRAND);text(stamp(e.optLong("starts"))+" — "+stamp(e.optLong("ends")),16,INK);
  text("名额 "+e.optInt("capacity")+" 人 · 已确认 "+e.optInt("booked")+" 人",16,GRAY);
  text("报名截止 "+stamp(e.optLong("deadline"))+"  "+ticket(e),16,GRAY);
  if("student".equals(me.optString("role"))&&ticket(e).isEmpty()&&e.optLong("register_at")<=state.optLong("updated")/1000&&e.optLong("deadline")>state.optLong("updated")/1000)
   button("报名或加入候补",()->new AlertDialog.Builder(this).setTitle("确认参加？").setMessage(e.optString("title")+"\n名额已满时将加入候补，以服务端状态为准。").setNegativeButton("取消",null).setPositiveButton("确认", (d,w)->job(()->{
    api.post("/api/join","id",e.optString("id"));
    JSONObject updated=api.get("/api/state");return ()->{state=updated;tab=3;home();};
   })).show());
  button("添加到系统日历",()->calendar(e));
  button("返回",this::home);
 }
 private void chat(){
  if(!"student".equals(me.optString("role"))){text("移动版对话暂限学生账号。",16,GRAY);return;}
  text("校园咨询 · 涉及报名请在活动详情中确认。",15,GRAY);
  for(String line:conversation)text(line,16,INK);
  EditText input=field("问活动、地点或个人日程",false);
  button("发送",()->{
   String q=input.getText().toString().trim();if(q.isEmpty()||q.length()>600){note("问题限 1 至 600 字");return;}
   job(()->{
    JSONObject cfg=api.get("/student-chat.jsp?cloud=status");
    String model=cfg.optString("provider")+"/"+cfg.optString("model");
    if(!cfg.optBoolean("configured"))return ()->note("云端助手尚未配置");
    return ()->new AlertDialog.Builder(this).setTitle("授权本次云端问答").setMessage("问题、最近五轮对话与相关校园查询结果将发送至 "+model+"，请勿提供敏感信息。").setNegativeButton("取消",null).setPositiveButton("同意发送",(d,w)->job(()->{
     JSONObject result=api.post("/student-chat.jsp","cloudConsent",model,"q",q,"thread",thread,"revision",revision,"requestId",UUID.randomUUID().toString());
     return ()->{revision=result.optString("seq");conversation.add("我 · "+q);conversation.add("小知 · "+result.optString("reply"));home();};
    })).show();
   });
  });
 }
 @Override public void onBackPressed(){if(working)return;if(api!=null&&(detail||tab!=0)){if(!detail)tab=0;home();}else super.onBackPressed();}
}
