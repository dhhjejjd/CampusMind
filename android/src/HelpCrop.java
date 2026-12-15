package app.campusmind.mobile;

/** A fit-center rectangle shared by drawing and touch handling. Source bounds are half-open. */
final class HelpCrop {
 final int width,height;
 final float left,top,right,bottom;
 HelpCrop(int w,int h,int viewWidth,int viewHeight){
  if(Math.min(Math.min(w,h),Math.min(viewWidth,viewHeight))<1)throw new IllegalArgumentException();
  width=w;height=h;
  float scale=Math.min((float)viewWidth/w,(float)viewHeight/h);
  left=(viewWidth-w*scale)/2;top=(viewHeight-h*scale)/2;
  right=left+w*scale;bottom=top+h*scale;
 }
 boolean contains(float x,float y){return x>=left&&x<=right&&y>=top&&y<=bottom;}
 int[] box(float x,float y,float endX,float endY){
  if(!contains(x,y)||!Float.isFinite(endX)||!Float.isFinite(endY))return null;
  float x0=Math.max(left,Math.min(x,endX)),y0=Math.max(top,Math.min(y,endY));
  float x1=Math.min(right,Math.max(x,endX)),y1=Math.min(bottom,Math.max(y,endY));
  if(x1<=x0||y1<=y0)return null;
  return new int[]{(int)Math.floor((x0-left)*width/(right-left)),
    (int)Math.floor((y0-top)*height/(bottom-top)),
    Math.min(width,(int)Math.ceil((x1-left)*width/(right-left))),
    Math.min(height,(int)Math.ceil((y1-top)*height/(bottom-top)))};
 }
 static int sample(int w,int h){
  if(w<1||h<1||w>32768||h>32768)throw new IllegalArgumentException();
  int n=1;
  while(Math.max(w,h)>1536*n)n*=2;
  return n;
 }

 // A newly opened page must not accept results from the page it replaced.
 static final class Requests {
  private static int next=0x6800;
  private int pending;
  private boolean closed;
  private static synchronized int allocate(){
   if(next>0x7fff)next=0x6800;
   return next++;
  }
  int start(){
   if(closed||pending!=0)throw new IllegalStateException();
   return pending=allocate();
  }
  boolean take(int code){
   if(closed||code==0||pending!=code)return false;
   pending=0;return true;
  }
  void close(){closed=true;pending=0;}
 }
}
