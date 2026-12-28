from pathlib import Path
import argparse,os,subprocess as sp,zipfile,tempfile
parser=argparse.ArgumentParser()
parser.add_argument('--review',action='store_true',help='Build the instrumentation for the review test APK')
review=parser.parse_args().review
base=Path(__file__).resolve().parents[1]
os.chdir(base)
t=Path(os.environ.get("CAMPUS_ANDROID_TOOLS",str(Path.home()/".campusmind-android-tools")))
def run(*cmd):sp.run(list(map(str,cmd)),check=True)
with tempfile.TemporaryDirectory(dir=t) as path:
 d=Path(path)
 run("javac","--release","17","-proc:none","-encoding","UTF-8","-cp",t/"android.jar","-d",d,"device/Check.java","device/LessonCheck.java")
 run("java","-cp",t/"r8.jar","com.android.tools.r8.D8","--min-api","26","--lib",t/"android.jar","--output",d,*d.rglob("*.class"))
 manifest=Path("device/AndroidManifest.xml")
 if review:
  text=manifest.read_text(encoding="utf8")
  text=text.replace('package="app.campusmind.mobile.check"', 'package="app.campusmind.mobile.review.check"')
  text=text.replace('android:targetPackage="app.campusmind.mobile"', 'android:targetPackage="app.campusmind.mobile.review"')
  manifest=d/"AndroidManifest.xml"
  manifest.write_text(text,encoding="utf8")
 run(os.environ.get("CM_AAPT2",t/"aapt2.exe"),"link","-I",t/"android.jar","--manifest",manifest,"-o",d/"base.apk")
 with zipfile.ZipFile(d/"base.apk","a") as z:
  z.write(d/"classes.dex","classes.dex")
  z.write("device/lesson255.json","assets/lesson255.json")
 key="review-test" if review else "demo"
 output="CampusMind-review-check.apk" if review else "CampusMind-check.apk"
 os.environ["CM_BUILD_PASS"]=(t/(key+".pass")).read_text()
 run("java","-cp",t/"apksig.jar","tools/Sign.java",t/(key+".p12"),d/"base.apk",output)
