import com.rabbitmq.client.ConnectionFactory;
import java.nio.charset.StandardCharsets;
/** Replay the same refresh event twice against a dedicated teaching broker. */
class Replay {
    public static void main(String[] args) throws Exception {
        var factory=new ConnectionFactory();factory.setHost("127.0.0.1");factory.setPort(15673);
        factory.setUsername("campus");factory.setPassword(System.getenv("CAMPUS_MQ_PASSWORD"));
        try(var connection=factory.newConnection();var ch=connection.createChannel()){
            ch.confirmSelect();
            var body="{\"id\":-1,\"action\":\"qa_snapshot_replay\"}".getBytes(StandardCharsets.UTF_8);
            for(int i=0;i<2;i++){ch.basicPublish("campus.events","",null,body);ch.waitForConfirmsOrDie(2500);Thread.sleep(300);}
        }
    }
}
