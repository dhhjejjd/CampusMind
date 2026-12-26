package campus.infra;


import jakarta.websocket.*;
import jakarta.websocket.server.ServerEndpoint;
import java.util.concurrent.ConcurrentHashMap;

@ServerEndpoint("/live")
public class Live {
    public static final ConcurrentHashMap<Session,Peer> peers=new ConcurrentHashMap<>();
    static final int MAX_CONNECTIONS = configuredLimit();
    static final int DEFAULT_MAX_CONNECTIONS = 256;
    static final int MIN_MAX_CONNECTIONS = 16;
    static final int HARD_MAX_CONNECTIONS = 4096;

    private static int configuredLimit(){
        return parseLimit(System.getenv().get("CAMPUS_LIVE_MAX_CONNECTIONS"));
    }

    static int parseLimit(String raw){
        if(raw==null||raw.isBlank())return DEFAULT_MAX_CONNECTIONS;
        try{
            int value=Integer.parseInt(raw.trim());
            return value<MIN_MAX_CONNECTIONS||value>HARD_MAX_CONNECTIONS?DEFAULT_MAX_CONNECTIONS:value;
        }catch(NumberFormatException ignored){return DEFAULT_MAX_CONNECTIONS;}
    }

    static boolean register(Session session,int limit){
        synchronized(peers){
            if(peers.size()>=limit)return false;
            peers.put(session,new Peer(session));
            return true;
        }
    }

    @OnOpen public void open(Session session){
        session.getAsyncRemote().setSendTimeout(5000);
        if(!register(session,MAX_CONNECTIONS)){
            try{session.close(new CloseReason(CloseReason.CloseCodes.TRY_AGAIN_LATER,"Live connection limit"));}
            catch(Exception ignored){}
        }
    }
    @OnMessage(maxMessageSize=16) public void heartbeat(Session session,String message){
        Peer peer=peers.get(session);
        if(peer!=null && "ping".equals(message))peer.enqueue(true);
    }
    @OnClose public void close(Session session){synchronized(peers){peers.remove(session);}}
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
