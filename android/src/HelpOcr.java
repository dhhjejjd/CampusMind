package app.campusmind.mobile;

import android.content.Context;
import android.graphics.*;
import com.googlecode.tesseract.android.TessBaseAPI;
import java.io.*;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;

/** One recognition. Only the two public models are written to disk. */
final class HelpOcr {
 private volatile boolean cancelled;
 private TessBaseAPI running;

 synchronized void cancel(){
  cancelled=true;
  if(running!=null)running.stop();
 }

 private static boolean matches(File file,String expected)throws Exception{
  if(!file.isFile())return false;
  MessageDigest digest=MessageDigest.getInstance("SHA-256");
  byte[] buf=new byte[32768];
  try(InputStream in=new FileInputStream(file)){
   int n;
   while((n=in.read(buf))!=-1)digest.update(buf,0,n);
  }
  byte[] sum=digest.digest();
  for(int i=0;i<sum.length;i++)
   if((sum[i]&255)!=Integer.parseInt(expected.substring(i*2,i*2+2),16))return false;
  return true;
 }
 private static synchronized void install(Context app,File dir,String name,String expected)throws Exception{
  File model=new File(dir,name);
  if(matches(model,expected))return;
  if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException();
  File temp=File.createTempFile("model",".tmp",dir);
  try{
   try(InputStream in=app.getAssets().open("ocr/"+name)){
    Files.copy(in,temp.toPath(),StandardCopyOption.REPLACE_EXISTING);
   }
   if(!matches(temp,expected))throw new IOException();
   Files.move(temp.toPath(),model.toPath(),StandardCopyOption.REPLACE_EXISTING);
  }finally{temp.delete();}
 }

 String read(Context app,Bitmap image,int[] region){
  try{
   if(cancelled)return "";
   File base=new File(app.getNoBackupFilesDir(),"ocr-fast-4.1.0");
   File dir=new File(base,"tessdata");
   install(app,dir,"chi_sim.traineddata","a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730");
   if(cancelled)return "";
   install(app,dir,"eng.traineddata","7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2");
   if(cancelled)return "";
   TessBaseAPI api=new TessBaseAPI();
   try{
    if(!api.init(base.getAbsolutePath(),"chi_sim+eng",TessBaseAPI.OEM_LSTM_ONLY))return "";
    if(cancelled)return "";
    api.setPageSegMode(TessBaseAPI.PageSegMode.PSM_SINGLE_BLOCK);
    Rect source=region==null?new Rect(0,0,image.getWidth(),image.getHeight()):
     new Rect(region[0],region[1],region[2],region[3]);
    if(Math.min(source.width(),source.height())<8)return "";
    // Flatten transparent pixels on white and copy only the selected, already masked area.
    Bitmap block=Bitmap.createBitmap(source.width()+32,source.height()+32,Bitmap.Config.ARGB_8888);
    try{
     Canvas canvas=new Canvas(block);canvas.drawColor(Color.WHITE);
     canvas.drawBitmap(image,source,new Rect(16,16,16+source.width(),16+source.height()),null);
     api.setImage(block);
    }finally{block.recycle();}
    synchronized(this){
     if(cancelled)return "";
     running=api;
    }
    // stop() interrupts getHOCRText. getUTF8Text alone would block until completion.
    api.getHOCRText(0);
    return cancelled?"":HelpOcrText.clean(api.getUTF8Text());
   }finally{
    synchronized(this){running=null;}
    api.recycle();
   }
  }catch(Exception|LinkageError|OutOfMemoryError ignored){
   return "";
  }
 }
}
