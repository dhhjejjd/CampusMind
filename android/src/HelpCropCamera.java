package app.campusmind.mobile;

import android.app.Dialog;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.hardware.camera2.*;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.os.*;
import android.util.Size;
import android.view.*;
import android.widget.*;
import java.util.Collections;
import java.util.function.BiConsumer;

/** Freeze a bounded preview frame directly in RAM. No external camera or output file. */
final class HelpCropCamera implements TextureView.SurfaceTextureListener {
 private final Main host;
 private final Dialog dialog;
 private final TextureView preview;
 private final Button take;
 private final Handler ui=new Handler(Looper.getMainLooper());
 private final Runnable timeout=()->finish(null,"打开相机超时，可选图或手动输入。");
 private final BiConsumer<Bitmap,String> done;
 private CameraDevice device;
 private CameraCaptureSession session;
 private Surface surface;
 private Size size;
 private int sensor;
 private boolean closed;

 HelpCropCamera(Main host,BiConsumer<Bitmap,String> done){
  this.host=host;this.done=done;
  dialog=new Dialog(host,android.R.style.Theme_Material_NoActionBar_Fullscreen);
  dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  LinearLayout layout=new LinearLayout(host);layout.setOrientation(LinearLayout.VERTICAL);
  TextView hint=new TextView(host);hint.setGravity(Gravity.CENTER);
  hint.setText("请对准问题，避开姓名和证件\n拍下预览画面，仅供本机参考");
  hint.setTextSize(16);hint.setPadding(16,24,16,24);layout.addView(hint);
  preview=new TextureView(host);
  layout.addView(preview,new LinearLayout.LayoutParams(-1,0,1));
  LinearLayout row=new LinearLayout(host);
  Button cancel=new Button(host);cancel.setText("取消");cancel.setOnClickListener(v->finish(null,"已取消拍照。"));
  take=new Button(host);take.setText("拍下画面");take.setEnabled(false);take.setOnClickListener(v->capture());
  row.addView(cancel,new LinearLayout.LayoutParams(0,-2,1));row.addView(take,new LinearLayout.LayoutParams(0,-2,1));
  layout.addView(row);
  dialog.setContentView(layout);
  dialog.setOnCancelListener(d->finish(null,"已取消拍照。"));
 }
 void show(){
  preview.setSurfaceTextureListener(this);
  ui.postDelayed(timeout,12000);
  dialog.show();
 }
 @Override public void onSurfaceTextureAvailable(SurfaceTexture texture,int width,int height){
  if(closed||surface!=null)return;
  try{
   if(host.checkSelfPermission(android.Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){fail();return;}
   CameraManager manager=host.getSystemService(CameraManager.class);
   for(String id:manager.getCameraIdList()){
    CameraCharacteristics c=manager.getCameraCharacteristics(id);
    if(!Integer.valueOf(CameraCharacteristics.LENS_FACING_BACK).equals(c.get(CameraCharacteristics.LENS_FACING)))continue;
    StreamConfigurationMap map=c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
    if(map==null)continue;
    Size[] choices=map.getOutputSizes(SurfaceTexture.class);
    if(choices==null)continue;
    for(Size candidate:choices){
     int w=candidate.getWidth(),h=candidate.getHeight();
     if(w>1920||h>1440||w*h>2073600)continue;
     if(size==null||size.getWidth()*size.getHeight()<w*h)size=candidate;
    }
    if(size==null)continue;
    sensor=c.get(CameraCharacteristics.SENSOR_ORIENTATION);
    texture.setDefaultBufferSize(size.getWidth(),size.getHeight());
    transform();
    surface=new Surface(texture);
    manager.openCamera(id,new CameraDevice.StateCallback(){
     @Override public void onOpened(CameraDevice camera){
      if(closed){camera.close();return;}
      device=camera;
      try{
       camera.createCaptureSession(Collections.singletonList(surface),new CameraCaptureSession.StateCallback(){
        @Override public void onConfigured(CameraCaptureSession ready){
         if(closed){ready.close();return;}
         session=ready;
         try{
          CaptureRequest.Builder frame=device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
          frame.addTarget(surface);
          ready.setRepeatingRequest(frame.build(),null,ui);
         }catch(CameraAccessException|RuntimeException e){fail();}
        }
        @Override public void onConfigureFailed(CameraCaptureSession bad){bad.close();fail();}
       },ui);
      }catch(CameraAccessException|RuntimeException e){fail();}
     }
     @Override public void onDisconnected(CameraDevice camera){camera.close();fail();}
     @Override public void onError(CameraDevice camera,int error){camera.close();fail();}
    },ui);
    return;
   }
   fail();
  }catch(CameraAccessException|RuntimeException e){fail();}
 }
 private void transform(){
  if(size==null||closed||preview.getDisplay()==null)return;
  float w=preview.getWidth(),h=preview.getHeight();
  if(w<=0||h<=0)return;
  int rotation=preview.getDisplay().getRotation()*90;
  boolean swap=(sensor-rotation+360)%180!=0,quarter=rotation%180!=0;
  float bw=swap?size.getHeight():size.getWidth(),bh=swap?size.getWidth():size.getHeight();
  float scale=Math.min(w/bw,h/bh);
  Matrix m=new Matrix();
  m.setScale(scale*bw/(quarter?h:w),scale*bh/(quarter?w:h),w/2,h/2);
  Matrix r=new Matrix();r.setRotate(-rotation,w/2,h/2);
  m.preConcat(r);preview.setTransform(m);
 }
 @Override public void onSurfaceTextureSizeChanged(SurfaceTexture t,int w,int h){transform();}
 @Override public void onSurfaceTextureUpdated(SurfaceTexture t){
  if(!closed&&!take.isEnabled()){ui.removeCallbacks(timeout);take.setEnabled(true);}
 }
 @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture t){finish(null,"相机已关闭。");return true;}
 private void capture(){
  if(closed||!take.isEnabled())return;
  try{
   int w=preview.getWidth(),h=preview.getHeight();
   float scale=Math.min(1f,1536f/Math.max(w,h));
   Bitmap picture=preview.getBitmap(Math.round(w*scale),Math.round(h*scale));
   if(picture==null)fail();else finish(picture,"");
  }catch(RuntimeException|OutOfMemoryError e){fail();}
 }
 private void fail(){finish(null,"后置相机暂不可用，请改用选图或键盘输入。");}
 private void finish(Bitmap image,String message){
  if(closed)return;
  close();
  done.accept(image,message);
 }
 void close(){
  if(closed)return;
  closed=true;ui.removeCallbacks(timeout);
  preview.setSurfaceTextureListener(null);
  if(session!=null)session.close();
  if(device!=null)device.close();
  if(surface!=null)surface.release();
  if(dialog.isShowing())dialog.dismiss();
 }
}
