package app.campusmind.mobile;

import java.util.Arrays;
import java.util.Random;

/** JVM only. Compile together with src/HelpCrop.java. Uses no image files or Android services. */
public final class HelpCropProbe {
 private static void check(boolean valid){if(!valid)throw new AssertionError();}
 private static void box(int[] actual,int... expected){
  if(!Arrays.equals(expected,actual))throw new AssertionError(Arrays.toString(actual));
 }
 public static void main(String[] args){
  HelpCrop wide=new HelpCrop(800,400,400,400);
  box(wide.box(25,125,225,275),50,50,450,350);
  box(wide.box(225,275,25,125),50,50,450,350);
  box(wide.box(10.9f,120.25f,40.25f,170.75f),21,40,81,142);
  box(wide.box(0,100,405,450),0,0,800,400);
  check(wide.box(0,99,200,155)==null);
  check(wide.box(75,115,75,188)==null);
  check(wide.box(100,100,Float.NaN,10)==null);
  HelpCrop tall=new HelpCrop(400,1200,400,300);
  box(tall.box(160,250,300,-10),40,0,400,1000);
  check(tall.box(149,60,202,119)==null);
  Random rng=new Random(197);
  for(int i=0;i<10000;i++){
   int w=1+rng.nextInt(32768),h=1+rng.nextInt(32768);
   int sample=HelpCrop.sample(w,h);
   check(Integer.bitCount(sample)==1&&Math.max(w,h)<=sample*1536);
   HelpCrop fit=new HelpCrop((w+sample-1)/sample,(h+sample-1)/sample,
       240+rng.nextInt(1400),160+rng.nextInt(1000));
   box(fit.box(fit.left,fit.top,fit.right,fit.bottom),0,0,fit.width,fit.height);
   float x=fit.left+(fit.right-fit.left)*rng.nextFloat();
   float y=fit.top+(fit.bottom-fit.top)*rng.nextFloat();
   int[] result=fit.box(x,y,rng.nextInt(1800)-100,rng.nextInt(1400)-100);
   if(result!=null)check(result[0]>=0&&result[1]>=0&&result[2]<=fit.width&&result[3]<=fit.height
     &&result[2]>result[0]&&result[3]>result[1]);
  }
  HelpCrop.Requests first=new HelpCrop.Requests();
  int pending=first.start();
  check(pending>0x6000&&!first.take(pending+1));
  first.close();check(!first.take(pending));
  HelpCrop.Requests second=new HelpCrop.Requests();
  int next=second.start();
  check(!second.take(pending)&&second.take(next)&&!second.take(next));
  check(!second.take(0));
  System.out.println("PASS crop coordinates, 10000 aspect ratios, sample bound and obsolete callbacks");
 }
}
