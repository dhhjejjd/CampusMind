package campus.config;

import java.util.Arrays;
import org.apache.ibatis.annotations.Mapper;
import org.junit.jupiter.api.Test;
import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.autoconfigure.SpringBootApplication;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class CampusApplicationTest {
    @Test
    void scansEveryProductionResponsibilityPackage() {
        var annotation = CampusApplication.class.getAnnotation(SpringBootApplication.class);
        assertTrue(Arrays.asList(annotation.scanBasePackages()).contains("campus"));
    }

    @Test
    void scansMovedMyBatisMappersAcrossCampus() {
        var annotation = CampusApplication.class.getAnnotation(MapperScan.class);
        assertTrue(Arrays.asList(annotation.basePackages()).contains("campus"));
        assertEquals(Mapper.class, annotation.annotationClass());
    }
}
