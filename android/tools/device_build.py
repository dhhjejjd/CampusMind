from pathlib import Path
import os,subprocess as sp,zipfile,tempfile
base=Path(__file__).resolve().parents[1]
os.chdir(base)
t=Path(os.environ.get("CAMPUS_ANDROID_TOOLS",str(Path.home()/".campusmind-android-tools")))
def run(*cmd):sp.run(list(map(str,cmd)),check=True)
with tempfile.TemporaryDirectory(dir=t) as path:
 d=Path(path)
 run("javac","--release","17","-proc:none","-encoding","UTF-8","-cp",t/"android.jar","-d",d,"device/Check.java","device/LessonCheck.java")
 run("java","-cp",t/"r8.jar","com.android.tools.r8.D8","--min-api","26","--lib",t/"android.jar","--output",d,*d.rglob("*.class"))
 run(os.environ.get("CM_AAPT2",t/"aapt2.exe"),"link","-I",t/"android.jar","--manifest","device/AndroidManifest.xml","-o",d/"base.apk")
 with zipfile.ZipFile(d/"base.apk","a") as z:
  z.write(d/"classes.dex","classes.dex")
  z.write("device/lesson255.json","assets/lesson255.json")
 os.environ["CM_BUILD_PASS"]=(t/"demo.pass").read_text()
 run("java","-cp",t/"apksig.jar","tools/Sign.java",t/"demo.p12",d/"base.apk","CampusMind-check.apk")
