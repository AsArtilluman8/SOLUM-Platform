// Offline adapter for the pinned Filament toolchain's existing decoders.
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>
#include "meshoptimizer.h"
#include "basisu_transcoder.h"

int main(int argc, char** argv) {
    if (argc < 4) return 2;
    std::ifstream input(argv[2], std::ios::binary);
    std::vector<uint8_t> data((std::istreambuf_iterator<char>(input)), {});
    if (data.empty() || data.size() > 4u*1024*1024) return 3;
    std::vector<uint8_t> output;
    std::string mode(argv[1]);
    if (mode == "KTX2" && argc == 4) {
        basist::basisu_transcoder_init();
        basist::ktx2_transcoder decoder;
        if (!decoder.init(data.data(), data.size()) || !decoder.start_transcoding()) return 4;
        unsigned w = decoder.get_width(), h = decoder.get_height();
        if (!w || !h || w>2048 || h>2048 || decoder.get_faces()!=1 || decoder.get_layers()>1) return 5;
        output.resize(w*h*4);
        if (!decoder.transcode_image_level(0,0,0,output.data(),w*h,basist::transcoder_texture_format::cTFRGBA32))
            return 6;
    } else if (argc == 6 && (mode == "ATTRIBUTES" || mode == "TRIANGLES")) {
        size_t count = std::stoul(argv[4]), stride = std::stoul(argv[5]);
        if (!count || count > 350000 || !stride || stride>64 || count*stride>8*1024*1024) return 7;
        if (mode=="TRIANGLES" && (count%3 || (stride!=2 && stride!=4))) return 8;
        output.resize(count*stride);
        int result = mode=="ATTRIBUTES" ?
            meshopt_decodeVertexBuffer(output.data(),count,stride,data.data(),data.size()) :
            meshopt_decodeIndexBuffer(output.data(),count,stride,data.data(),data.size());
        if (result) return 9;
    } else return 2;
    std::ofstream dest(argv[3],std::ios::binary);
    dest.write(reinterpret_cast<const char*>(output.data()),output.size());
    return dest.good()?0:11;
}
