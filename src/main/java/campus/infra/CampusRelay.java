package campus.infra;

import com.rabbitmq.client.Channel;
import com.rabbitmq.client.ConnectionFactory;
import java.net.InetSocketAddress;
import java.util.*;
import java.util.concurrent.*;
import net.spy.memcached.MemcachedClient;
import org.neo4j.driver.AuthTokens;
import org.neo4j.driver.GraphDatabase;
import static campus.infra.HttpSupport.json;
import static campus.infra.Jdbc.change;
import static campus.infra.Jdbc.query;
import static campus.infra.Jdbc.rows;
import static campus.infra.RuntimeSettings.LOCAL;
import static campus.infra.RuntimeSettings.log;
import static campus.infra.RuntimeSettings.setting;

@org.springframework.stereotype.Service
@org.springframework.context.annotation.Lazy(false)
public class CampusRelay {
  public final EventCache hot;
  private final Jdbc database;
  private final RelayTasks tasks;
  private final org.springframework.beans.factory.ObjectProvider<org.redisson.api.RedissonClient> redis;
  public CampusRelay(Jdbc database, EventCache hot, RelayTasks tasks, org.springframework.beans.factory.ObjectProvider<org.redisson.api.RedissonClient> redis){
    this.database=database;
    this.tasks=tasks;
    this.hot=hot;
    this.redis=redis;
  }
  public final ScheduledExecutorService worker=Executors.newScheduledThreadPool(3);
  public MemcachedClient cache;
  public com.rabbitmq.client.Connection broker;
  Channel publish,subscription;
  public volatile boolean subscribed;
  public org.neo4j.driver.Driver graph;

  public void refreshDetail(int id){
    hot.invalidate(id);
    if(cache==null)return;
    // Read version and payload in one statement after commit. A delayed writer
    // can only populate the immutable key belonging to its observed revision.
    try(var c=database.open("primary")){
      var list=rows(c,"SELECT revision,title,place FROM events WHERE id=? AND phase='live'",id);
      if(list.isEmpty())return;
      var detail=list.get(0);Object revision=detail.remove("revision");
      var stored=cache.set("event:"+id+":"+revision,270+ThreadLocalRandom.current().nextInt(61),json.writeValueAsString(list));
      if(!stored.get(350,TimeUnit.MILLISECONDS))log.warn("cache update rejected event={}",id);
    }catch(InterruptedException ex){Thread.currentThread().interrupt();}
    catch(Exception ex){log.warn("cache refresh deferred event={}",id);}
  }
  private static boolean serviceEnabled(String envName){
    return !"false".equalsIgnoreCase(Objects.toString(System.getenv(envName),"true").trim());
  }
  @jakarta.annotation.PostConstruct public void init(){
    boolean mqEnabled=!LOCAL && serviceEnabled("CAMPUS_MQ_ENABLED");
    boolean cacheEnabled=!LOCAL && serviceEnabled("CAMPUS_CACHE_ENABLED");
    boolean graphEnabled=!LOCAL && serviceEnabled("CAMPUS_GRAPH_ENABLED");
    try {
      Class.forName(LOCAL?"org.h2.Driver":"com.mysql.cj.jdbc.Driver");
      if(cacheEnabled)cache=new MemcachedClient(new InetSocketAddress(System.getProperty("campus.cache","cache"),Integer.getInteger("campus.cachePort",11211)));
      if(graphEnabled)graph=GraphDatabase.driver(System.getProperty("campus.graph","bolt://graph:7687"),Boolean.getBoolean("campus.graphLab")?AuthTokens.none():AuthTokens.basic("neo4j",setting("CAMPUS_GRAPH_PASSWORD")));
    }catch(Exception e){throw new IllegalStateException(e);}
    if(LOCAL)try(var c=database.open("primary")){tasks.initializeAlerts(c);}catch(Exception e){log.warn("alert schema unavailable");}
    worker.scheduleWithFixedDelay(tasks::dispatchAlerts,10,60,TimeUnit.SECONDS);
    worker.scheduleWithFixedDelay(this::sweep,1,1,TimeUnit.SECONDS);
    if(!mqEnabled)worker.scheduleWithFixedDelay(this::localChanges,0,400,TimeUnit.MILLISECONDS);
    else{worker.scheduleWithFixedDelay(this::relay,0,1,TimeUnit.SECONDS);if(graphEnabled)worker.scheduleWithFixedDelay(this::forgetClosed,2,10,TimeUnit.SECONDS);}
  }
  // H2 previews share committed outbox rows, never the production AMQP delivery flag.
  // Counting rows also catches lower IDs that commit after a higher ID.
  private record Snapshot(long count,long max,long total){}
  private Snapshot observed;
  public void localChanges(){
    if(Live.peers.isEmpty()){observed=null;return;}
    try(var c=database.open("primary");var p=query(c,"SELECT COUNT(*),MAX(id),SUM(id) FROM outbox");var r=p.executeQuery()){
      if(r.next()){
        var next=new Snapshot(r.getLong(1),r.getLong(2),r.getLong(3));
        if(!next.equals(observed)){
          observed=next;
          Live.changed();
        }
      }
    }catch(Exception ex){log.warn("Local outbox observation deferred",ex);}
  }
  public void sweep(){
    try(var c=database.open("primary")){
      c.setAutoCommit(false);
      for(var row:rows(c,"SELECT DISTINCT event_id FROM tickets WHERE state='offered' AND expires<=?",Values.now())){
        int id=((Number)row.get("event_id")).intValue();
        var lock=LOCAL?null:redis.getObject().getLock("campus:booking:"+id);
        if(lock!=null&&!lock.tryLock())continue;
        try{
          tasks.expireOffers(c,id);
          c.commit();

        }catch(Exception failure){
          c.rollback();
          throw failure;
        }finally{
          if(lock!=null&&lock.isHeldByCurrentThread())lock.unlock();
        }
      }
    }catch(Exception e){log.warn("offer expiry retry {}",e.toString());}
  }
  public static long retryCount(com.rabbitmq.client.AMQP.BasicProperties properties,String queue){
    if(properties.getHeaders()==null || !(properties.getHeaders().get("x-death") instanceof List<?> history))return 0;
    for(Object item:history)if(item instanceof Map<?,?> record && queue.equals(String.valueOf(record.get("queue"))) && record.get("count") instanceof Number count)return count.longValue();
    return 0;
  }
  public static void publishPending(java.sql.Connection c,Channel publish)throws Exception{
    if(c.getAutoCommit())throw new IllegalStateException("Outbox transaction required");
        for(var row:rows(c,"SELECT id,event_id,action FROM outbox WHERE sent=0 ORDER BY id LIMIT 25 FOR UPDATE SKIP LOCKED")){
          publish.basicPublish("campus.events","",new com.rabbitmq.client.AMQP.BasicProperties.Builder().deliveryMode(2).messageId(row.get("id").toString()).build(),json.writeValueAsBytes(row));
          publish.waitForConfirmsOrDie(3000);
          change(c,"UPDATE outbox SET sent=1 WHERE id=?",row.get("id"));
        }
  }
  public void relay(){
    try{
      if(broker==null || !broker.isOpen() || publish==null || !publish.isOpen() || subscription==null || !subscription.isOpen() || !subscribed){
        if(broker!=null && broker.isOpen())broker.close();
        var factory=new ConnectionFactory();factory.setHost(System.getProperty("campus.mq","mq"));factory.setPort(Integer.getInteger("campus.mqPort",5672));factory.setConnectionTimeout(2000);factory.setUsername("campus");factory.setPassword(setting("CAMPUS_MQ_PASSWORD"));
        factory.setAutomaticRecoveryEnabled(false);
        broker=factory.newConnection();publish=broker.createChannel();publish.exchangeDeclare("campus.events","fanout",true);publish.confirmSelect();
        subscription=broker.createChannel();String queue="campus.screen."+System.getProperty("campus.node",System.getenv().getOrDefault("HOSTNAME","tomcat"));
        // A node owns one queue; declare and bind again after a broker or consumer restart.
        queue+=".v2";
        String dead=queue+".dead";
        subscription.exchangeDeclare("campus.dead","direct",true);
        subscription.queueDeclare(dead,true,false,false,null);
        subscription.queueBind(dead,"campus.dead",dead);
        String retry=queue+".retry";
        subscription.exchangeDeclare("campus.retry","direct",true);
        subscription.queueDeclare(retry,true,false,false,Map.of("x-queue-type","quorum","x-message-ttl",5000,"x-dead-letter-exchange","","x-dead-letter-routing-key",queue));
        subscription.queueBind(retry,"campus.retry",retry);
        subscription.queueDeclare(queue,true,false,false,Map.of("x-queue-type","quorum","x-delivery-limit",5,"x-dead-letter-exchange","campus.retry","x-dead-letter-routing-key",retry));
        subscription.confirmSelect();
        subscription.queueBind(queue,"campus.events","");
        subscription.basicQos(1);
        final Channel consumer=subscription;
        final String subscriber=queue;
        subscribed=true;
        try{consumer.basicConsume(queue,false,(tag,msg)->{
          long delivery=msg.getEnvelope().getDeliveryTag();
          String messageId=msg.getProperties().getMessageId();
          if(messageId==null || retryCount(msg.getProperties(),subscriber)>=5){
            try{
              consumer.basicPublish("campus.dead",dead,msg.getProperties(),msg.getBody());
              consumer.waitForConfirmsOrDie(3000);consumer.basicAck(delivery,false);
            }catch(Exception ex){subscribed=false;}
            return;
          }
          try(var c=database.open("primary")){
            c.setAutoCommit(false);
            boolean firstDelivery;
            try(var p=query(c,"INSERT IGNORE INTO campus_consumed(subscriber,message_id) VALUES(?,?)",subscriber,messageId)){
              firstDelivery=p.executeUpdate()==1;
            }
            c.commit();
            if(firstDelivery){Live.changed();hot.delivered();}
            consumer.basicAck(delivery,false);
          }catch(Exception e){consumer.basicNack(delivery,false,false);}
        },tag->subscribed=false);}
        catch(Exception ex){subscribed=false;throw ex;}
        log.info("screen subscription ready {}",queue);
      }
      try(var c=database.open("primary")){
        c.setAutoCommit(false);
        try{publishPending(c,publish);}
        catch(Exception failure){c.rollback();throw failure;}
        c.commit();
      }
    }catch(Exception e){subscribed=false;log.warn("Event relay retry: {}",e.toString());}
  }
  @jakarta.annotation.PreDestroy public void destroy(){worker.shutdownNow();try{if(broker!=null)broker.close();}catch(Exception ignored){}if(cache!=null)cache.shutdown();if(graph!=null)graph.close();}
  public void forgetClosed(){
    if(graph==null)return;
    try(var c=database.open("primary")){c.setAutoCommit(false);
      var pending=rows(c,"SELECT uid FROM graph_forget LIMIT 20 FOR UPDATE SKIP LOCKED");
      if(!pending.isEmpty())try(var g=graph.session()){
        for(var row:pending){g.run("MATCH (s:Student {id:$uid}) DETACH DELETE s",Map.of("uid",row.get("uid"))).consume();change(c,"DELETE FROM graph_forget WHERE uid=?",row.get("uid"));}
      }c.commit();
    }catch(Exception ex){log.warn("graph privacy cleanup will retry");}
  }
  public void syncGraph()throws Exception{
    try(var c=database.open("primary");var session=graph.session()){
      syncGraph(c,session,tasks::retiredVenue);
    }
  }
  public static void syncGraph(java.sql.Connection c,org.neo4j.driver.Session session,java.util.function.Predicate<String> retired)throws Exception{
      c.setAutoCommit(false);
      Jdbc.scheduleLock(c);var activities=rows(c,"SELECT e.id,e.title,v.name place FROM events e JOIN campus_venues v ON v.name=e.place WHERE e.phase='live'");activities.removeIf(a -> retired.test((String)a.get("place")));var joined=rows(c,"SELECT student,event_id FROM tickets JOIN events ON events.id=tickets.event_id WHERE phase='live' AND state IN ('booked','in') AND EXISTS(SELECT 1 FROM identities i WHERE i.uid=tickets.student AND i.status='active' AND i.personalized=1)");
      session.executeWrite(tx->{tx.run("MATCH (:Student)-[r:JOINED]->(:Activity) DELETE r").consume();
        tx.run("UNWIND $items AS x MERGE (a:Activity {id:x.id}) SET a.title=x.title,a.place=x.place,a.campusManaged=true",Map.of("items",activities)).consume();
        tx.run("MATCH (a:Activity {campusManaged:true}) WHERE NOT a.id IN $live DETACH DELETE a",Map.of("live",activities.stream().map(a->a.get("id")).toList())).consume();
        tx.run("UNWIND $items AS x MATCH (a:Activity {id:x.event_id,campusManaged:true}) MERGE (s:Student {id:x.student}) MERGE (s)-[:JOINED]->(a)",Map.of("items",joined)).consume();return true;});c.commit();
  }
}
