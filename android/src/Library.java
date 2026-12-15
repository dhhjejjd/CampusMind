package app.campusmind.mobile;

import android.app.AlertDialog;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.widget.EditText;
import java.io.*;
import java.util.*;
import org.json.*;
import static app.campusmind.mobile.LibraryApi.field;

final class Library {
 static final int PICK=4722;
 private static final int INK=0xff232136,BRAND=0xff513ca1,GRAY=0xff575567,ERR=0xff94391f;
 private final Main a;
 private final LibraryApi docs;
 private final Runnable back;
 private List<JSONObject> rows=Collections.emptyList();
 private String query="";
 private int offset;
 private Library(Main a,Api api,Runnable back){this.a=a;this.docs=new LibraryApi(api);this.back=back;}
 static void open(Main a,Api api,Runnable back){
  Library view=new Library(a,api,back);
  view.base();view.refresh();
 }
 private void base(){a.page("我的隐私库");a.button("返回个人中心",back);}
 private void run(Main.Job work){
  a.job(()->{
   try{return work.run();}
   catch(SecurityException ex){return ()->a.note("请检查账号登录状态、文件访问权限或文档授权。");}
   catch(LibraryApi.Issue ex){return ()->a.note(ex.getMessage());}
   catch(Exception ex){return ()->a.note("网络中断或服务未就绪。若刚才执行了操作，请先刷新核对。");}
  });
 }
 private void refresh(){
  base();a.text("需联网读取个人资料。未收到服务结果时，请检查连接后重试。",15,GRAY);
  a.button("重新连接",this::refresh);
  run(()->{
   List<JSONObject> result=docs.list();
   return ()->{rows=result;show();};
  });
 }
 private static String state(JSONObject row){
  switch(field(row,"state")){
   case "pending":case "queued":return "等待索引";
   case "indexing":return "索引中";
   case "ready":return "可检索";
   case "failed":return "处理失败";
   default:return "状态待核对";
  }
 }
 private void show(){
  base();
  List<JSONObject> filtered=new ArrayList<>();
  for(JSONObject row:rows)if(LibraryApi.matches(row,query))filtered.add(row);
  if(offset>=filtered.size())offset=0;
  a.text("个人分区 · "+rows.size()+" 份资料  /  回收站请在网页端查看",14,GRAY);
  EditText box=a.field("按文件名、标签或文件夹查找",false);box.setText(query);
  a.button("搜索",()->{query=box.getText().toString().trim();offset=0;show();});
  if(!query.isEmpty())a.button("清除筛选",()->{query="";offset=0;show();});
  a.button("上传文件",this::choose);
  a.button("刷新索引状态",this::refresh);
  if(filtered.isEmpty()){a.text(rows.isEmpty()?"暂无文档，上传后可查看原文片段。":"未找到匹配资料，换个关键词试试。",16,GRAY);return;}
  int end=Math.min(offset+8,filtered.size());
  a.text("第 "+(offset+1)+"–"+end+" 份 / 共 "+filtered.size()+" 份",14,GRAY);
  for(JSONObject row:filtered.subList(offset,end)){
   a.button(field(row,"name"),()->detail(row));
   a.text(state(row)+"  ·  版本 "+row.optLong("version")+"  "+field(row,"folder"),14,GRAY);
  }
  if(offset>0)a.button("上一页",()->{offset-=8;show();});
  if(end<filtered.size())a.button("下一页",()->{offset=end;show();});
 }
 private void detail(JSONObject row){
  a.page("资料详情");a.button("返回文档列表",this::show);
  a.text(field(row,"name"),21,INK);
  a.text(state(row)+"  ·  版本 "+row.optLong("version")+"  ·  含历史共 "+row.optLong("bytes")+" 字节",14,BRAND);
  for(String key:new String[]{"folder","tags"})if(!field(row,key).isEmpty())a.text(("tags".equals(key)?"标签 · ":"文件夹 · ")+field(row,key),15,GRAY);
  if("ready".equals(field(row,"state")))a.button("查看引用与原文",()->run(()->{
   JSONArray refs=docs.preview(row);return ()->references(row,refs,0);
  }));
  else a.text("failed".equals(field(row,"state"))?"索引失败，暂不能检索。请在网页端重试。":"索引完成后才能引用，请稍后刷新。",16,GRAY);
  a.button("重新读取列表",this::refresh);
  a.button("删除文档",()->new AlertDialog.Builder(a).setTitle("确认永久删除？")
    .setMessage(field(row,"name")+" · 版本 "+row.optLong("version")+"\n删除后无法检索或下载，且不会进入回收站。")
    .setNegativeButton("取消",null).setPositiveButton("确认删除",(d,w)->run(()->{
     docs.delete(row);return ()->{a.note("删除请求已受理，正在核对列表。");refresh();};
    })).show()).setTextColor(0xffffffff);
 }
 private void references(JSONObject row,JSONArray refs,int start){
  a.page("原文引用");a.button("返回详情",()->detail(row));
  a.text(field(row,"name")+"  ·  版本 "+row.optLong("version"),17,INK);
  a.text("显示服务端返回的 "+refs.length()+" 段原文，最多 100 段，可能不完整。",14,GRAY);
  if(refs.length()==0)a.text("当前无可用引文，请刷新核对文档版本。",16,ERR);
  int end=Math.min(start+4,refs.length());
  for(int i=start;i<end;i++){
   JSONObject src=refs.optJSONObject(i);
   a.text("["+(i+1)+"] "+field(src,"location"),16,BRAND);
   a.text(field(src,"text"),16,INK);
  }
  if(start>0)a.button("前一组",()->references(row,refs,start-4));
  if(end<refs.length())a.button("后一组",()->references(row,refs,end));
 }
 private void choose(){
  Intent pick=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
  try{a.startActivityForResult(pick,PICK);}catch(android.content.ActivityNotFoundException ex){a.note("设备缺少文件选择器。");}
 }
 static void picked(Main a,Api api,Intent data,Runnable back){
  Uri uri=data.getData();
  if(uri==null||!"content".equals(uri.getScheme())){a.note("请选择系统文档提供器中的文件。");return;}
  Library view=new Library(a,api,back);
  view.run(()->{
   String name;
   try(Cursor c=a.getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
    if(c==null||!c.moveToFirst()||c.isNull(0))throw new LibraryApi.Issue("文件名不可读，请重新选择。");
    name=c.getString(0);
   }
   LibraryApi.format(name);
   return ()->new AlertDialog.Builder(a).setTitle("上传至个人分区？")
     .setMessage(name+"\n上限 8 MB。文件名和内容将发送到当前校园服务进行保存和索引，请先核实授权。")
     .setNegativeButton("取消",null).setPositiveButton("确认上传",(d,w)->view.run(()->{
      try(InputStream in=a.getContentResolver().openInputStream(uri)){
       view.docs.upload(name,LibraryApi.read(in,LibraryApi.MAX));
      }
      return ()->{a.note("文件已受理，请刷新查看索引状态。");view.refresh();};
     })).show();
  });
 }
}
