package app.campusmind.mobile;

import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.speech.RecognizerIntent;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;
import java.util.ArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Ephemeral visual reference and explicit system dictation. No image leaves this component. */
final class HelpCapture implements Application.ActivityLifecycleCallbacks {
 private static final int PICK=1,SPEAK=2,CAMERA=3;
 private final Main host;
 private final EditText text;
 private final TextView status;
 private final LinearLayout editor;
 private final Picture picture;
 private final HelpCrop.Requests requests=new HelpCrop.Requests();
 private final ExecutorService io=Executors.newSingleThreadExecutor();
 private int waiting;
 private boolean active=true,closed;
 private Runnable resumeAction;
 private HelpCropCamera camera;
 private AlertDialog prompt;
 private CancellationSignal loading;

 HelpCapture(Main host,LinearLayout container,EditText text,TextView status){
  this.host=host;this.text=text;this.status=status;
  text.setSaveEnabled(false);
  text.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
  text.setImeOptions(text.getImeOptions()|android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
  LinearLayout row=new LinearLayout(host);container.addView(row);
  button(row,"拍照",this::camera);
  button(row,"选图",()->launch(PICK));
  button(row,"语音",this::speak);
  hint(container,"图片仅作本机参考，不识字、不上传。请对照图片手动改写问题。");
  editor=new LinearLayout(host);editor.setOrientation(LinearLayout.VERTICAL);
  editor.setVisibility(View.GONE);container.addView(editor);
  picture=new Picture();
  editor.addView(picture,new LinearLayout.LayoutParams(-1,dp(234)));
  hint(editor,"在图内拖出方框，再选裁切或遮挡。修改不可撤销，离开或转入后台清除图片。");
  LinearLayout actions=new LinearLayout(host);editor.addView(actions);
  button(actions,"裁切",()->picture.edit(0));
  button(actions,"遮挡",()->picture.edit(1));
  button(actions,"转向",()->picture.edit(2));
  button(actions,"移除",()->{clearImage();say("已移除参考图。");});
  host.getApplication().registerActivityLifecycleCallbacks(this);
 }
 private int dp(int n){return Math.round(n*host.getResources().getDisplayMetrics().density);}
 private void hint(LinearLayout parent,String label){
  TextView t=new TextView(host);t.setText(label);t.setTextSize(14);t.setTextColor(0xff575567);
  t.setPadding(0,dp(4),0,dp(6));parent.addView(t);
 }
 private void button(LinearLayout row,String label,Runnable click){
  Button b=new Button(host);b.setAllCaps(false);b.setText(label);b.setTextSize(15);
  b.setTextColor(0xff513ca1);b.setPadding(0,0,0,0);b.setMinHeight(dp(48));
  b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xffeeeaf9));
  b.setOnClickListener(v->{
   if(!valid()||!active||waiting!=0||camera!=null||!text.isEnabled())return;
   if(loading!=null){say("正在读取图片，请稍等。");return;}
   click.run();
  });
  row.addView(b,new LinearLayout.LayoutParams(0,-2,1));
 }
 private boolean valid(){return !closed&&!host.isFinishing()&&!host.isDestroyed();}
 private void say(String msg){if(valid())status.setText(msg);}
 private void keyboard(String msg){
  say(msg);text.requestFocus();
  host.getSystemService(InputMethodManager.class).showSoftInput(text,InputMethodManager.SHOW_IMPLICIT);
 }
 private void whenActive(Runnable action){
  if(!valid())return;
  if(active)action.run();else resumeAction=action;
 }

 private void speak(){
  prompt=new AlertDialog.Builder(host).setTitle("使用系统语音识别？")
   .setMessage("优先尝试离线识别。系统语音服务可能联网并处理音频。请勿口述密码、姓名或联系方式。转写只追加到草稿，可修改后再决定是否发送。")
   .setNegativeButton("取消",null).setPositiveButton("同意并开始",(d,w)->launch(SPEAK)).create();
  prompt.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  prompt.setOnDismissListener(d->prompt=null);
  prompt.show();
 }
 private void camera(){
  if(host.checkSelfPermission(android.Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){
   launch(CAMERA);return;
  }
  try{
   camera=new HelpCropCamera(host,(image,msg)->{
    camera=null;
    if(active&&valid()){if(image==null)say(msg);else show(image);}
   });
   camera.show();
  }catch(RuntimeException e){stopCamera();say("无法打开相机，请改用选图。");}
 }
 private void stopCamera(){
  if(camera!=null){camera.close();camera=null;}
 }
 private void launch(int type){
  if(!valid()||!active||waiting!=0)return;
  int code=requests.start();waiting=type;
  try{
   if(type==CAMERA)host.requestPermissions(new String[]{android.Manifest.permission.CAMERA},code);
   else if(type==PICK)host.startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
     .addCategory(Intent.CATEGORY_OPENABLE).setType("image/*").putExtra(Intent.EXTRA_LOCAL_ONLY,true),code);
   else host.startActivityForResult(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
     .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
     .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true)
     .putExtra(RecognizerIntent.EXTRA_LANGUAGE,"zh-CN").putExtra(RecognizerIntent.EXTRA_MAX_RESULTS,1),code);
  }catch(RuntimeException e){
   requests.take(code);waiting=0;
   keyboard(type==SPEAK?"系统语音服务不可用，请用键盘输入。":"无法打开，请用键盘输入。");
  }
 }
 boolean permission(int code,int[] grants){
  if(waiting!=CAMERA||!requests.take(code))return false;
  waiting=0;
  whenActive(()->{
   if(grants!=null&&grants.length>0&&grants[0]==PackageManager.PERMISSION_GRANTED
       &&host.checkSelfPermission(android.Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED)camera();
   else say("未获相机权限，可选图或手动输入。");
  });
  return true;
 }
 boolean result(int code,int resultCode,Intent data){
  if((waiting!=PICK&&waiting!=SPEAK)||!requests.take(code))return false;
  int type=waiting;waiting=0;
  whenActive(()->{
   if(resultCode!=Activity.RESULT_OK||data==null){
    if(type==SPEAK)keyboard("未收到转写，请用键盘输入。");else say("未选择图片。");
    return;
   }
   try{
    if(type==PICK){read(data.getData());return;}
    ArrayList<String> list=data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
    String words=list==null||list.isEmpty()?"":list.get(0).trim();
    if(words.isEmpty()){keyboard("没有听清，请用键盘输入。");return;}
    if(text.length()+words.length()>500){keyboard("转写过长，已保留原草稿，请分段输入。");return;}
    text.append(words);text.requestFocus();text.setSelection(text.length());
    say("转写已追加，请核对并修改文字。");
   }catch(RuntimeException e){keyboard("无法读取结果，请用键盘输入。");}
  });
  return true;
 }

 private void read(Uri uri){
  if(uri==null||!"content".equals(uri.getScheme())){say("请从设备选择本地图片。");return;}
  final CancellationSignal token=loading=new CancellationSignal();
  say("正在本机读取图片…");
  io.execute(()->{
   Bitmap decoded=null;
   try(ParcelFileDescriptor fd=host.getContentResolver().openFileDescriptor(uri,"r",token)){
    if(fd!=null&&fd.getStatSize()<=24L*1024*1024){
     BitmapFactory.Options opts=new BitmapFactory.Options();
     opts.inJustDecodeBounds=true;
     BitmapFactory.decodeFileDescriptor(fd.getFileDescriptor(),null,opts);
     opts.inSampleSize=HelpCrop.sample(opts.outWidth,opts.outHeight);
     opts.inJustDecodeBounds=false;
     opts.inPreferredConfig=Bitmap.Config.ARGB_8888;
     token.throwIfCanceled();
     decoded=BitmapFactory.decodeFileDescriptor(fd.getFileDescriptor(),null,opts);
    }
   }catch(Exception|OutOfMemoryError ignored){/* Provider errors can include the private document URI. */}
   final Bitmap image=decoded;
   host.runOnUiThread(()->{
    if(token!=loading||token.isCanceled()||!valid()||!active){
     if(image!=null)image.recycle();
     return;
    }
    loading=null;
    if(image==null||image.getWidth()>1536||image.getHeight()>1536){
     if(image!=null)image.recycle();
     say("图片过大或无法读取。请选择 24 MB 以内的本地图片。");
    }
    else show(image);
   });
  });
 }
 private void show(Bitmap image){
  picture.set(image);
  editor.setVisibility(View.VISIBLE);
  say("已打开本机参考图，请框选需要的部分。");
 }
 private void clearImage(){
  if(loading!=null){loading.cancel();loading=null;}
  picture.set(null);editor.setVisibility(View.GONE);
 }

 private final class Picture extends View {
  private final Paint paint=new Paint(Paint.FILTER_BITMAP_FLAG);
  private Bitmap image;
  private HelpCrop fit;
  private int[] selection;
  private float x,y;
  private boolean dragging;

  Picture(){
   super(HelpCapture.this.host);
   setBackgroundColor(0xff232136);
   setContentDescription("本机参考图。拖动框选要裁切或遮挡的区域。");
   setSaveEnabled(false);
  }
  void set(Bitmap value){
   image=value;dragging=false;selection=null;
   fit=image==null||getWidth()<1||getHeight()<1?null:
    new HelpCrop(image.getWidth(),image.getHeight(),getWidth(),getHeight());
   invalidate();
  }
  @Override protected void onSizeChanged(int w,int h,int oldW,int oldH){set(image);}
  @Override protected void onDraw(Canvas c){
   if(fit==null)return;
   paint.setStyle(Paint.Style.FILL);paint.setColor(Color.WHITE);
   c.drawBitmap(image,null,new RectF(fit.left,fit.top,fit.right,fit.bottom),paint);
   if(selection==null)return;
   int[] box=selection;
   float dx=(fit.right-fit.left)/fit.width,dy=(fit.bottom-fit.top)/fit.height;
   RectF area=new RectF(fit.left+box[0]*dx,fit.top+box[1]*dy,fit.left+box[2]*dx,fit.top+box[3]*dy);
   paint.setColor(0x44513ca1);c.drawRect(area,paint);
   paint.setStyle(Paint.Style.STROKE);paint.setColor(0xff14b8a6);paint.setStrokeWidth(dp(3));
   c.drawRect(area,paint);
  }
  @Override public boolean performClick(){super.performClick();return true;}
  @Override public boolean onTouchEvent(MotionEvent e){
   if(fit==null||!active||!valid())return false;
   switch(e.getActionMasked()){
    case MotionEvent.ACTION_DOWN:
     x=e.getX();y=e.getY();
     if(!fit.contains(x,y))return false;
     getParent().requestDisallowInterceptTouchEvent(true);
     dragging=true;selection=null;invalidate();return true;
    case MotionEvent.ACTION_UP:
    case MotionEvent.ACTION_MOVE:
     if(!dragging)return false;
     selection=fit.box(x,y,e.getX(),e.getY());invalidate();
     if(e.getActionMasked()==MotionEvent.ACTION_UP){
      dragging=false;getParent().requestDisallowInterceptTouchEvent(false);performClick();
     }
     return true;
    default:
     dragging=false;selection=null;getParent().requestDisallowInterceptTouchEvent(false);
     invalidate();return true;
   }
  }
  void edit(int op){
   if(image==null)return;
   if(op!=2&&(selection==null||selection[2]-selection[0]<2||selection[3]-selection[1]<2)){
    say("请先在图片内拖出一个方框。");return;
   }
   try{
    int[] b=selection;
    if(op==2){
     Matrix turn=new Matrix();turn.postRotate(90);
     set(Bitmap.createBitmap(image,0,0,image.getWidth(),image.getHeight(),turn,false));
    }else if(op==0){
     set(Bitmap.createBitmap(image,b[0],b[1],b[2]-b[0],b[3]-b[1]));
    }else{
     Bitmap masked=image.copy(Bitmap.Config.ARGB_8888,true);
     if(masked==null)throw new IllegalStateException();
     Paint black=new Paint();black.setColor(Color.BLACK);
     new Canvas(masked).drawRect(b[0],b[1],b[2],b[3],black);
     set(masked);
    }
    say(op==0?"已裁切。":op==1?"已遮挡所选部分，可继续框选。":"已顺时针旋转。");
   }catch(RuntimeException|OutOfMemoryError e){say("无法修改，请改用较小的图片。");}
  }
 }

 void close(){
  if(closed)return;
  closed=true;active=false;waiting=0;resumeAction=null;requests.close();
  host.getApplication().unregisterActivityLifecycleCallbacks(this);
  if(prompt!=null)prompt.dismiss();
  stopCamera();clearImage();io.shutdownNow();
 }
 @Override public void onActivityPaused(Activity a){
  if(a!=host||closed)return;
  active=false;stopCamera();
  if(prompt!=null)prompt.dismiss();
  if(loading!=null)clearImage();
 }
 @Override public void onActivityResumed(Activity a){
  if(a!=host||!valid())return;
  active=true;
  Runnable action=resumeAction;resumeAction=null;
  if(action!=null)action.run();
 }
 @Override public void onActivityStopped(Activity a){
  if(a!=host||closed)return;
  if(picture.image!=null)say("离开页面后已移除本机参考图。");
  clearImage();
 }
 @Override public void onActivityDestroyed(Activity a){if(a==host)close();}
 @Override public void onActivityCreated(Activity a,Bundle b){}
 @Override public void onActivityStarted(Activity a){}
 @Override public void onActivitySaveInstanceState(Activity a,Bundle b){}
}
