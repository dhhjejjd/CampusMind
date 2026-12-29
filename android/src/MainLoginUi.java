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


final class MainLoginUi {
 final Main m;
 MainLoginUi(Main owner){this.m=owner;}
 void stopPair(){
  if(m.pairCamera!=null)m.pairCamera.close();
  m.pairCamera=null;
 }

 void chooseSite(boolean registration){
  m.pairing=true;m.pairRegistration=registration;
  m.page("连接校园");
  m.text("扫描学校提供的连接码，或输入学校公布的地址。请从另一个可信渠道取得地址核对码。",15,m.GRAY);
  EditText address=m.field("学校服务地址",false),code=m.field("12 位地址核对码",false);
  code.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS|InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS);
  Runnable scan=()->{
   if(!m.pairing||!address.isAttachedToWindow())return;
   stopPair();
   m.pairCamera=CameraScan.open(m,raw->{
    m.pairCamera=null;
    if(!m.pairing||!address.isAttachedToWindow())return;
    address.setText("");code.setText("");
    try{address.setText(SitePair.scan(raw));}catch(Exception e){m.note("这不是校园连接码。请核对来源或手动输入。");}
   },()->m.pairCamera=null);
  };
  m.button("扫描校园连接码",()->{
   if(m.checkSelfPermission(android.Manifest.permission.CAMERA)==android.content.pm.PackageManager.PERMISSION_GRANTED)scan.run();
   else{m.pairPermission=scan;m.requestPermissions(new String[]{android.Manifest.permission.CAMERA},m.PAIR_CAMERA);}
  });
  TextView result=siteMessage();
  m.button("核对并连接",()->{
   try{checkSite(SitePair.verify(address.getText().toString().trim(),code.getText().toString()),registration,result,address,code);}
   catch(SecurityException wrong){siteFeedback(result,"核对码与地址不符，请从学校公布的独立渠道重新核对。");}
   catch(Exception bad){siteFeedback(result,"请输入学校公布的 HTTPS 根地址，不含页面路径。");}
  });
  Button debug=m.button("本机调试连接",()->{});
  int first=m.col.getChildCount();
  m.text("仅限开发调试。选择连接方式后可修改端口。跨设备请使用学校的 HTTPS 地址。",15,m.GRAY);
  EditText custom=m.field("调试地址和端口",false);
  custom.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_URI);
  String saved=m.getPreferences(0).getString("pairedSite","");
  custom.setText(SitePair.debug(saved)?saved:SitePair.USB);
  TextView feedback=siteMessage();
  m.button("数据线 · 127.0.0.1",()->preset(custom,feedback,SitePair.USB));
  m.button("模拟器 · 10.0.2.2",()->preset(custom,feedback,SitePair.EMULATOR));
  m.button("连接调试服务",()->{
   try{checkSite(SitePair.debugOrigin(custom.getText().toString()),registration,feedback,custom);}
   catch(Exception invalid){
    siteFeedback(feedback,"请使用数据线或模拟器地址，端口范围为 1–65535，不含路径。");
    custom.requestFocus();
   }
  });
  int last=m.col.getChildCount();
  LinearLayout panel=m.col;
  for(int i=first;i<last;i++)panel.getChildAt(i).setVisibility(View.GONE);
  debug.setOnClickListener(v->{
   if(m.working)return;
   boolean open=custom.getVisibility()!=View.VISIBLE;
   for(int i=first;i<last;i++)panel.getChildAt(i).setVisibility(open?View.VISIBLE:View.GONE);
   if(open&&feedback.length()==0)feedback.setVisibility(View.GONE);
   debug.setText(open?"收起本机调试":"本机调试连接");
   if(open)custom.requestFocus();
  });
  m.button("返回",()->login(registration));
 }

 TextView siteMessage(){
  TextView label=m.text("",15,m.INK);
  label.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  label.setVisibility(View.GONE);
  return label;
 }

 void siteFeedback(TextView label,String message){
  label.setText(message);label.setVisibility(View.VISIBLE);
  label.post(()->label.requestRectangleOnScreen(new Rect(0,0,label.getWidth(),label.getHeight())));
 }

 void preset(EditText input,TextView feedback,String value){
  input.setText(value);
  input.requestFocus();
  input.setSelection(value.lastIndexOf(':')+1,value.length());
  feedback.setText("");feedback.setVisibility(View.GONE);
 }

 void checkSite(String base,boolean registration,TextView label,EditText... inputs){
  LinearLayout owner=m.col;
  int generation=m.readSerial;
  for(EditText input:inputs)input.setEnabled(false);
  siteFeedback(label,"正在检查校园服务…");
  m.job(()->{
   String problem;
   try{SitePair.probe(base);problem=null;}
   catch(Exception error){problem=SitePair.guidance(error);}
   final String failure=problem;
   return ()->{
    if(owner!=m.col)return;
    for(EditText input:inputs)input.setEnabled(true);
    if(!m.foreground||generation!=m.readSerial){siteFeedback(label,"检查已中断，请重新连接。");return;}
    if(failure!=null){siteFeedback(label,failure+" 连接设置未更改。");return;}
    m.getPreferences(0).edit().putString("pairedSite",base).remove("base").apply();
    login(registration);m.note("已连接，请核对学校后再登录。");
   };
  });
 }

 void login(boolean registration){
  m.pairing=false;m.pairPermission=null;stopPair();
  m.awaitingPeer=0;m.lastPeerTime=0;m.today=null;m.syncError="";
  m.leavePass();if(m.plan!=null)m.plan.close();m.plan=null;m.notice.reset();m.chatDraft="";m.inLibrary=false;m.state=m.me=null;m.api=null;m.conversation.clear();m.thread=UUID.randomUUID().toString();m.revision="0";m.detail=false;m.tab=0;
  m.chatScroll=null;m.chatOffset=0;m.draftVersion=0;m.unreadReply=false;
  if (ReviewLogin.PACKAGE.equals(m.getPackageName())) {
   reviewLogin();
   return;
  }
  m.page(registration?"创建校园账号":"你好，欢迎回来");
  m.text("连接你信任的校园服务。仅在本次使用中保留登录状态。",15,m.GRAY);
  String site=m.getPreferences(0).getString("pairedSite","");
  if(!site.isEmpty())m.text((SitePair.debug(site)?"调试连接 · ":"当前学校 · ")+site,14,m.GRAY);
  m.button(site.isEmpty()?"连接校园":"更换校园",()->chooseSite(registration));
  if(!site.isEmpty())m.button("检查连接",()->m.job(()->{
   try{SitePair.probe(site);return ()->m.note("校园服务可用。");}
   catch(Exception e){return ()->m.note(SitePair.guidance(e));}
  }));
  EditText user=m.field("账号",false),pass=m.field(registration?"密码 · 至少 12 位":"密码",true);
  EditText invite=registration?m.field("邀请码（可选）",true):null;
  m.button(registration?"创建账号":"登录",()->{
   String u=user.getText().toString().trim(),p=pass.getText().toString(),i=invite==null?"":invite.getText().toString().trim();
   if(u.isEmpty()||p.length()<(registration?12:1)){m.note("请填写账号并检查密码长度");return;}
   if(site.isEmpty()){m.note("请先连接校园，再输入账号和密码。");return;}
   Api a;try{a=new Api(SitePair.debug(site)?site:SitePair.origin(site));}catch(Exception ex){m.note("请重新选择学校。");return;}
   m.job(()->{
    if(registration){
     String code=(i.isEmpty()?a.post("/api/auth/register","user",u,"password",p):a.post("/api/auth/register","user",u,"password",p,"invite",i)).getString("recovery");
     return ()->{login(false);AlertDialog safe=new AlertDialog.Builder(m).setTitle("注册完成，请安全保存恢复凭证").setMessage(code).setCancelable(false).setPositiveButton("已保存",null).create();safe.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);safe.show();};
    }
    a.login(u,p);
    JSONObject who=a.get("/api/auth/me"),data=a.get("/api/state");
    return ()->{m.api=a;m.me=who;m.state=data;m.notice.bind(m.api);m.home();};
   });
  });
  m.button(registration?"返回登录":"注册新账号",()->login(!registration));
  if(site.isEmpty()){
   // Keep fields focusable so the form never feels frozen. The submit action
   // still explains that a campus connection must be selected first.
   user.setHint("连接校园后输入账号");
   pass.setHint(registration?"连接校园后输入密码 · 至少 12 位":"连接校园后输入密码");
   if(invite!=null)invite.setHint("连接校园后填写邀请码（可选）");
  }
 }

 void reviewLogin() {
  m.page("知行校园 · 线上评审");
  final String origin;
  try (java.io.InputStream input = m.getAssets().open("review-origin.txt")) {
   origin = ReviewLogin.origin(input);
  } catch (Exception invalid) {
   m.text("评审配置有误，请联系项目团队。", 16, m.GRAY);
   return;
  }
  m.text("请使用评审说明中的体验账号登录。", 15, m.GRAY);
  EditText user = m.field("账号", false), pass = m.field("密码", true);
  TextView result = siteMessage();
  final LinearLayout source = m.col;
  final ReviewLogin[] retry = new ReviewLogin[1];
  Button submit = m.button("登录", null);
  submit.setOnClickListener(v -> {
   if (m.working || m.col != source) return;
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
   m.job(() -> {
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
     if (m.col != source) return;
     if (feedback.isEmpty()) {
      pass.setText("");
      m.api = attempt.api;
      m.me = attempt.identity;
      m.state = attempt.state;
      m.notice.bind(m.api);
      m.home();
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

}
