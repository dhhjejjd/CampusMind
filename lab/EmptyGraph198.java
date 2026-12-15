import java.nio.file.Files;
import java.nio.file.Path;
import org.neo4j.configuration.GraphDatabaseSettings;
import org.neo4j.configuration.connectors.*;
import org.neo4j.configuration.helpers.SocketAddress;
import org.neo4j.dbms.api.DatabaseManagementServiceBuilder;
import org.neo4j.kernel.internal.GraphDatabaseAPI;

/** One empty synthetic DB. Never uses an installed service, configuration, or data directory. */
public final class EmptyGraph198 {
    public static void main(String[] args) throws Exception {
        Path home = Files.createTempDirectory("cm-graph-");
        var management = new DatabaseManagementServiceBuilder(home)
            .setConfig(GraphDatabaseSettings.pagecache_memory, 64L * 1024 * 1024)
            .setConfig(BoltConnector.listen_address, new SocketAddress("127.0.0.1", 0))
            .setConfig(BoltConnector.enabled, true)
            .setConfig(HttpConnector.enabled, false)
            .setConfig(HttpsConnector.enabled, false)
            .build();
        try {
            var db = (GraphDatabaseAPI) management.database("neo4j");
            int port = db.getDependencyResolver().resolveDependency(ConnectorPortRegister.class)
                .getLocalAddress(ConnectorType.BOLT).getPort();
            System.out.println("FIXTURE=" + port);
            System.out.flush();
            System.in.read();
        } finally {
            management.shutdown();
        }
    }
}
