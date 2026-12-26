package campus.infra;

import campus.*;
import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;
import static campus.Api.*;
import static campus.Workflow.*;

import jakarta.websocket.*;
import jakarta.websocket.server.ServerEndpoint;
import java.util.concurrent.ConcurrentHashMap;

@ServerEndpoint("/live")
public class Live {
    public static final ConcurrentHashMap<Session,Peer> peers=new ConcurrentHashMap<>();

    @OnOpen public void open(Session session){
        session.getAsyncRemote().setSendTimeout(5000);
        peers.put(session,new Peer(session));
    }
    @OnMessage(maxMessageSize=16) public void heartbeat(Session session,String message){
        Peer peer=peers.get(session);
        if(peer!=null && "ping".equals(message))peer.enqueue(true);
    }
    @OnClose public void close(Session session){peers.remove(session);}
    @OnError public void failed(Session session,Throwable cause){
        Peer peer=peers.get(session);
        if(peer!=null)peer.disconnect();
    }
    public static void changed(){peers.values().forEach(peer->peer.enqueue(false));}

    // One in-flight frame per peer. A burst of commits needs only one further snapshot.
    public static final class Peer {
        private final Session session;
        private boolean sending,refresh,pong;
        Peer(Session session){this.session=session;}
        synchronized void enqueue(boolean heartbeat){
            if(heartbeat)pong=true;
            else refresh=true;
            drain();
        }
        private void drain(){
            if(sending||(!pong&&!refresh)||peers.get(session)!=this)return;
            String text=pong?"pong":"refresh";
            if(pong)pong=false;
            else refresh=false;
            sending=true;
            try{session.getAsyncRemote().sendText(text,this::sent);}
            catch(RuntimeException ex){disconnect();}
        }
        private synchronized void sent(SendResult result){
            sending=false;
            if(result.isOK())drain();
            else disconnect();
        }
        void disconnect(){
            if(!peers.remove(session,this))return;
            try{session.close(new CloseReason(CloseReason.CloseCodes.UNEXPECTED_CONDITION,"Reconnect"));}
            catch(Exception ignored){}
        }
    }
}
