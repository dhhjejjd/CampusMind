package app.campusmind.mobile;

import com.google.zxing.*;
import com.google.zxing.common.BitMatrix;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import com.google.zxing.qrcode.QRCodeWriter;
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel;
import java.nio.ByteBuffer;
import java.util.EnumMap;

/** Pure QR transport. Never follows links or interprets a scan as a command. */
final class QrCodec {
    private QrCodec() {}
    static BitMatrix encode(String data) {
        if (data == null || data.isEmpty() || data.length() > 2048)
            throw new IllegalArgumentException("二维码内容长度无效");
        EnumMap<EncodeHintType,Object> hints = new EnumMap<>(EncodeHintType.class);
        hints.put(EncodeHintType.CHARACTER_SET, "UTF-8");
        hints.put(EncodeHintType.MARGIN, 4);
        hints.put(EncodeHintType.ERROR_CORRECTION, ErrorCorrectionLevel.M);
        try {
            return new QRCodeWriter().encode(data, BarcodeFormat.QR_CODE, 640, 640, hints);
        } catch (WriterException invalid) {
            throw new IllegalArgumentException("无法生成二维码");
        }
    }

    // Camera2 YUV_420_888 has a one-byte Y pixel stride and may pad each row.
    static String decode(ByteBuffer y, int width, int height, int rowStride) {
        if (width < 21 || height < 21 || rowStride < width ||
            (long)(height-1) * rowStride + width > y.remaining()) return null;
        byte[] pixels = new byte[width*height];
        ByteBuffer rows = y.duplicate();
        int start = rows.position();
        for (int i=0; i<height; i++) {
            rows.position(start+i*rowStride);
            rows.get(pixels,i*width,width);
        }
        LuminanceSource input = new PlanarYUVLuminanceSource(pixels,width,height,0,0,width,height,false);
        try {
            BinaryBitmap bitmap=new BinaryBitmap(new HybridBinarizer(input));
            QRCodeReader reader=new QRCodeReader();
            String value;
            try {
                value=reader.decode(bitmap).getText();
            } catch (ReaderException missed) {
                // A straight-on, isolated symbol can defeat finder-pattern detection.
                // Sample the module grid directly. Keep the caller's token checks.
                EnumMap<DecodeHintType,Object> hints=new EnumMap<>(DecodeHintType.class);
                hints.put(DecodeHintType.PURE_BARCODE,Boolean.TRUE);
                value=reader.decode(bitmap,hints).getText();
            }
            return value != null && !value.isEmpty() && value.length()<=2048 ? value : null;
        } catch (ReaderException invalid) {
            return null;
        }
    }
}
