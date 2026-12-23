package app.campusmind.mobile;

/** Deterministic, privacy-first route decision used before any network call. */
final class EdgeRoute {
 enum Source { LOCAL, CLOUD_GRAPH, OFFLINE_CACHE }
 static final class Decision {
  final Source source; final boolean uploadAllowed; final String reason;
  Decision(Source source,boolean uploadAllowed,String reason){this.source=source;this.uploadAllowed=uploadAllowed;this.reason=reason;}
 }
 static Decision decide(String question,boolean online){
  String q=question==null?"":question.trim();
  if(!online)return new Decision(Source.OFFLINE_CACHE,false,"仅使用已同步内容");
  if(q.matches("(?s).*(隐私|身份证|手机号|密码|票码|人脸|复习本|我的资料|个人计划|报名记录|签到记录).*"))return new Decision(Source.LOCAL,false,"敏感内容留在本机");
  if(q.matches("(?s).*(跨文档|多跳|知识图谱|图谱|关系|综合归纳|比较多份|因果).*"))return new Decision(Source.CLOUD_GRAPH,true,"复杂问题需要图谱检索");
  return new Decision(Source.LOCAL,false,"简单问题优先本地处理");
 }
 static String label(Decision d){return d.source==Source.LOCAL?"本机智能助手":d.source==Source.CLOUD_GRAPH?"在线智能检索":"离线只读";}
 private EdgeRoute(){}
}
