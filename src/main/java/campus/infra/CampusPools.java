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

import com.baomidou.dynamic.datasource.DynamicRoutingDataSource;
import com.baomidou.dynamic.datasource.provider.DynamicDataSourceProvider;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import javax.sql.DataSource;
import java.util.Map;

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
        config.setDriverClassName(Api.LOCAL?"org.h2.Driver":"com.mysql.cj.jdbc.Driver");
        config.setJdbcUrl(Api.LOCAL ? System.getProperty("campus.jdbc") :
            System.getenv().getOrDefault("CAMPUS_"+host.toUpperCase()+"_JDBC",
                "jdbc:mysql://"+address+"/campus?allowPublicKeyRetrieval=true&connectTimeout=3000"));
        config.setUsername(Api.LOCAL ? "sa" : "app");
        config.setPassword(Api.LOCAL ? "" : Api.setting("CAMPUS_DB_PASSWORD"));
        config.setPoolName("campus-"+host);
        config.setMaximumPoolSize(Integer.getInteger("campus.poolSize",12));
        config.setMinimumIdle(1);
        config.setConnectionTimeout(4000);
        config.setReadOnly(host.equals("replica"));
        return new HikariDataSource(config);
    }
}