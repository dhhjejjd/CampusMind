package campus.infra;

import com.baomidou.dynamic.datasource.DynamicRoutingDataSource;
import com.baomidou.dynamic.datasource.provider.DynamicDataSourceProvider;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import java.util.Map;
import javax.sql.DataSource;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class CampusPools {
    private final org.springframework.beans.factory.ObjectProvider<io.micrometer.core.instrument.MeterRegistry> metrics;
    public CampusPools(org.springframework.beans.factory.ObjectProvider<io.micrometer.core.instrument.MeterRegistry> metrics){this.metrics=metrics;}
    @Bean DynamicDataSourceProvider poolProvider() {
        return () -> Map.of("primary", pool("primary"), "slave", pool("replica"));
    }
    @Bean org.springframework.beans.factory.SmartInitializingSingleton poolMetrics(DataSource ds){
        return () -> ((DynamicRoutingDataSource)ds).getDataSources().values().forEach(source->{if(source instanceof HikariDataSource h && h.getMetricRegistry()==null && h.getMetricsTrackerFactory()==null)h.setMetricsTrackerFactory(new com.zaxxer.hikari.metrics.micrometer.MicrometerMetricsTrackerFactory(metrics.getObject()));});
    }
    private HikariDataSource pool(String host) {
        HikariConfig config = new HikariConfig();
        String address = System.getProperty("campus."+host,host+":3306");
        config.setDriverClassName(RuntimeSettings.LOCAL?"org.h2.Driver":"com.mysql.cj.jdbc.Driver");
        config.setJdbcUrl(RuntimeSettings.LOCAL ? System.getProperty("campus.jdbc") :
            System.getenv().getOrDefault("CAMPUS_"+host.toUpperCase()+"_JDBC",
                "jdbc:mysql://"+address+"/campus?allowPublicKeyRetrieval=true&connectTimeout=3000"));
        config.setUsername(RuntimeSettings.LOCAL ? "sa" : "app");
        config.setPassword(RuntimeSettings.LOCAL ? "" : RuntimeSettings.setting("CAMPUS_DB_PASSWORD"));
        config.setPoolName("campus-"+host);
        config.setMaximumPoolSize(Integer.getInteger("campus.poolSize",12));
        config.setMinimumIdle(1);
        config.setConnectionTimeout(4000);
        config.setReadOnly(host.equals("replica"));
        return new HikariDataSource(config);
    }
}
