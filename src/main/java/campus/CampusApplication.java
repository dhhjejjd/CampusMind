package campus;

import campus.infra.Live;
import jakarta.servlet.ServletContextEvent;
import jakarta.servlet.ServletContextListener;
import jakarta.websocket.DeploymentException;
import jakarta.websocket.server.ServerContainer;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.web.servlet.ServletListenerRegistrationBean;
import org.springframework.context.annotation.Bean;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.web.servlet.support.SpringBootServletInitializer;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.servlet.config.annotation.DefaultServletHandlerConfigurer;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@SpringBootApplication
public class CampusApplication extends SpringBootServletInitializer implements WebMvcConfigurer {
    @Value("${campus.embedded:false}")
    private boolean embedded;
    public static void main(String[] args) {
        SpringApplication.run(CampusApplication.class, args);
    }

    // The standalone WAR discovers @ServerEndpoint automatically. Boot's embedded
    // container initializes WebSockets but does not scan the application classes.
    @Bean
    @ConditionalOnProperty(name = "campus.embedded", havingValue = "true")
    ServletListenerRegistrationBean<ServletContextListener> liveEndpoint() {
        return new ServletListenerRegistrationBean<>(new ServletContextListener() {
            @Override public void contextInitialized(ServletContextEvent event) {
                Object container = event.getServletContext().getAttribute(ServerContainer.class.getName());
                if (!(container instanceof ServerContainer sockets)) {
                    throw new IllegalStateException("WebSocket container unavailable");
                }
                try {
                    sockets.addEndpoint(Live.class);
                } catch (DeploymentException failure) {
                    throw new IllegalStateException("Cannot register live notifications", failure);
                }
            }
        });
    }

    @Bean
    org.springframework.beans.factory.SmartInitializingSingleton demoAccountBootstrap(javax.sql.DataSource ds) {
        return () -> {
            String flag = System.getenv("CAMPUS_DEMO_INIT");
            if (!"true".equalsIgnoreCase(flag) && !"1".equals(flag)) return;
            try (var c = ds.getConnection()) {
                int count = campus.access.Accounts.bootstrapDemoAccounts(
                    c, System.getenv("CAMPUS_DEMO_PASSCODE"), campus.access.Accounts.all);
                campus.infra.RuntimeSettings.log.info("Demo accounts verified (seeded={})", count);
            } catch (Exception failure) {
                throw new IllegalStateException("Cannot initialize demo accounts", failure);
            }
        };
    }

    // External Tomcat may otherwise parse a form before Spring's filters run.
    @Override public void onStartup(jakarta.servlet.ServletContext context)
            throws jakarta.servlet.ServletException {
        context.setRequestCharacterEncoding("UTF-8");
        context.setResponseCharacterEncoding("UTF-8");
        super.onStartup(context);
    }

    @Override protected SpringApplicationBuilder configure(SpringApplicationBuilder builder) {
        return builder.sources(CampusApplication.class);
    }
    @Override public void configureDefaultServletHandling(DefaultServletHandlerConfigurer config) {
        if (!embedded) config.enable();
    }
}
