// Host-only mechanical test; does not create a Vulkan device or render anything.
#include "SolumLateLightingProbe.h"
#include <fstream>
#include <iterator>
int main(int argc,char** argv) {
    if(argc!=3)return 64;
    std::ifstream input(argv[1],std::ios::binary);
    std::vector<char> bytes((std::istreambuf_iterator<char>(input)),{});
    if(bytes.size()<20 || bytes.size()%4)return 65;
    std::vector<uint32_t> words(bytes.size()/4);
    std::memcpy(words.data(),bytes.data(),bytes.size());
    auto out=filament::backend::lateprobe::invalidate(words.data(),bytes.size());
    std::ofstream output(argv[2],std::ios::binary);
    output.write(reinterpret_cast<char*>(out.data()),out.size()*4);
    return output.good()?0:66;
}
