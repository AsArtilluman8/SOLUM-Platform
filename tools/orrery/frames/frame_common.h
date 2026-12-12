// Shared helpers for the CPU reference-frame tools (PNG/NPY loading, tone mapping, PNG writing, controller setup).
#pragma once
#include "glsl.h"
#include "../env_harness.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <fstream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>
#if __has_include(<png.h>)
#include <png.h>
#define SOLUM_FRAMES_LIBPNG 1
#else
#define SOLUM_FRAMES_LIBPNG 0
#endif

namespace frames {
#if !SOLUM_FRAMES_LIBPNG
// No libpng on the host (server checks): minimal dependency-free PNG writer, 8-bit RGB, deflate "stored" blocks.
inline void writePngRgb8(const std::string& path, int W, int H, const std::vector<uint8_t>& rgb) {
    static uint32_t crcTable[256]; static bool init = false;
    if (!init) { for (uint32_t n = 0; n < 256; ++n) { uint32_t c = n; for (int k = 0; k < 8; ++k) c = c & 1 ? 0xEDB88320u ^ (c >> 1) : c >> 1; crcTable[n] = c; } init = true; }
    auto be32 = [](std::vector<uint8_t>& v, uint32_t x) { v.push_back(uint8_t(x >> 24)); v.push_back(uint8_t(x >> 16)); v.push_back(uint8_t(x >> 8)); v.push_back(uint8_t(x)); };
    std::vector<uint8_t> raw; raw.reserve(size_t(H) * (size_t(W) * 3 + 1));
    for (int y = 0; y < H; ++y) { raw.push_back(0); raw.insert(raw.end(), rgb.begin() + size_t(y) * W * 3, rgb.begin() + size_t(y + 1) * W * 3); }
    std::vector<uint8_t> z = {0x78, 0x01};
    uint32_t a = 1, b = 0;
    for (uint8_t v : raw) { a = (a + v) % 65521u; b = (b + a) % 65521u; }
    for (size_t off = 0; off < raw.size() || off == 0; ) {
        const size_t n = std::min<size_t>(65535, raw.size() - off);
        z.push_back(off + n >= raw.size() ? 1 : 0);
        z.push_back(uint8_t(n)); z.push_back(uint8_t(n >> 8)); z.push_back(uint8_t(~n)); z.push_back(uint8_t((~n) >> 8));
        z.insert(z.end(), raw.begin() + off, raw.begin() + off + n);
        off += n; if (n == 0) break;
    }
    be32(z, (b << 16) | a);
    std::vector<uint8_t> out = {0x89, 'P', 'N', 'G', '\r', '\n', 0x1a, '\n'};
    auto chunk = [&](const char* type, const std::vector<uint8_t>& data) {
        be32(out, uint32_t(data.size()));
        const size_t start = out.size();
        out.insert(out.end(), type, type + 4); out.insert(out.end(), data.begin(), data.end());
        uint32_t c = 0xFFFFFFFFu; for (size_t i = start; i < out.size(); ++i) c = crcTable[(c ^ out[i]) & 255] ^ (c >> 8);
        be32(out, c ^ 0xFFFFFFFFu);
    };
    std::vector<uint8_t> ihdr; be32(ihdr, uint32_t(W)); be32(ihdr, uint32_t(H));
    ihdr.insert(ihdr.end(), {8, 2, 0, 0, 0});
    chunk("IHDR", ihdr); chunk("IDAT", z); chunk("IEND", {});
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (!f || std::fwrite(out.data(), 1, out.size(), f) != out.size()) { if (f) std::fclose(f); throw std::runtime_error("png write failed: " + path); }
    std::fclose(f);
}
#endif
inline std::unique_ptr<glsl::Texture2D> loadPng(const std::string& path, bool srgb, bool repeat) {
#if !SOLUM_FRAMES_LIBPNG
    (void)srgb; (void)repeat;
    throw std::runtime_error("loadPng needs libpng (libpng-dev): " + path);
#else
    png_image img{}; img.version = PNG_IMAGE_VERSION;
    if (!png_image_begin_read_from_file(&img, path.c_str())) throw std::runtime_error("png read failed: " + path);
    img.format = PNG_FORMAT_RGBA;
    std::vector<uint8_t> buf(PNG_IMAGE_SIZE(img));
    if (!png_image_finish_read(&img, nullptr, buf.data(), 0, nullptr)) throw std::runtime_error("png decode failed: " + path);
    auto t = std::make_unique<glsl::Texture2D>();
    t->w = int(img.width); t->h = int(img.height); t->repeat = repeat; t->px.resize(size_t(t->w) * size_t(t->h));
    auto lin = [&](uint8_t v) { float c = v / 255.0f; return srgb ? (c <= 0.04045f ? c / 12.92f : std::pow((c + 0.055f) / 1.055f, 2.4f)) : c; };
    for (size_t i = 0; i < t->px.size(); ++i) t->px[i] = glsl::vec4(lin(buf[i * 4]), lin(buf[i * 4 + 1]), lin(buf[i * 4 + 2]), buf[i * 4 + 3] / 255.0f);
    return t;
#endif
}
// uint8 .npy (D,H,W,C), C-order; channelMap picks the GPU channels (missing -> 0, alpha missing -> 1)
inline std::unique_ptr<glsl::Texture3D> loadNpyVolume(const std::string& path, std::vector<int> channelMap) {
    std::ifstream f(path, std::ios::binary); if (!f) throw std::runtime_error("npy open failed: " + path);
    char magic[8]; f.read(magic, 8); uint16_t hl = 0; f.read(reinterpret_cast<char*>(&hl), 2);
    std::string header(hl, ' '); f.read(header.data(), hl);
    int d = 0, h = 0, w = 0, c = 0;
    if (std::sscanf(header.c_str() + header.find("(") , "(%d, %d, %d, %d)", &d, &h, &w, &c) != 4) throw std::runtime_error("npy shape: " + header);
    std::vector<uint8_t> raw(size_t(d) * h * w * c); f.read(reinterpret_cast<char*>(raw.data()), std::streamsize(raw.size()));
    auto t = std::make_unique<glsl::Texture3D>(); t->w = w; t->h = h; t->d = d; t->px.resize(size_t(d) * h * w);
    for (size_t i = 0; i < t->px.size(); ++i) {
        float v[4] = {0, 0, 0, 1};
        for (size_t k = 0; k < channelMap.size() && k < 4; ++k) v[k] = raw[i * c + size_t(channelMap[k])] / 255.0f;
        t->px[i] = glsl::vec4(v[0], v[1], v[2], v[3]);
    }
    return t;
}
inline glsl::vec3 tonemapAces(glsl::vec3 c) {
    const float a[9] = {0.59719f, 0.35458f, 0.04823f, 0.07600f, 0.90834f, 0.01566f, 0.02840f, 0.13383f, 0.83777f};
    const float b[9] = {1.60475f, -0.53108f, -0.07367f, -0.10208f, 1.10813f, -0.00605f, -0.00327f, -0.07276f, 1.07602f};
    glsl::vec3 v(a[0] * c.x + a[1] * c.y + a[2] * c.z, a[3] * c.x + a[4] * c.y + a[5] * c.z, a[6] * c.x + a[7] * c.y + a[8] * c.z);
    auto f = [](float x) { float n = x * (x + 0.0245786f) - 0.000090537f, d = x * (0.983729f * x + 0.4329510f) + 0.238081f; return n / d; };
    v = glsl::vec3(f(v.x), f(v.y), f(v.z));
    return glsl::vec3(std::clamp(b[0] * v.x + b[1] * v.y + b[2] * v.z, 0.f, 1.f), std::clamp(b[3] * v.x + b[4] * v.y + b[5] * v.z, 0.f, 1.f),
                      std::clamp(b[6] * v.x + b[7] * v.y + b[8] * v.z, 0.f, 1.f));
}
inline uint8_t srgb8(float l) { float s = l <= 0.0031308f ? l * 12.92f : 1.055f * std::pow(l, 1.0f / 2.4f) - 0.055f; return uint8_t(std::lround(std::clamp(s, 0.f, 1.f) * 255.f)); }
inline void writePng(const std::string& path, int W, int H, const std::vector<glsl::vec3>& hdr, float exposure) {
    std::vector<uint8_t> rgb(size_t(W) * H * 3);
    for (size_t i = 0; i < hdr.size(); ++i) {
        glsl::vec3 v = hdr[i]; if (!std::isfinite(v.x + v.y + v.z)) v = glsl::vec3(1, 0, 1);
        const glsl::vec3 o = tonemapAces(v * exposure); rgb[i * 3] = srgb8(o.x); rgb[i * 3 + 1] = srgb8(o.y); rgb[i * 3 + 2] = srgb8(o.z);
    }
#if SOLUM_FRAMES_LIBPNG
    png_image img{}; img.version = PNG_IMAGE_VERSION; img.width = png_uint_32(W); img.height = png_uint_32(H); img.format = PNG_FORMAT_RGB;
    if (!png_image_write_to_file(&img, path.c_str(), 0, rgb.data(), 0, nullptr)) throw std::runtime_error("png write failed");
#else
    writePngRgb8(path, W, H, rgb);
#endif
}
}  // namespace frames
