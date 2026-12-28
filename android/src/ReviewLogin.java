package app.campusmind.mobile;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/** A login attempt owns its credentials until both identity and schedule are ready. */
final class ReviewLogin {
 static final String PACKAGE = "app.campusmind.mobile.review";
 final Api api;
 final String user;
 JSONObject identity, state;
 private boolean authenticated;

 ReviewLogin(Api api, String user) {
  this.api = api;
  this.user = user;
 }

 static String origin(InputStream stream) throws Exception {
  byte[] bytes = new byte[281];
  int length = 0;
  while (length < bytes.length) {
   int count = stream.read(bytes, length, bytes.length - length);
   if (count < 0) break;
   length += count;
  }
  return SitePair.origin(new String(bytes, 0, length, StandardCharsets.US_ASCII));
 }

 boolean canReload() { return authenticated; }

 void load(String password) throws Exception {
  try {
   if (!authenticated) {
    api.login(user, password);
    authenticated = true;
   }
   JSONObject who = api.get("/api/auth/me");
   if (!user.equals(who.optString("user")) || who.optString("role").isEmpty())
    throw new SecurityException();
   JSONObject data = api.get("/api/state");
   if (data.optLong("updated") <= 0 || data.optJSONArray("events") == null)
    throw new IOException();
   identity = who;
   state = data;
  } catch (SecurityException denied) {
   authenticated = false;
   api.token = "";
   throw denied;
  }
 }
}
