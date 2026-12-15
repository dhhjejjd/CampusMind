package app.campusmind.mobile;

import android.app.AlertDialog;
import android.view.WindowManager;
import android.widget.LinearLayout;
import java.util.function.Consumer;
import org.json.JSONObject;

/** No ticket actions on this screen. The confirmation is invalidated when leaving the page. */
final class PlanPage {
 private static final int INK=0xff232136,BRAND=0xff513ca1,GRAY=0xff575567,WARN=0xff924012;
 private final Main a;
 private final PlanApi service;
 private final Runnable back;
 private final Consumer<JSONObject> publish;
 private LinearLayout owner;
 private AlertDialog dialog;
 PlanPage(Main a,Api api,String uid,Runnable back,Consumer<JSONObject> publish){
  this.a=a;service=new PlanApi(api,uid);this.back=back;this.publish=publish;
 }
 void close(){if(dialog!=null){dialog.dismiss();dialog=null;}}
 private boolean active(){return owner==a.col&&!a.isFinishing()&&!a.isDestroyed();}
 private void page(String name){close();a.page(name);owner=a.col;}
 void open(){
  page("我的计划");
  a.text("正在核对网页计划、报名状态和电子票…",16,GRAY);
  a.job(()->reload(""));
 }
 private Runnable reload(String feedback){
  try{
   PlanApi.Snapshot plan=service.read();
   return ()->{if(active())list(plan,feedback);};
  }catch(SecurityException e){return fail("当前身份无法读取这份计划，请重新登录学生账号。");}
  catch(Exception e){return fail(feedback.isEmpty()?"同步未完成，请检查网络后刷新。":"未能核实计划变更，请先刷新核对，不要重复提交。");}
 }
 private Runnable fail(String reason){
  return ()->{if(active()){
   page("我的计划");a.text(reason,17,WARN);
   a.button("重新读取",this::open);a.button("返回",back);
  }};
 }
 private String when(JSONObject e){
  return a.stamp(e.optLong("starts"))+" – "+a.stamp(e.optLong("ends"))+"\n"+e.optString("place");
 }
 private void list(PlanApi.Snapshot s,String feedback){
  publish.accept(s.state);page("我的计划");
  if(!feedback.isEmpty())a.text(feedback,17,INK);
  a.text("北京时间 · "+a.stamp(s.now)+" 核对  /  第 "+s.revision+" 版",14,GRAY);
  a.text("计划仅用于安排时间，报名和电子票请到「日程」核对。",15,GRAY);
  a.button("刷新计划",this::open);a.button("返回",back);
  if(s.items.isEmpty()){a.text("暂无计划",20,INK);a.text("请在网页端保存个人计划，再回到这里刷新。",16,GRAY);return;}
  if(!s.eligible)a.text("当前没有报名资格，请核对个人状态。",16,WARN);
  int i=0;
  for(PlanApi.Item item:s.items.values()){
   JSONObject e=item.display();
   a.text((++i)+"  "+e.optString("title"),20,INK);
   a.text(when(e),16,GRAY);
   a.text(item.status+(item.ticket.isEmpty()||item.status.equals(item.ticket)?"":" · "+item.ticket),16,BRAND);
   if(item.changed)a.text(item.live==null?"仅保留原安排，当前活动不可见":"场次已有更新，请核对详情",15,WARN);
   if(!item.conflicts.isEmpty())a.text("时间冲突 · "+item.conflicts.get(0)+(item.conflicts.size()>1?" 等 "+item.conflicts.size()+" 场":""),15,WARN);
   a.button("查看第 "+i+" 场详情",()->detail(s,item));
  }
 }
 private void detail(PlanApi.Snapshot s,PlanApi.Item item){
  page("计划详情");
  a.button("返回计划",()->list(s,""));a.button("重新核对全部场次",this::open);
  a.text(item.display().optString("title"),21,INK);
  a.text((item.live==null?"保存时的安排\n":"当前安排 · 北京时间\n")+when(item.display()),16,INK);
  a.text(item.status,17,BRAND);
  if(!item.ticket.isEmpty()&&!item.status.equals(item.ticket))a.text("票据记录 · "+item.ticket,16,GRAY);
  if(item.live!=null&&"live".equals(item.live.optString("phase"))&&item.live.optInt("public_catalog")==1){
   JSONObject e=item.live;
   if(e.optLong("register_at")>s.now)a.text("开放报名  "+a.stamp(e.optLong("register_at")),15,GRAY);
   a.text("报名截止  "+a.stamp(e.optLong("deadline"))+"\n余位 "+item.seats()+" / "+e.optInt("capacity")+"  ·  候补 "+e.optInt("waiting")+" 人",15,GRAY);
  }
  if(item.changed&&item.live!=null)a.text("场次已更新，原计划为\n"+item.original.optString("title")+"\n"+when(item.original),16,WARN);
  for(String conflict:item.conflicts)a.text("时间冲突 · "+conflict,16,WARN);
  a.text("仅核对计划与持票时间。移除计划不会退票、取消候补或报名。",15,GRAY);
  String blocked=s.blocked(item.id);
  if(!blocked.isEmpty()){a.text(blocked,16,WARN);return;}
  a.button("从计划中移除",()->confirm(s,item));
 }
 private void confirm(PlanApi.Snapshot s,PlanApi.Item item){
  if(!active()||dialog!=null)return;
  StringBuilder msg=new StringBuilder(item.display().optString("title")).append("\n").append(when(item.display()))
   .append("\n\n仅从第 ").append(s.revision).append(" 版计划移除这一场，保留其余 ").append(s.items.size()-1).append(" 场。票据及候补不变。");
  for(PlanApi.Item other:s.items.values())if(other!=item&&other.changed)
   msg.append("\n\n同时更新已变更场次的安排\n").append(other.live.optString("title")).append("\n").append(when(other.live));
  dialog=new AlertDialog.Builder(a).setTitle("确认移除这一场？").setMessage(msg)
   .setNegativeButton("保留",null).setPositiveButton("确认移除",(d,which)->{
    if(active()&&dialog==d)a.job(()->{
     try{
      PlanApi.Snapshot fresh=service.remove(s,item.id);
      return ()->{if(active())list(fresh,"已移除该场计划，票据及候补不变。");};
     }catch(SecurityException e){return fail("登录身份已改变，请重新登录后核对计划。");}
     catch(Api.Rejected e){return reload(e.status==409?"计划或场次已有新版。请核对下方最新安排，本次未自动重试。":"服务未接受变更，请核对最新资格和场次。");}
     catch(Exception e){return reload("提交结果未确认。请以重新读取的计划为准。");}
    });
   }).create();
  dialog.setOnDismissListener(d->{if(dialog==d)dialog=null;});
  dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);dialog.show();
 }
}
