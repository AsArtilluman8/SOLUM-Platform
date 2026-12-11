package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Strict import data decoder: RGBA16F or normalized G16 transported as R32F.
 * Never evaluates Python or quantizes masks through Android Bitmap. */
final class SolumVfxHalfFloatTexture {
    private static final Pattern HEADER = Pattern.compile(
        "\\{'descr': '<f2', 'fortran_order': False, 'shape': \\(1, ([0-9]+), ([0-9]+), 4\\)\\}");
    private static final Pattern RED_HEADER = Pattern.compile(
        "\\{'descr': '<f4', 'fortran_order': False, 'shape': \\(1, ([0-9]+), ([0-9]+)\\)\\}");

    static boolean isFloat32Red(byte[] encoded) {
        if(!matches(encoded) || encoded.length<10 || encoded[6]!=1 || encoded[7]!=0)return false;
        int size=(encoded[8]&255)|((encoded[9]&255)<<8);
        return size>0 && size<=4096 && 10+size<=encoded.length
            && RED_HEADER.matcher(new String(encoded,10,size,StandardCharsets.US_ASCII).trim()).matches();
    }

    static ByteBuffer decodeFloat32Red(byte[] encoded,int width,int height) {
        if(!isFloat32Red(encoded) || width<1 || height<1 || width>4096 || height>4096)
            throw new IllegalArgumentException("vfx_red_float_texture_header_invalid");
        int size=(encoded[8]&255)|((encoded[9]&255)<<8),offset=10+size;
        long bytes=(long)width*height*4;
        Matcher header=RED_HEADER.matcher(new String(encoded,10,size,StandardCharsets.US_ASCII).trim());
        if(!header.matches() || !Integer.toString(height).equals(header.group(1))
                || !Integer.toString(width).equals(header.group(2)) || encoded[offset-1]!='\n'
                || bytes>32*1024*1024 || offset+bytes!=encoded.length)
            throw new IllegalArgumentException("vfx_red_float_texture_layout_mismatch");
        ByteBuffer source=ByteBuffer.wrap(encoded).order(ByteOrder.LITTLE_ENDIAN);
        for(int i=offset;i<encoded.length;i+=4) {
            float value=source.getFloat(i);
            if(!Float.isFinite(value) || value<0 || value>1)
                throw new IllegalArgumentException("vfx_red_float_texture_invalid_normalized_value");
        }
        ByteBuffer result=ByteBuffer.allocateDirect((int)bytes).order(ByteOrder.nativeOrder());
        for(int i=offset;i<encoded.length;i+=4)result.putFloat(source.getFloat(i));
        result.flip();return result;
    }

    static boolean matches(byte[] encoded) {
        return encoded != null && encoded.length >= 6 && (encoded[0] & 255) == 147
            && encoded[1] == 'N' && encoded[2] == 'U' && encoded[3] == 'M'
            && encoded[4] == 'P' && encoded[5] == 'Y';
    }

    static ByteBuffer decode(byte[] encoded, int width, int height) {
        if (!matches(encoded) || encoded.length < 10 || encoded[6] != 1 || encoded[7] != 0
                || width < 1 || height < 1 || width > 4096 || height > 4096) {
            throw new IllegalArgumentException("vfx_half_texture_header_invalid");
        }
        int headerSize = (encoded[8] & 255) | ((encoded[9] & 255) << 8);
        int offset = 10 + headerSize;
        long bytes = (long)width * height * 8;
        if (headerSize < 1 || headerSize > 4096 || offset > encoded.length
                || bytes > 32 * 1024 * 1024 || offset + bytes != encoded.length
                || encoded[offset - 1] != '\n') {
            throw new IllegalArgumentException("vfx_half_texture_payload_bounds");
        }
        Matcher header = HEADER.matcher(new String(encoded, 10, headerSize,
            StandardCharsets.US_ASCII).trim());
        if (!header.matches() || !Integer.toString(height).equals(header.group(1))
                || !Integer.toString(width).equals(header.group(2))) {
            throw new IllegalArgumentException("vfx_half_texture_layout_mismatch");
        }
        for (int i = offset; i < encoded.length; i += 2) {
            int bits = (encoded[i] & 255) | ((encoded[i + 1] & 255) << 8);
            if ((bits & 0x7c00) == 0x7c00) {
                throw new IllegalArgumentException("vfx_half_texture_nonfinite");
            }
        }
        // Convert endian order, never convert through bitmap/UNORM8 or change the half values.
        ByteBuffer result = ByteBuffer.allocateDirect((int)bytes).order(ByteOrder.nativeOrder());
        for (int i = offset; i < encoded.length; i += 2) {
            result.putShort((short)((encoded[i] & 255) | ((encoded[i + 1] & 255) << 8)));
        }
        result.flip();
        return result;
    }
}
