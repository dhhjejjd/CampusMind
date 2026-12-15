package app.campusmind.mobile;

import android.os.*;
import android.graphics.Bitmap;
import android.view.View;
import android.widget.*;
import android.content.pm.PackageManager;
import android.Manifest;
import org.json.*;
import java.util.concurrent.Executor;
import java.util.concurrent.FutureTask;

/** One visible ticket page. Only a freshly fetched rule can start a new display or scan. */
final class EntryPass {
 static final int CAMERA=17401;
 private final Main a;
 private final GateProtocol gate;
 private final Executor executor;
 private final Handler ui=new Handler(Looper.getMainLooper());
 private final TextView result,place,line;
 private final Button action;
 private final ImageView image;
 private CameraScan camera;
 private FutureTask<Void> request;
 private JSONObject rule;
 private long epoch,expires,nextCheck;
 private boolean visible,stopped,posting,requestingCamera,afterGrant;
 private String pending;
 private Runnable submit;
 private final Runnable alarm=this::tick;
 private static final int INK=0xff232136,GRAY=0xff575567,PURPLE=0xff513ca1;
 EntryPass(Main a,Api api,Executor executor,JSONObject e,boolean worker,Runnable back){
  this.a=a;this.executor=executor;gate=new GateProtocol(api,e.optInt("id"),worker);
  a.page(worker?"现场核验":"我的电子票");
  a.text(e.optString("title"),21,INK);
  a.text(e.optString("place")+"   ·   "+a.stamp(e.optLong("starts")),15,GRAY);
  place=a.text("正在核对授权和入口…",16,PURPLE);
  image=new ImageView(a);
  image.setScaleType(ImageView.ScaleType.FIT_CENTER);
  image.setAdjustViewBounds(true);
  image.setMaxHeight((int)(280*a.getResources().getDisplayMetrics().density));
  image.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
  a.col.addView(image,new LinearLayout.LayoutParams(-1,-2));
  result=a.text("正在查询…",22,INK);result.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
  line=a.text("",15,GRAY);
  action=a.button("刷新",()->{if(submit!=null)submit.run();});hide();
  a.button("重新核对状态",()->{if(!posting)reload();});
  a.button("返回活动",()->{if(!posting)back.run();});
  a.text("凭证仅在本页临时有效。遇到网络中断先查回执，不重复提交。",14,GRAY);
  resume();
 }
 private void hide(){
  image.setImageDrawable(null);image.setVisibility(View.GONE);expires=0;
  pending=null;submit=null;action.setVisibility(View.GONE);
 }
 private void offer(String label,Runnable task){
  action.setText(label);submit=task;action.setVisibility(View.VISIBLE);
 }
 private void clear(){
  epoch++;ui.removeCallbacks(alarm);hide();nextCheck=0;
  if(camera!=null){camera.close();camera=null;}
  if(request!=null){request.cancel(false);request=null;}
 }
 void close(){stopped=true;pause();}
 void pause(){
  visible=false;projecting=false;clear();rule=null;result.setText("已暂停");line.setText("回到前台后重新核对");
 }
 void resume(){
  if(stopped||visible)return;
  visible=true;posting=false;reload();
 }
 void permission(boolean granted){
  if(!requestingCamera)return;
  requestingCamera=false;afterGrant=granted;
  if(visible)reload();
  if(!granted)a.note("未获得相机权限，仍可查看签到状态。");
 }
 private interface Read {Runnable get()throws Exception;}
 private void start(Read read){
  final long serial=epoch;
  request=new FutureTask<>(()->{
   Runnable callback;
   try{callback=read.get();}
   catch(Exception ex){callback=()->failure(ex);}
   final Runnable done=callback;
   ui.post(()->{if(visible&&!stopped&&serial==epoch){request=null;done.run();}});
   return null;
  });
  executor.execute(request);
 }
 private void failure(Exception ex){
  boolean write=posting;posting=false;boolean expired=lost||expires>0&&SystemClock.elapsedRealtime()>=expires;
  clear();afterGrant=false;projecting=false;
  result.setText(expired&&!(ex instanceof SecurityException)&&!(ex instanceof Api.Rejected)?"连接中断，签到码已过期":GateProtocol.message(ex));
  line.setText(write?"请先重新核对状态。若未收到回执，请联系现场人员核实。":"核对网络与入口后重试。");
  offer("重试查询",this::reload);
 }
 private void reload(){
  if(stopped||!visible||posting)return;
  clear();rule=null;
  result.setText(lost?"本轮已过期，正在换码…":"正在同步…");line.setText("");
  start(()->{JSONObject r=gate.status();return ()->render(r);});
 }
 private void tick(){
  if(!visible||stopped||posting)return;
  long now=SystemClock.elapsedRealtime();
  if(expires>0){
   if(now>=expires){lost=true;hide();reload();return;}
   line.setText("本轮剩余 "+((expires-now+999)/1000)+" 秒 · 到期自动换码");
  }
  if(nextCheck>0&&nextCheck<=now&&request==null){
   if(expires==0){reload();return;}
   nextCheck=now+6000;
   start(()->{JSONObject fresh=gate.status();return ()->{
    if(!GateProtocol.open(fresh)||fresh.optLong("revision")!=rule.optLong("revision")||
       fresh.optJSONArray("receipt")!=null&&fresh.optJSONArray("receipt").length()>0){
     clear();render(fresh);
    }else updatePlace(fresh);
   };});
  }
  ui.removeCallbacks(alarm);ui.postDelayed(alarm,250);
 }
 private void later(long seconds){
  nextCheck=SystemClock.elapsedRealtime()+Math.max(350L,Math.min(30000L,seconds*1000));
  ui.removeCallbacks(alarm);ui.postDelayed(alarm,250);
 }
 private void updatePlace(JSONObject r){
  StringBuilder b=new StringBuilder(r.optString("entrance")+" · "+a.stamp(r.optLong("startAt"))+" 至 "+a.stamp(r.optLong("stopAt")));
  JSONArray entries=r.optJSONArray("entries");
  if(entries!=null){int n=0;for(int i=0;i<entries.length();i++)n+=entries.optJSONObject(i).optInt("total");b.append("\n累计签到人数 ").append(n);}
  place.setText(b.toString());
 }
 private void render(JSONObject r){
  rule=r;updatePlace(r);hide();
  JSONArray receipts=r.optJSONArray("receipt");
  if(receipts!=null&&receipts.length()>0){
   JSONObject rec=receipts.optJSONObject(0);
   result.setText("✓ 已签到");line.setText(a.stamp(rec.optLong("checked_at"))+" · 回执 #"+rec.optLong("id"));return;
  }
  if(!GateProtocol.open(r)){projecting=false;result.setText("签到已关闭");line.setText("请留意主办方通知。");return;}
  long now=r.optLong("serverTime");
  if(gate.displays(r)){
   afterGrant=false;
   if(now<r.optLong("showAt")){
    result.setText("尚未到亮码时间");line.setText(a.stamp(r.optLong("showAt"))+" 开放 · 保持本页将自动同步");
    later(r.optLong("showAt")-now);return;
   }
   if(gate.worker&&!projecting){
    result.setText("现场公共码");line.setText("由多名学生分别扫码。需要确认本人到场时请使用个人票核验。");
    offer("开启现场展示",()->issue(r));
   }else issue(r);
  }else if(now<r.optLong("startAt")){
   result.setText("签到尚未开始");line.setText("开始后可扫码");later(r.optLong("startAt")-now);
  }else{
   result.setText(gate.worker?"核验学生个人票":"扫描入口公共码");
   line.setText(gate.worker?"请现场核对持票人，识别成功后再确认。":"扫码后由你确认，使用当前账号签到。");
   offer("打开相机",this::scan);
   if(afterGrant){afterGrant=false;scan();}
  }
 }
 private boolean projecting,lost;
 private void issue(JSONObject r){
  hide();projecting=gate.worker;result.setText("正在获取本轮签到码…");
  start(()->{
   long t=SystemClock.elapsedRealtime();JSONObject x=gate.issue(r);
   if("waiting".equals(x.optString("status")))return ()->{result.setText("尚未开放");later(x.optLong("showAt")-x.optLong("serverTime"));};
   Bitmap bitmap=CameraScan.bitmap(x.getString("code"));
   x.remove("code");
   return ()->{
    long now=SystemClock.elapsedRealtime(),left=GateProtocol.remainingMs(x,t,now);
    if(left<=0){result.setText("正在等待下一轮");later(1);return;}
    lost=false;expires=now+left;nextCheck=now+6000;
    image.setImageBitmap(bitmap);image.setVisibility(View.VISIBLE);
    result.setText(gate.worker?"现场公共码 · 学生扫码":"请出示给签到员");
    if(gate.worker)offer("停止展示",()->{projecting=false;reload();});
    tick();
   };
  });
 }
 private void scan(){
  if(!visible||stopped||camera!=null||posting||requestingCamera)return;
  if(a.checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){
   requestingCamera=true;a.requestPermissions(new String[]{Manifest.permission.CAMERA},CAMERA);return;
  }
  final long session=epoch;
  camera=CameraScan.open(a,code->{
   camera=null;if(!visible||session!=epoch)return;
   if(!GateProtocol.validCode(code)){result.setText("无法识别此签到码");line.setText("请对准本场次的动态二维码后再试。");return;}
   pending=code;result.setText("已识别，尚未提交");
   line.setText(rule.optString("entrance")+" · 请核对上方活动和入口，确认后登记");
   offer(gate.worker?"确认核验":"确认本人签到",this::send);
   nextCheck=SystemClock.elapsedRealtime()+30000;tick();
  },()->{camera=null;if(session==epoch&&visible)reload();});
 }
 private void send(){
  if(posting||!GateProtocol.validCode(pending))return;
  final String code=pending;final JSONObject active=rule;
  clear();posting=true;result.setText("正在核对签到结果…");line.setText("请勿重复提交。");
  start(()->{JSONObject reply=gate.verify(active,code);return ()->{
   posting=false;
   result.setText("already".equals(reply.optString("status"))?"✓ 此前已签到":"✓ 本次签到成功");
   line.setText(a.stamp(reply.optLong("processed"))+" · 回执 #"+reply.optLong("receiptId"));
   if(gate.worker)offer("核验下一位",this::reload);
   else offer("查看签到记录",this::reload);
  };});
 }
}
