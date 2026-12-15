package campus;

import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.web.servlet.support.SpringBootServletInitializer;
import org.springframework.web.servlet.config.annotation.DefaultServletHandlerConfigurer;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@SpringBootApplication
public class CampusApplication extends SpringBootServletInitializer implements WebMvcConfigurer {
    @Override protected SpringApplicationBuilder configure(SpringApplicationBuilder builder) {
        return builder.sources(CampusApplication.class);
    }
    @Override public void configureDefaultServletHandling(DefaultServletHandlerConfigurer config) {
        config.enable();
    }
}