package app.campusmind.mobile;
import java.awt.image.BufferedImage;
import java.io.File;
import javax.imageio.ImageIO;

/** Produce the origin-only code offline. Publish the fingerprint separately. */
public final class SitePoster {
 public static void main(String[] args)throws Exception{
  String base=SitePair.origin(args[0]);
  var matrix=QrCodec.encode(SitePair.TAG+base);
  var image=new BufferedImage(matrix.getWidth(),matrix.getHeight(),BufferedImage.TYPE_BYTE_BINARY);
  for(int x=0;x<matrix.getWidth();x++)for(int y=0;y<matrix.getHeight();y++)
   image.setRGB(x,y,matrix.get(x,y)?0:0xffffff);
  if(!ImageIO.write(image,"png",new File(args[1])))throw new java.io.IOException();
  String label=SitePair.label(base);
  System.out.println("Independent address fingerprint: "+label.substring(0,4)+"-"+label.substring(4,8)+"-"+label.substring(8));
 }
}
