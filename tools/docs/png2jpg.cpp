// png2jpg <quality> <in.png> <out.jpg> [max width] — small PNG->JPEG converter (libpng + turbojpeg) for embedding frames in HTML.
#include <png.h>
#include <turbojpeg.h>
#include <cstdio>
#include <cstdlib>
#include <vector>
int main(int argc, char** argv) {
    if (argc < 4) return 2;
    png_image im{}; im.version = PNG_IMAGE_VERSION;
    if (!png_image_begin_read_from_file(&im, argv[2])) return 3;
    im.format = PNG_FORMAT_RGB; std::vector<unsigned char> b(PNG_IMAGE_SIZE(im));
    if (!png_image_finish_read(&im, nullptr, b.data(), 0, nullptr)) return 3;
    int w = int(im.width), h = int(im.height);
    const int maxW = argc > 4 ? std::atoi(argv[4]) : 0;
    if (maxW > 0 && w > maxW) {   // box downscale by an integer factor
        const int f = (w + maxW - 1) / maxW, nw = w / f, nh = h / f; std::vector<unsigned char> d(size_t(nw) * nh * 3);
        for (int y = 0; y < nh; ++y) for (int x = 0; x < nw; ++x) for (int c = 0; c < 3; ++c) {
            int s = 0; for (int j = 0; j < f; ++j) for (int i = 0; i < f; ++i) s += b[(size_t(y * f + j) * w + size_t(x * f + i)) * 3 + c];
            d[(size_t(y) * nw + x) * 3 + c] = (unsigned char)(s / (f * f)); }
        b.swap(d); w = nw; h = nh;
    }
    tjhandle t = tjInitCompress(); unsigned char* out = nullptr; unsigned long size = 0;
    if (tjCompress2(t, b.data(), w, 0, h, TJPF_RGB, &out, &size, TJSAMP_420, std::atoi(argv[1]), TJFLAG_ACCURATEDCT) != 0) return 4;
    FILE* f = std::fopen(argv[3], "wb"); std::fwrite(out, 1, size, f); std::fclose(f); tjFree(out); tjDestroy(t);
    return 0;
}
