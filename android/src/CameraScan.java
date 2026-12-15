package app.campusmind.mobile;

import android.Manifest;
import android.app.Activity;
import android.app.Dialog;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.hardware.camera2.*;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.hardware.display.DisplayManager;
import android.media.*;
import android.os.*;
import android.util.Size;
import android.view.*;
import android.widget.*;
import java.util.*;
import java.util.function.Consumer;

final class CameraScan implements AutoCloseable, TextureView.SurfaceTextureListener, DisplayManager.DisplayListener {
    static Bitmap bitmap(String data) {
        var matrix=QrCodec.encode(data);
        int side=matrix.getWidth();
        int[] colors=new int[side*side];
        for(int y=0;y<side;y++)for(int x=0;x<side;x++)colors[y*side+x]=matrix.get(x,y)?Color.BLACK:Color.WHITE;
        return Bitmap.createBitmap(colors,side,side,Bitmap.Config.ARGB_8888);
    }

    private final Activity activity;
    private final Consumer<String> scanned;
    private final Runnable cancel;
    private final Dialog dialog;
    private final TextureView preview;
    private final DisplayManager displays;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final HandlerThread decoder=new HandlerThread("QR");
    private volatile boolean closed;
    private Size size;
    private int orientation;
    private CameraDevice device;
    private CameraCaptureSession session;
    private Surface surface;
    private ImageReader reader;
    private final Runnable timeout=()->fail("相机启动超时，请重试");

    static CameraScan open(Activity activity, Consumer<String> scanned, Runnable cancel) {
        CameraScan s=new CameraScan(activity,scanned,cancel);
        s.main.post(s::start);
        return s;
    }

    private CameraScan(Activity a,Consumer<String> handler,Runnable onCancel) {
        activity=a;scanned=handler;cancel=onCancel;
        displays=a.getSystemService(DisplayManager.class);
        dialog=new Dialog(a,android.R.style.Theme_Material_NoActionBar_Fullscreen);
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        LinearLayout body=new LinearLayout(a);body.setOrientation(LinearLayout.VERTICAL);
        TextView hint=new TextView(a);
        hint.setGravity(Gravity.CENTER);hint.setTextSize(17);hint.setPadding(20,42,20,30);
        hint.setText("将一张二维码完整放入画面\n仅在设备内识别，不保存画面");
        body.addView(hint);
        preview=new TextureView(a);
        body.addView(preview,new LinearLayout.LayoutParams(-1,0,1));
        Button stop=new Button(a);stop.setText("取消扫码");stop.setOnClickListener(v->finish(null));
        body.addView(stop);
        dialog.setContentView(body);dialog.setOnCancelListener(d->finish(null));
    }

    private void start(){
        if(closed)return;
        if(activity.isFinishing()||activity.isDestroyed()){close();return;}
        if(activity.checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED){
            fail("请先允许相机权限");return;
        }
        try {
            decoder.start();
            displays.registerDisplayListener(this,main);
            preview.setSurfaceTextureListener(this);
            dialog.show();
            main.postDelayed(timeout,10000);
        } catch(RuntimeException e){fail("相机不可用");}
    }

    @Override public void onSurfaceTextureAvailable(SurfaceTexture texture,int width,int height){
        if(closed||surface!=null)return;
        try{
            CameraManager manager=activity.getSystemService(CameraManager.class);
            for(String id:manager.getCameraIdList()){
                var c=manager.getCameraCharacteristics(id);
                if(!Integer.valueOf(CameraCharacteristics.LENS_FACING_BACK).equals(c.get(CameraCharacteristics.LENS_FACING)))continue;
                StreamConfigurationMap streams=c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
                if(streams==null)continue;
                Size[] supported=streams.getOutputSizes(ImageFormat.YUV_420_888);
                Size[] views=streams.getOutputSizes(SurfaceTexture.class);
                if(supported==null||views==null)continue;
                for(Size option:supported){
                    if(option.getWidth()>1280||option.getHeight()>960||!Arrays.asList(views).contains(option))continue;
                    if(size==null || option.getWidth()*option.getHeight()>size.getWidth()*size.getHeight())size=option;
                }
                if(size==null)continue;
                orientation=c.get(CameraCharacteristics.SENSOR_ORIENTATION);
                texture.setDefaultBufferSize(size.getWidth(),size.getHeight());
                transform();
                surface=new Surface(texture);
                reader=ImageReader.newInstance(size.getWidth(),size.getHeight(),ImageFormat.YUV_420_888,3);
                reader.setOnImageAvailableListener(this::decode,new Handler(decoder.getLooper()));
                manager.openCamera(id,new CameraDevice.StateCallback(){
                    public void onOpened(CameraDevice d){if(closed){d.close();return;}device=d;configure();}
                    public void onDisconnected(CameraDevice d){d.close();fail("相机已断开");}
                    public void onError(CameraDevice d,int error){d.close();fail("相机忙或不可用");}
                },main);
                return;
            }
            fail("未找到可用的后置摄像头");
        }catch(CameraAccessException|RuntimeException ex){fail("无法打开后置相机，请检查权限");}
    }

    private void configure(){
        try{
            List<Surface> targets=Arrays.asList(surface,reader.getSurface());
            device.createCaptureSession(targets,new CameraCaptureSession.StateCallback(){
                public void onConfigured(CameraCaptureSession s){
                    if(closed){s.close();return;}
                    session=s;
                    try{
                        var request=device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                        for(Surface target:targets)request.addTarget(target);
                        session.setRepeatingRequest(request.build(),null,main);
                        main.removeCallbacks(timeout);
                    }catch(CameraAccessException|RuntimeException e){fail("相机预览失败");}
                }
                public void onConfigureFailed(CameraCaptureSession s){s.close();fail("设备不支持此扫码模式");}
            },main);
        }catch(CameraAccessException|RuntimeException ex){fail("相机初始化失败");}
    }

    private void decode(ImageReader source){
        if(closed)return;
        try(Image image=source.acquireLatestImage()){
            if(image==null)return;
            Image.Plane y=image.getPlanes()[0];
            String value=QrCodec.decode(y.getBuffer(),image.getWidth(),image.getHeight(),y.getRowStride());
            if(value!=null)main.post(()->finish(value));
        }catch(IllegalStateException ignored){/* Session closed while acquiring a frame. */}
    }

    private void transform(){
        if(size==null||closed||preview.getDisplay()==null)return;
        float w=preview.getWidth(),h=preview.getHeight();
        if(w<=0||h<=0)return;
        int rotation=preview.getDisplay().getRotation()*90;
        boolean swap=(orientation-rotation+360)%180!=0;
        float bw=swap?size.getHeight():size.getWidth(),bh=swap?size.getWidth():size.getHeight();
        float scale=Math.min(w/bw,h/bh);
        Matrix m=new Matrix();
        boolean quarter=rotation%180!=0;
        m.setScale(scale*bw/(quarter?h:w),scale*bh/(quarter?w:h),w/2,h/2);
        Matrix rotate=new Matrix();
        rotate.setRotate(-rotation,w/2,h/2);
        m.preConcat(rotate);
        preview.setTransform(m);
    }
    public void onSurfaceTextureSizeChanged(SurfaceTexture t,int w,int h){transform();}
    public void onSurfaceTextureUpdated(SurfaceTexture t){}
    public boolean onSurfaceTextureDestroyed(SurfaceTexture t){finish(null);return true;}
    public void onDisplayChanged(int id){transform();}
    public void onDisplayAdded(int id){}
    public void onDisplayRemoved(int id){}
    private void fail(String message){
        if(closed)return;
        Toast.makeText(activity,message,Toast.LENGTH_SHORT).show();finish(null);
    }
    private void finish(String value){
        if(closed)return;
        close();
        if(activity.isFinishing()||activity.isDestroyed())return;
        if(value==null)cancel.run();else scanned.accept(value);
    }
    @Override public void close(){
        if(closed)return;
        closed=true;main.removeCallbacks(timeout);
        displays.unregisterDisplayListener(this);
        preview.setSurfaceTextureListener(null);
        if(session!=null)session.close();
        if(device!=null)device.close();
        if(surface!=null)surface.release();
        if(reader!=null){
            reader.setOnImageAvailableListener(null,null);
            new Handler(decoder.getLooper()).post(reader::close);
        }
        decoder.quitSafely();
        if(dialog.isShowing())dialog.dismiss();
    }
}
