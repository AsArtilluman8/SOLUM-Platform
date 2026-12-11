// Isolated host PROBE adapter to the already vendored Apache-2.0 Basis Universal codec.
// No renderer / scene / asset names. input=raw RGBA8; output=ASTC4x4 blocks + decoded UASTC.
#include "basisu_uastc_enc.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <vector>

int main(int argc, char** argv) {
    if (argc != 7) return 64; // width height srgb input.rgba output.blocks decoded.rgba
    const int w = std::atoi(argv[1]), h = std::atoi(argv[2]);
    const bool srgb = std::atoi(argv[3]) != 0;
    if (w < 1 || h < 1 || w > 4096 || h > 4096) return 65;
    std::ifstream in(argv[4], std::ios::binary);
    std::vector<unsigned char> pixels((std::istreambuf_iterator<char>(in)), {});
    if (pixels.size() != size_t(w) * h * 4) return 66;
    basisu::basisu_encoder_init(false, false);
    std::vector<unsigned char> blocks(size_t((w+3)/4) * ((h+3)/4) * 16);
    std::vector<unsigned char> decoded(pixels.size());
    size_t offset = 0;
    for (int by = 0; by < h; by += 4) for (int bx = 0; bx < w; bx += 4) {
        unsigned char input[64];
        for (int y=0; y<4; ++y) for (int x=0; x<4; ++x)
            for (int c=0; c<4; ++c)
                input[(y*4+x)*4+c] = pixels[(std::min(by+y,h-1)*w
                    + std::min(bx+x,w-1))*4+c];
        basist::uastc_block block;
        // High practical quality, no RDO, no small-file/quality tradeoff.
        // Our consumer is ASTC, not BC7; do not optimize the default BC7 transcode compromise.
        basisu::encode_uastc(input, block, basisu::cPackUASTCLevelSlower
            | basisu::cPackUASTCFavorUASTCError);
        if (!basist::transcode_uastc_to_astc(block, blocks.data()+offset)) return 67;
        basist::color32 rgba[16];
        if (!basist::unpack_uastc(block, rgba, srgb)) return 68;
        for (int y=0; y<4 && by+y<h; ++y) for (int x=0; x<4 && bx+x<w; ++x)
            for (int c=0; c<4; ++c) decoded[((by+y)*w+bx+x)*4+c] = rgba[y*4+x][c];
        offset += 16;
    }
    std::ofstream out(argv[5], std::ios::binary), dec(argv[6], std::ios::binary);
    out.write(reinterpret_cast<const char*>(blocks.data()), blocks.size());
    dec.write(reinterpret_cast<const char*>(decoded.data()), decoded.size());
    if (!out || !dec) return 69;
    std::printf("ASTC4X4_ENCODED width=%d height=%d bytes=%zu decoder=UASTC_REFERENCE\n",
        w,h,blocks.size());
    return 0;
}
