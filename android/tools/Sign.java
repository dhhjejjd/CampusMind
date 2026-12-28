import com.android.apksig.*;
import java.io.*;
import java.security.*;
import java.security.cert.X509Certificate;
import java.util.Collections;
class Sign {
 public static void main(String[] a)throws Exception{
  char[] p=System.getenv("CM_BUILD_PASS").toCharArray();
  KeyStore ks=KeyStore.getInstance("PKCS12");
  try(FileInputStream f=new FileInputStream(a[0])){ks.load(f,p);}
  var cfg=new ApkSigner.SignerConfig.Builder("demo",(PrivateKey)ks.getKey("demo",p),Collections.singletonList((X509Certificate)ks.getCertificate("demo"))).build();
  File out=new File(a[2]);
  new ApkSigner.Builder(Collections.singletonList(cfg)).setInputApk(new File(a[1])).setOutputApk(out).setMinSdkVersion(26).setV1SigningEnabled(false).setV2SigningEnabled(true).setV3SigningEnabled(true).build().sign();
  var v=new ApkVerifier.Builder(out).setMinCheckedPlatformVersion(26).build().verify();
  if(!v.isVerified()||!v.isVerifiedUsingV2Scheme()||!v.isVerifiedUsingV3Scheme())throw new IOException(v.getAllErrors().toString());
  byte[] certificate=v.getSignerCertificates().get(0).getEncoded();
  System.out.println("certificate SHA-256="+java.util.HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(certificate)));
  System.out.println("verified APK v2="+v.isVerifiedUsingV2Scheme()+" v3="+v.isVerifiedUsingV3Scheme());
 }
}
