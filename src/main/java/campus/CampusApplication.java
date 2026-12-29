package campus;



import campus.infra.Live;
import jakarta.servlet.ServletContext;
import jakarta.websocket.server.ServerContainer;
import org.springframework.beans.factory.SmartInitializingSingleton;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.web.servlet.support.SpringBootServletInitializer;
import org.springframework.context.annotation.Bean;
import org.springframework.web.servlet.config.annotation.DefaultServletHandlerConfigurer;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@SpringBootApplication
public class CampusApplication extends SpringBootServletInitializer implements WebMvcConfigurer {
    @Value("${campus.embedded:false}")
    private boolean embedded;
    public static void main(String[] args) {
        SpringApplication.run(CampusApplication.class, args);
    }

    // Embedded Tomcat does not scan the WAR for annotated WebSocket endpoints.
    @Bean
    @ConditionalOnProperty(name = "campus.embedded", havingValue = "true")
    SmartInitializingSingleton embeddedLiveEndpoint(ServletContext context) {
        return () -> {
            var container = (ServerContainer) context.getAttribute(ServerContainer.class.getName());
            if (container == null) throw new IllegalStateException("Missing WebSocket container");
            try {
                container.addEndpoint(Live.class);
            } catch (jakarta.websocket.DeploymentException ex) {
                throw new IllegalStateException("Cannot register /live", ex);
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
