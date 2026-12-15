package app.campusmind.mobile;
import java.nio.ByteBuffer;
import java.util.Arrays;

public class QrTest {
    public static void main(String[] args) {
        int passed=0;
        for (String sample : new String[]{"checkin-demo-123","活动入场 / 现场码 ✦","https://example.invalid/#scan=opaque-demo", "A".repeat(480)}) {
            var m = QrCodec.encode(sample);
            for(int turn=0;turn<4;turn++){
                int w=m.getWidth(),h=m.getHeight(),stride=w+63;
                byte[] padded=new byte[11+stride*h];
                for(int y=0;y<h;y++)for(int x=0;x<w;x++)padded[11+y*stride+x]=(byte)(m.get(x,y)?0:255);
                ByteBuffer frame=ByteBuffer.wrap(padded);
                frame.position(11);
                frame.limit(padded.length-(stride-w));
                if(!sample.equals(QrCodec.decode(frame,w,h,stride))||frame.position()!=11)
                    throw new AssertionError("rotation "+turn+" failed");
                m.rotate90();
                passed++;
            }
        }
        if(QrCodec.decode(ByteBuffer.allocate(512*512),512,512,512)!=null ||
           QrCodec.decode(ByteBuffer.allocate(12),640,480,672)!=null)throw new AssertionError("invalid frame");
        System.out.println("QR encode/decode "+passed+" round trips; four rotations; padded Y planes; blank and truncated frames rejected");
    }
}
