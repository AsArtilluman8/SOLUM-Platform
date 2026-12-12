// Minimal process-isolated adapter for a separately supplied open-source ooz checkout.
// It intentionally contains no ooz implementation.  scripts/build_ooz.sh fetches ooz outside
// git and links it with this file (or set UEASSET_OODLE_HELPER to another executable);
// ueassettool still verifies exact raw size and the serialized 256-bit FCompressedBuffer
// content identity before accepting any output.
//
// The build passes -Dmain=ooz_upstream_main to every unit so upstream kraken.cpp's own CLI
// main does not clash; undo it here so this adapter provides the real entry point.
#undef main
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <vector>

using byte = std::uint8_t;
int Kraken_Decompress(const byte* source, std::size_t source_size,
                      byte* destination, std::size_t destination_size);

static bool read_all(const char* path, std::vector<byte>* output) {
    std::FILE* file = std::fopen(path, "rb");
    if (!file) return false;
    if (std::fseek(file, 0, SEEK_END) != 0) { std::fclose(file); return false; }
    long size = std::ftell(file);
    if (size < 0 || std::fseek(file, 0, SEEK_SET) != 0) {
        std::fclose(file); return false;
    }
    output->resize(static_cast<std::size_t>(size));
    bool ok = output->empty()
        || std::fread(output->data(), 1, output->size(), file) == output->size();
    std::fclose(file);
    return ok;
}

int main(int argc, char** argv) {
    if (argc != 4) {
        std::fprintf(stderr, "usage: ooz-helper INPUT OUTPUT EXPECTED_SIZE\n");
        return 2;
    }
    errno = 0;
    char* tail = nullptr;
    unsigned long long requested = std::strtoull(argv[3], &tail, 10);
    if (errno || tail == argv[3] || *tail || requested == 0
            || requested > static_cast<unsigned long long>(
                std::numeric_limits<std::size_t>::max() - 64)) {
        std::fprintf(stderr, "invalid expected size\n");
        return 3;
    }
    std::vector<byte> input;
    if (!read_all(argv[1], &input) || input.empty()) {
        std::fprintf(stderr, "input read failed\n");
        return 4;
    }
    std::size_t expected = static_cast<std::size_t>(requested);
    // The upstream decoder deliberately performs bounded wide stores near the end.
    std::vector<byte> output(expected + 64, 0);
    int actual = Kraken_Decompress(input.data(), input.size(), output.data(), expected);
    if (actual < 0 || static_cast<std::size_t>(actual) != expected) {
        std::fprintf(stderr, "decode size mismatch: actual=%d expected=%zu\n", actual, expected);
        return 5;
    }
    std::FILE* target = std::fopen(argv[2], "wb");
    if (!target) return 6;
    bool written = std::fwrite(output.data(), 1, expected, target) == expected;
    bool closed = std::fclose(target) == 0;
    return written && closed ? 0 : 7;
}
