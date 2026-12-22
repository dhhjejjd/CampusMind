package app.campusmind.mobile;

import java.text.Normalizer;
import java.util.*;
import org.json.*;

/** Local, deterministic candidate search. A venue alone cannot identify an event. */
final class PosterMatch {
 static String normalize(String value){
  return Normalizer.normalize(value,Normalizer.Form.NFKC).toLowerCase(Locale.ROOT)
    .replaceAll("[^\\p{L}\\p{N}]","");
 }
 static List<JSONObject> matches(JSONArray events,long now,String words){
  String key=normalize(words);
  List<JSONObject> result=new ArrayList<>();
  if(key.length()<2||words.length()>500)return result;
  for(int i=0;i<events.length();i++){
   JSONObject e=events.optJSONObject(i);
   if(!ScheduleCheck.visible(e,now))continue;
   String title=normalize(e.optString("title",""));
   if(title.length()<2)continue;
   if(key.contains(title)||title.contains(key))result.add(e);
  }
  result.sort(Comparator.comparingInt((JSONObject e)->key.contains(normalize(e.optString("title")))?0:1)
    .thenComparingLong(e->e.optLong("starts")).thenComparingInt(e->e.optInt("id")));
  return result;
 }
}
