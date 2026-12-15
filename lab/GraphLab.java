import java.nio.file.Path;
import org.neo4j.dbms.api.DatabaseManagementServiceBuilder;
class GraphLab {
    public static void main(String[] args) throws Exception {
        var db=new DatabaseManagementServiceBuilder(Path.of(args[0]))
            .loadPropertiesFromFile(Path.of(args[1])).build();
        Runtime.getRuntime().addShutdownHook(new Thread(db::shutdown));
        System.out.println("Graph laboratory ready");
        Thread.currentThread().join();
    }
}
