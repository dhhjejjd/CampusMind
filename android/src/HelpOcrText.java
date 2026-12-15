package app.campusmind.mobile;

final class HelpOcrText {
 static String clean(String value){
  if(value==null)return "";
  return value.replaceAll("[\\p{Cf}\\x00-\\x08\\x0B-\\x1F\\x7F]","")
    .replaceAll("(?<=[一-龥]) +(?=[一-龥])","").trim();
 }
 static String append(String draft,String reviewed){
  String add=reviewed.trim();
  if(add.isEmpty())return null;
  String joined=draft.isEmpty()?add:draft+"\n"+add;
  return joined.length()<=500?joined:null;
 }
}
