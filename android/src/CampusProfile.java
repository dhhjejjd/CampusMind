package app.campusmind.mobile;

import android.content.Context;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/** Display-only profile. It never changes API hosts, accounts, or business data. */
final class CampusProfile {
 private static CampusProfile active=new CampusProfile("知行校园","唐岛湾校区",new JSONObject(),false);
 final String brand,campus;
 final JSONObject aliases;
 final boolean blind;
 private CampusProfile(String brand,String campus,JSONObject aliases,boolean blind){
  this.brand=brand;this.campus=campus;this.aliases=aliases;this.blind=blind;
 }
 static CampusProfile current(){return active;}
 static void load(Context context){
  try(InputStream input=context.getAssets().open("campus-profile.json")){
   ByteArrayOutputStream output=new ByteArrayOutputStream();
   byte[] buffer=new byte[4096];int count;
   while((count=input.read(buffer))>=0)output.write(buffer,0,count);
   JSONObject selected=new JSONObject(new String(output.toByteArray(),StandardCharsets.UTF_8));
   JSONObject aliases=selected.optJSONObject("venueAliases");
   active=new CampusProfile(selected.optString("brand","知行校园"),selected.optString("campus","示范校园"),
    aliases==null?new JSONObject():aliases,selected.optBoolean("showSchoolName",false)==false);
  }catch(Exception ignored){
   active=new CampusProfile("知行校园","示范校园",new JSONObject(),true);
  }
 }
 String venue(String name){return name==null?"":aliases.optString(name,name);}
 String pageTitle(String title){return blind&&"校园今天".equals(title)?"今日副驾驶":title;}
}
