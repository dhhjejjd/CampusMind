"""Offline model smoke test and JVM draft tests. No device, account or server needed."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile
import zipfile

from PIL import Image, ImageDraw, ImageFont


ANDROID = Path(__file__).resolve().parents[1]
APK = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ANDROID / "CampusMind.apk"
LANGUAGES = {
    "chi_sim": "a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730",
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
}


def inspect_apk(folder):
    with zipfile.ZipFile(APK) as apk:
        dex = apk.read("classes.dex")
        assert b"Landroid/webkit/WebView;" not in dex
        assert b"Lapp/campusmind/mobile/HelpOcr;" in dex
        assert b"Lcom/googlecode/tesseract/android/TessBaseAPI;" in dex
        for abi in ("x86", "x86_64", "armeabi-v7a", "arm64-v8a"):
            for name in ("jpeg", "pngx", "leptonica", "tesseract"):
                assert apk.read(f"lib/{abi}/lib{name}.so").startswith(b"\x7fELF")
        for notice in ("Ocr200.md", "Apache-2.0.txt", "leptonica-1.85.0.txt", "libpng-1.6.48.txt"):
            assert apk.read("assets/ocr/" + notice)
        for lang, digest in LANGUAGES.items():
            name = lang + ".traineddata"
            data = apk.read("assets/ocr/" + name)
            assert hashlib.sha256(data).hexdigest() == digest
            (folder / name).write_bytes(data)
        print("PASS APK OCR classes, four ABI sets, two language SHA-256 checks and notices", flush=True)


def drafts(folder):
    subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-d", folder,
                    "src/HelpOcrText.java", "tools/HelpOcrProbe.java"], check=True, cwd=ANDROID)
    subprocess.run(["java", "-cp", folder, "app.campusmind.mobile.HelpOcrProbe"], check=True)


def smoke(folder):
    font = ImageFont.truetype(os.getenv("CAMPUS_CJK_FONT", "C:/Windows/Fonts/msyh.ttc"), 60)
    page = Image.new("RGB", (650, 240), "white")
    pen = ImageDraw.Draw(page)
    pen.text((40, 10), "校园活动", font=font, fill="black")
    pen.text((40, 120), "CAMPUS 2026", font=font, fill="black")
    page.save(folder / "sample.png")
    pen.rectangle((0, 110, 650, 240), fill="black")
    page.save(folder / "masked.png")
    script = """
const {createWorker,OEM,PSM}=require('tesseract.js')
const path=require('node:path'), assert=require('node:assert/strict')
async function main(){
 const dir=process.argv[1]
 const worker=await createWorker('chi_sim+eng',OEM.LSTM_ONLY,{langPath:dir,gzip:false,cacheMethod:'none'})
 try{
   await worker.setParameters({tessedit_pageseg_mode:PSM.SINGLE_BLOCK})
   const read=async name=>(await worker.recognize(path.join(dir,name+'.png'))).data.text.replace(/\\s/g,'')
   const all=await read('sample'), masked=await read('masked')
   assert.ok(all.includes('校园活动')&&all.includes('CAMPUS2026'),all)
   assert.ok(masked.includes('校园活动')&&!masked.includes('2026'),masked)
   console.log('PASS host Tesseract.js with APK models on synthetic Chinese, English, digits and masked line')
 }finally{ await worker.terminate() }
}
main().catch(e=>{console.error(e);process.exitCode=1})
"""
    subprocess.run(["node", "-e", script, folder], cwd=ANDROID.parent, timeout=75, check=True)


if __name__ == "__main__":
    if os.getenv("JAVA_HOME"):
        os.environ["PATH"] = str(Path(os.environ["JAVA_HOME"]) / "bin") + os.pathsep + os.environ["PATH"]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        inspect_apk(path)
        drafts(path)
        smoke(path)
