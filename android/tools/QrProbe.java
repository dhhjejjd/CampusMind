package app.campusmind.mobile;
import java.util.*;
import java.nio.ByteBuffer;

/** Synthetic payloads only. Never output QR or decoded data. */
public final class QrProbe {
 public static void main(String[] args) {
  Random r=new Random(180);
  int failures=0;
  for(int i=0;i<256;i++){
   byte[] bytes=new byte[32];r.nextBytes(bytes);
   String value=Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
   var m=QrCodec.encode(value);
   int w=m.getWidth(),h=m.getHeight(),stride=w+i%17;
   byte[] frame=new byte[stride*h+3];
   for(int y=0;y<h;y++)for(int x=0;x<w;x++)frame[3+y*stride+x]=(byte)(m.get(x,y)?0:255);
   if(!value.equals(QrCodec.decode(ByteBuffer.wrap(frame,3,stride*h),w,h,stride)))failures++;
  }
  if(failures!=0)throw new AssertionError("undecoded synthetic frames "+failures+"/256");
  System.out.println("PASS 256 synthetic QR frames including row padding and offset");
 }
}
