<%@ page trimDirectiveWhitespaces="true" session="false" contentType="application/json;charset=UTF-8" %><%
response.setHeader("Cache-Control","private,no-store");
campus.config.BuildInfo.read(request,response);
%>
