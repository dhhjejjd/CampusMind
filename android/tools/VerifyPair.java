import com.android.apksig.ApkVerifier;
import java.io.File;
import java.security.cert.X509Certificate;

class VerifyPair {
 public static void main(String[] files)throws Exception{
  X509Certificate key=null;
  for(String file:files){
   var result=new ApkVerifier.Builder(new File(file)).setMinCheckedPlatformVersion(26).build().verify();
   if(!result.isVerified()||!result.isVerifiedUsingV2Scheme()||!result.isVerifiedUsingV3Scheme()||
      result.getSignerCertificates().size()!=1)throw new AssertionError();
   X509Certificate cert=result.getSignerCertificates().get(0);
   if(key!=null&&!key.equals(cert))throw new AssertionError();
   key=cert;
  }
  System.out.println("PASS APK pair v2/v3 and matching signer");
 }
}
