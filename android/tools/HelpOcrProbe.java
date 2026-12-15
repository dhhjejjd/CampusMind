package app.campusmind.mobile;

public final class HelpOcrProbe {
 private static void check(boolean ok){if(!ok)throw new AssertionError();}
 public static void main(String[] args){
  check(HelpOcrText.clean(null).isEmpty());
  check(HelpOcrText.clean(" 校 园 活 动 \n CAMPUS 2026\u202E \r\n").equals("校园活动 \n CAMPUS 2026"));
  check(HelpOcrText.append("草稿","   ")==null);
  check(HelpOcrText.append("","  核对后  ").equals("核对后"));
  check(HelpOcrText.append("原文","ABC\n123").equals("原文\nABC\n123"));
  check(HelpOcrText.append("原".repeat(498),"新").length()==500);
  check(HelpOcrText.append("原".repeat(499),"新")==null);
  check(HelpOcrText.append("原".repeat(498),"🌱")==null);
  check(HelpOcrText.append("","新".repeat(501))==null);
  System.out.println("PASS reviewed OCR text, original draft, empty and UTF-16 length limits");
 }
}
