import javafx.application.Application;
import javafx.application.Platform;
import javafx.scene.Scene;
import javafx.scene.chart.*;
import javafx.scene.control.*;
import javafx.scene.layout.*;
import javafx.geometry.Insets;
import javafx.stage.Stage;
import com.fasterxml.jackson.databind.*;
import java.net.*;
import java.net.http.*;
import java.time.*;
import java.util.concurrent.*;
import java.awt.image.BufferedImage;
import javax.imageio.ImageIO;
import java.io.File;

/** Classroom projection client. Same public REST snapshot as the web display. */
public final class CampusBoard extends Application {
    final java.net.http.HttpClient http=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build();
    final ObjectMapper mapper=new ObjectMapper();
    final ScheduledExecutorService reader=Executors.newSingleThreadScheduledExecutor();
    final Label status=new Label("正在读取活动数据");
    final BarChart<String,Number> chart=new BarChart<>(new CategoryAxis(),new NumberAxis());
    final String base=System.getProperty("campus.url","http://127.0.0.1:18080");
    @Override public void start(Stage stage){
        Label title=new Label("知行校园 · 活动现场");title.setStyle("-fx-font-size: 32px; -fx-font-weight: bold; -fx-text-fill: #154536;");
        chart.setAnimated(false);chart.getYAxis().setLabel("人数");chart.setTitle("已确认报名与实际入场");
        VBox pane=new VBox(14,title,status,chart);pane.setPadding(new Insets(25));VBox.setVgrow(chart,Priority.ALWAYS);
        pane.setStyle("-fx-background-color: #f2f5ed; -fx-font-family: 'Microsoft YaHei';");
        Scene scene=new Scene(pane,1080,650);stage.setScene(scene);stage.setTitle("知行校园 · JavaFX 展示端");
        if(System.getProperty("campus.capture")!=null)stage.setX(-16000);
        stage.show();
        reader.scheduleWithFixedDelay(()->{
            try{
                var request=HttpRequest.newBuilder(URI.create(base+"/api/state")).timeout(Duration.ofSeconds(5)).GET().build();
                var response=http.send(request,HttpResponse.BodyHandlers.ofString());
                if(response.statusCode()!=200)throw new IllegalStateException("HTTP "+response.statusCode());
                var data=mapper.readTree(response.body());Platform.runLater(()->{
                    var booked=new XYChart.Series<String,Number>();booked.setName("报名");
                    var arrived=new XYChart.Series<String,Number>();arrived.setName("入场");
                    for(var e:data.path("events")){String name=e.path("title").asText()+" #"+e.path("id").asInt();booked.getData().add(new XYChart.Data<>(name,e.path("booked").asInt()));arrived.getData().add(new XYChart.Data<>(name,e.path("arrived").asInt()));}
                    chart.getData().setAll(java.util.List.of(booked,arrived));
                    status.setText("场次 "+data.path("events").size()+"　·　"+data.path("mode").asText()+"　·　更新 "+LocalTime.now().withNano(0)+"　·　每 3 秒刷新");
                    if(System.getProperty("campus.capture")!=null){try{
                        pane.applyCss();pane.layout();var img=scene.snapshot(null);int w=(int)img.getWidth(),h=(int)img.getHeight();var buffer=new BufferedImage(w,h,BufferedImage.TYPE_INT_ARGB);
                        int[] pixels=new int[w*h];img.getPixelReader().getPixels(0,0,w,h,javafx.scene.image.PixelFormat.getIntArgbInstance(),pixels,0,w);buffer.setRGB(0,0,w,h,pixels,0,w);
                        ImageIO.write(buffer,"png",new File(System.getProperty("campus.capture")));System.out.println(status.getText());Platform.exit();
                    }catch(Exception ex){throw new IllegalStateException(ex);}}
                });
            }catch(Exception e){Platform.runLater(()->status.setText("连接中断，保留上次数据并重试 · "+e.getMessage()));}
        },0,3,TimeUnit.SECONDS);
    }
    @Override public void stop(){reader.shutdownNow();}
    public static void main(String[] args){launch(args);}
}
