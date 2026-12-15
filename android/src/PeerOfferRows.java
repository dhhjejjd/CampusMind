package app.campusmind.mobile;

import java.util.function.Consumer;

/** Only show topics covered by a currently active private request. */
final class PeerOfferRows {
 private PeerOfferRows(){}
 static void render(Main host,PeerApi.Snapshot data,Consumer<PeerApi.Offer> reserve){
  host.text("匹配的时段",20,0xff232136);
  if(data.offers.isEmpty()){
   host.text("暂无匹配时段。请在「学习求助」确认已选择「找人讲 15 分钟」，或稍后刷新。",15,0xff575567);
   return;
  }
  for(PeerApi.Offer offer:data.offers.values()){
   host.text(PeerPage.topic(offer.topic)+" · 线上互助\n"+PeerPage.range(offer.starts),16,0xff232136);
   host.text("时段尾号 "+offer.id.substring(28)+" · 剩余 "+offer.available+" / "+offer.capacity+" 席"+
     (offer.blocked.isEmpty()?"":" · "+offer.blocked),15,0xff575567);
   if(offer.blocked.isEmpty())
    PeerPage.secondary(host.button("暂留这个时段",()->reserve.accept(offer))).setFilterTouchesWhenObscured(true);
  }
 }
}
