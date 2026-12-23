package campus.config;



import campus.controller.*;
import campus.agent.*;
import campus.security.*;
import campus.model.*;
import campus.service.*;
import org.apache.ibatis.annotations.Mapper;
import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.web.servlet.support.SpringBootServletInitializer;
import org.springframework.web.servlet.config.annotation.DefaultServletHandlerConfigurer;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@SpringBootApplication(scanBasePackages = "campus")
@MapperScan(basePackages = "campus", annotationClass = Mapper.class)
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
