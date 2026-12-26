package campus;

import campus.web.*;
import campus.infra.*;
import campus.event.*;
import campus.venue.*;
import campus.study.*;
import campus.community.*;


import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.web.servlet.support.SpringBootServletInitializer;
import org.springframework.web.servlet.config.annotation.DefaultServletHandlerConfigurer;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@SpringBootApplication
public class CampusApplication extends SpringBootServletInitializer implements WebMvcConfigurer {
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
        config.enable();
    }
}