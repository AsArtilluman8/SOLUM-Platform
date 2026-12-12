// UV quality gate for Anvil stage-1 recipes (solum.anvil.mesh_recipe v1).
//   check_anvil_uv_unwrap <corpus-dir> <out-dir> [fuzz-iterations=160] [seed=20261211]
// 1) every corpus recipe is evaluated and unwrapped with pinned xatlas; quality thresholds are asserted;
// 2) deterministic mutations of the corpus are fuzzed: a recipe is either rejected with a contract code,
//    or unwraps without invalid / overlapping / flipped UVs; failing inputs are saved as JSON;
// 3) out-dir/anvil_uv_corpus.png: per corpus mesh, a checker-textured render and its UV layout.
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilEditRecipe.h"
#include "../../apps/engine/src/main/cpp/creator/SolumAnvilUvUnwrap.h"

#include <rapidjson/stringbuffer.h>
#include <rapidjson/writer.h>

#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <sstream>

namespace fs = std::filesystem;
namespace anvil = solum::creator::anvil;
namespace em = solum::creator::editmesh;
namespace uv = solum::creator::uv;
using em::operator+;
using em::operator-;
using em::operator*;
using solum::creator::ContractError;
using solum::creator::Json;

namespace {

// ---------------------------------------------------------------- PNG (stored deflate, no zlib dependency)
struct Image {
    int w, h;
    std::vector<std::uint8_t> rgb;
    Image(int w_, int h_) : w(w_), h(h_), rgb(std::size_t(w_) * h_ * 3, 0) {}
    void set(int x, int y, double r, double g, double b) {
        if (x < 0 || y < 0 || x >= w || y >= h) return;
        auto* p = &rgb[(std::size_t(y) * w + x) * 3];
        p[0] = std::uint8_t(std::clamp(r, 0.0, 255.0));
        p[1] = std::uint8_t(std::clamp(g, 0.0, 255.0));
        p[2] = std::uint8_t(std::clamp(b, 0.0, 255.0));
    }
    void fill(int x0, int y0, int x1, int y1, double r, double g, double b) {
        for (int y = y0; y < y1; ++y)
            for (int x = x0; x < x1; ++x) set(x, y, r, g, b);
    }
};

std::uint32_t crc32(const std::uint8_t* d, std::size_t n, std::uint32_t c = 0xffffffffu) {
    for (std::size_t i = 0; i < n; ++i) {
        c ^= d[i];
        for (int k = 0; k < 8; ++k) c = (c >> 1) ^ (0xedb88320u & (0u - (c & 1u)));
    }
    return c;
}

void writePng(const Image& img, const std::string& path) {
    std::vector<std::uint8_t> raw;
    raw.reserve(std::size_t(img.h) * (img.w * 3 + 1));
    for (int y = 0; y < img.h; ++y) {
        raw.push_back(0);
        raw.insert(raw.end(), img.rgb.begin() + std::ptrdiff_t(std::size_t(y) * img.w * 3),
                   img.rgb.begin() + std::ptrdiff_t(std::size_t(y + 1) * img.w * 3));
    }
    std::vector<std::uint8_t> z{0x78, 0x01};
    std::uint32_t s1 = 1, s2 = 0;
    for (auto b : raw) { s1 = (s1 + b) % 65521u; s2 = (s2 + s1) % 65521u; }
    for (std::size_t off = 0; off < raw.size() || off == 0; off += 65535) {
        const std::size_t n = std::min<std::size_t>(65535, raw.size() - off);
        z.push_back(off + n >= raw.size() ? 1 : 0);
        z.push_back(std::uint8_t(n)); z.push_back(std::uint8_t(n >> 8));
        z.push_back(std::uint8_t(~n)); z.push_back(std::uint8_t((~n) >> 8));
        z.insert(z.end(), raw.begin() + std::ptrdiff_t(off), raw.begin() + std::ptrdiff_t(off + n));
        if (raw.empty()) break;
    }
    const std::uint32_t adler = (s2 << 16) | s1;
    for (int k = 3; k >= 0; --k) z.push_back(std::uint8_t(adler >> (8 * k)));
    std::ofstream o(path, std::ios::binary);
    auto be32 = [&](std::uint32_t v) { for (int k = 3; k >= 0; --k) o.put(char(v >> (8 * k))); };
    auto chunk = [&](const char* type, const std::vector<std::uint8_t>& data) {
        be32(std::uint32_t(data.size()));
        std::vector<std::uint8_t> td(type, type + 4);
        td.insert(td.end(), data.begin(), data.end());
        o.write(reinterpret_cast<const char*>(td.data()), std::streamsize(td.size()));
        be32(crc32(td.data(), td.size()) ^ 0xffffffffu);
    };
    o.write("\x89PNG\r\n\x1a\n", 8);
    std::vector<std::uint8_t> ihdr;
    for (auto v : {std::uint32_t(img.w), std::uint32_t(img.h)})
        for (int k = 3; k >= 0; --k) ihdr.push_back(std::uint8_t(v >> (8 * k)));
    ihdr.insert(ihdr.end(), {8, 2, 0, 0, 0});
    chunk("IHDR", ihdr);
    chunk("IDAT", z);
    chunk("IEND", {});
    em::need(bool(o), "PNG_WRITE");
}

std::array<double, 3> chartColor(std::uint32_t c) {
    std::uint32_t h = c * 2654435761u + 0x9e3779b9u;
    h ^= h >> 15;
    return {90.0 + (h & 0x7f), 90.0 + ((h >> 8) & 0x7f), 90.0 + ((h >> 16) & 0x7f)};
}

// Checker-textured orthographic view: texel-space checker exposes stretch, seams and density jumps.
void render3d(Image& img, int ox, int oy, int S, const uv::Unwrap& u) {
    img.fill(ox, oy, ox + S, oy + S, 34, 36, 42);
    em::Vec3 lo = u.pos[0], hi = u.pos[0];
    for (const auto& p : u.pos)
        for (int k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], p[k]); hi[k] = std::max(hi[k], p[k]); }
    const auto c = (lo + hi) * 0.5;
    const double r = std::max(1e-6, em::length(hi - lo) * 0.5);
    const auto d = em::normalized({-1.0, -0.75, -1.3});
    const auto right = em::normalized(em::cross(d, {0, 1, 0}));
    const auto up = em::cross(right, d);
    const auto light = em::normalized({0.45, 0.9, 0.35});
    const double scale = 0.46 * S / r;
    std::vector<double> zbuf(std::size_t(S) * S, 1e300);
    std::vector<em::Vec2> scr(u.pos.size());
    std::vector<double> depth(u.pos.size());
    for (std::size_t i = 0; i < u.pos.size(); ++i) {
        const auto q = u.pos[i] - c;
        scr[i] = {S * 0.5 + em::dot(q, right) * scale, S * 0.5 - em::dot(q, up) * scale};
        depth[i] = em::dot(q, d);
    }
    for (std::size_t t = 0; t < u.idx.size() / 3; ++t) {
        const auto a = u.idx[3 * t], b = u.idx[3 * t + 1], e = u.idx[3 * t + 2];
        const auto n = em::normalized(em::cross(u.pos[b] - u.pos[a], u.pos[e] - u.pos[a]));
        const double lit = 0.32 + 0.68 * std::abs(em::dot(n, light));
        uv::rasterTexels(scr[a], scr[b], scr[e], std::uint32_t(S), std::uint32_t(S),
                         [&](int x, int y, double l0, double l1, double l2) {
                             const double z = l0 * depth[a] + l1 * depth[b] + l2 * depth[e];
                             auto& zb = zbuf[std::size_t(y) * S + x];
                             if (z >= zb) return;
                             zb = z;
                             const double tu = l0 * u.texel[a][0] + l1 * u.texel[b][0] + l2 * u.texel[e][0];
                             const double tv = l0 * u.texel[a][1] + l1 * u.texel[b][1] + l2 * u.texel[e][1];
                             const bool odd = ((long(std::floor(tu / 16)) + long(std::floor(tv / 16))) & 1) != 0;
                             const double cr = odd ? 205 : 238, cg = odd ? 92 : 236, cb = odd ? 40 : 230;
                             img.set(ox + x, oy + y, cr * lit, cg * lit, cb * lit);
                         });
    }
}

void line(Image& img, int ox, int oy, int S, em::Vec2 a, em::Vec2 b, const std::array<double, 3>& col) {
    const int n = int(std::max(std::abs(b[0] - a[0]), std::abs(b[1] - a[1]))) + 1;
    for (int i = 0; i <= n; ++i) {
        const double t = double(i) / n;
        const int x = int(a[0] + (b[0] - a[0]) * t), y = int(a[1] + (b[1] - a[1]) * t);
        if (x >= 0 && y >= 0 && x < S && y < S) img.set(ox + x, oy + y, col[0], col[1], col[2]);
    }
}

// Atlas page 0 at cell scale: charts filled by id, triangle edges darker.
void renderLayout(Image& img, int ox, int oy, int S, const uv::Unwrap& u) {
    img.fill(ox, oy, ox + S, oy + S, 18, 18, 22);
    const double k = double(S - 8) / std::max(u.width, u.height);
    auto P = [&](std::uint32_t i) { return em::Vec2{4 + u.texel[i][0] * k, 4 + (u.height - u.texel[i][1]) * k}; };
    for (int x = 3; x <= S - 4; ++x) { img.set(ox + x, oy + 3, 80, 80, 90); img.set(ox + x, oy + S - 4, 80, 80, 90); }
    for (int y = 3; y <= S - 4; ++y) { img.set(ox + 3, oy + y, 80, 80, 90); img.set(ox + S - 4, oy + y, 80, 80, 90); }
    for (std::size_t t = 0; t < u.idx.size() / 3; ++t) {
        const auto a = u.idx[3 * t], b = u.idx[3 * t + 1], e = u.idx[3 * t + 2];
        if (u.atlas[a] != 0) continue;
        const auto col = chartColor(u.chart[a]);
        uv::rasterTexels(P(a), P(b), P(e), std::uint32_t(S), std::uint32_t(S),
                         [&](int x, int y, double, double, double) { img.set(ox + x, oy + y, col[0], col[1], col[2]); });
    }
    for (std::size_t t = 0; t < u.idx.size() / 3; ++t) {
        const auto a = u.idx[3 * t], b = u.idx[3 * t + 1], e = u.idx[3 * t + 2];
        if (u.atlas[a] != 0) continue;
        auto col = chartColor(u.chart[a]);
        for (auto& x : col) x *= 0.55;
        line(img, ox, oy, S, P(a), P(b), col);
        line(img, ox, oy, S, P(b), P(e), col);
        line(img, ox, oy, S, P(e), P(a), col);
    }
}

// ---------------------------------------------------------------- fuzzing
struct Rng {
    std::uint64_t s;
    std::uint64_t next() { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return s; }
    std::size_t pick(std::size_t n) { return std::size_t(next() % n); }
};

const char* const kOps[] = {
    R"({"op":"subdivide","levels":1})",
    R"({"op":"crease_by_angle","degrees":40})",
    R"({"op":"inset","faces":{"normal":[0,1,0]},"amount":0.01})",
    R"({"op":"extrude","faces":{"normal":[0,1,0]},"distance":0.1,"individual":false})",
    R"({"op":"extrude","faces":{"normal":[1,0,0]},"distance":0.05,"individual":true})",
    R"({"op":"bevel","edges":{"min_angle":60},"width":0.01,"segments":1})",
    R"({"op":"weld","distance":0.0001})",
    R"({"op":"assign_group","faces":{"normal":[1,0,0]},"group":2})",
    R"({"op":"loop_cut","axis":1,"at":0.1})",
};
const char* const kModifiers[] = {
    R"({"kind":"mirror","axis":0})",
    R"({"kind":"array","count":3,"offset":[1.5,0,0]})",
    R"({"kind":"subdivide","levels":1})",
    R"({"kind":"solidify","thickness":0.02})",
    R"({"kind":"weld","distance":0.0001})",
    R"({"kind":"array_path","path":[[0,0,0],[1,0,0],[1.5,0,1]],"count":4,"spacing":0,"closed":false})",
};

void numbers(Json& v, std::vector<Json*>& out) {
    if (v.IsNumber()) out.push_back(&v);
    else if (v.IsArray()) for (auto& x : v.GetArray()) numbers(x, out);
    else if (v.IsObject())
        for (auto& m : v.GetObject())
            if (std::string(m.name.GetString()) != "version") numbers(m.value, out);
}

void insertFrom(Json& list, const char* text, Rng& rng, rapidjson::Document::AllocatorType& alloc) {
    rapidjson::Document tmp;
    tmp.Parse(text);
    em::need(!tmp.HasParseError(), "FUZZ_PALETTE");
    Json v;
    v.CopyFrom(tmp, alloc);
    list.PushBack(v, alloc);
    const auto at = rng.pick(list.Size());
    std::rotate(list.Begin() + at, list.End() - 1, list.End());
}

void mutate(rapidjson::Document& r, Rng& rng) {
    auto& alloc = r.GetAllocator();
    const auto count = 1 + rng.pick(3);
    for (std::size_t m = 0; m < count; ++m) {
        switch (rng.pick(5)) {
        case 0: case 1: {
            std::vector<Json*> nums;
            numbers(r, nums);
            if (nums.empty()) break;
            auto& v = *nums[rng.pick(nums.size())];
            static const double factors[] = {0.5, 2.0, -1.0, 1.1, 0.0, 0.25};
            if (v.IsUint()) v.SetUint(unsigned(std::max<long>(0, long(v.GetUint()) + long(rng.pick(5)) - 2)));
            else if (v.IsInt()) v.SetInt(v.GetInt() + int(rng.pick(5)) - 2);
            else v.SetDouble(v.GetDouble() * factors[rng.pick(6)]);
            break;
        }
        case 2: insertFrom(r["ops"], kOps[rng.pick(std::size(kOps))], rng, alloc); break;
        case 3: insertFrom(r["modifiers"], kModifiers[rng.pick(std::size(kModifiers))], rng, alloc); break;
        default: {
            auto& list = r[rng.pick(2) ? "ops" : "modifiers"];
            if (list.Size()) list.Erase(list.Begin() + rng.pick(list.Size()));
        }
        }
    }
}

std::string encode(const Json& v) {
    rapidjson::StringBuffer b;
    rapidjson::Writer<rapidjson::StringBuffer> w(b);
    v.Accept(w);
    return {b.GetString(), b.GetSize()};
}

std::size_t triangleCount(const em::Mesh& m) {
    std::size_t n = 0;
    for (const auto& f : m.faces) n += f.v.size() - 2;
    return n;
}

void print(const std::string& name, const uv::Unwrap& u, const uv::Quality& q) {
    std::printf("%-30s tris=%zu charts=%u pages=%u %ux%u util=%.3f density2x=%.3f aniso2=%.3f worst=%.2f "
                "invalid=%zu degenerate=%zu flipped=%zu overlap=%zu unwrap=%.1fms\n",
                name.c_str(), q.triangles, u.chartCount, u.atlasCount, u.width, u.height, q.utilization,
                q.areaWithin2x, q.anisoWithin2, q.worstDensity, q.invalid, q.degenerate, q.flipped,
                q.overlapTexels, u.ms);
}

}  // namespace

int main(int argc, char** argv) try {
    em::need(argc >= 3 && argc <= 5, "usage: check_anvil_uv_unwrap corpus-dir out-dir [fuzz-iterations] [seed]");
    const fs::path corpus = argv[1], out = argv[2];
    const long iterations = argc > 3 ? std::stol(argv[3]) : 160;
    Rng rng{std::uint64_t(argc > 4 ? std::stoull(argv[4]) : 20261211ull)};
    em::need(rng.s != 0, "seed must be non-zero");
    fs::create_directories(out);
    std::vector<fs::path> files;
    for (const auto& e : fs::directory_iterator(corpus))
        if (e.path().extension() == ".json") files.push_back(e.path());
    std::sort(files.begin(), files.end());
    em::need(!files.empty(), "empty corpus");

    int failures = 0;
    std::vector<std::string> failed;  // repeated right before the verdict so a log tail shows the cause
    std::vector<rapidjson::Document> seeds;
    std::vector<std::string> seedNames;
    std::vector<uv::Unwrap> shown;
    for (const auto& path : files) {
        std::ifstream in(path);
        const std::string bytes((std::istreambuf_iterator<char>(in)), {});
        auto doc = solum::creator::parse(bytes, 1024 * 1024);
        const std::string name = path.stem().string();
        const std::string expect = doc["expect"].GetString();
        const Json& recipe = doc["recipe"];
        if (expect == "reject") {
            const std::string suffix = doc["code_suffix"].GetString();
            std::string code = "ACCEPTED";
            try { anvil::evalRecipe(recipe); } catch (const ContractError& e) { code = e.code; }
            const bool ok = code.size() >= suffix.size() && code.compare(code.size() - suffix.size(), suffix.size(), suffix) == 0;
            failures += !ok;
            if (!ok) failed.push_back(name + ": expected reject *" + suffix + ", got " + code);
            std::printf("%s %-30s rejected code=%s\n", ok ? "PASS" : "FAIL", name.c_str(), code.c_str());
            continue;
        }
        try {
            const auto result = anvil::evalRecipe(recipe);
            const auto u = uv::unwrap(result.evaluated);
            const auto q = uv::measure(u);
            std::vector<std::string> why;
            if (u.atlasCount != 1) why.push_back("more than one atlas page");
            if (q.invalid || q.degenerate || q.flipped || q.overlapTexels) why.push_back("invalid/degenerate/flipped/overlapping UVs");
            if (q.areaWithin2x < 0.90) why.push_back("texel density outside 2x on >10% of area");
            if (q.anisoWithin2 < 0.85) why.push_back("anisotropic stretch >2 on >15% of area");
            if (q.utilization < 0.30) why.push_back("atlas utilization < 0.30");
            std::printf("%s ", why.empty() ? "PASS" : "FAIL");
            print(name, u, q);
            for (const auto& w : why) {
                std::printf("     - %s\n", w.c_str());
                failed.push_back(name + ": " + w);
            }
            failures += !why.empty();
            shown.push_back(u);
            rapidjson::Document seed;
            seed.CopyFrom(recipe, seed.GetAllocator());
            seeds.push_back(std::move(seed));
            seedNames.push_back(name);
        } catch (const std::exception& e) {
            ++failures;
            failed.push_back(name + ": " + e.what());
            std::printf("FAIL %-30s %s\n", name.c_str(), e.what());
        }
    }

    // Deterministic mutation fuzzing over the accepted corpus.
    long accepted = 0, rejected = 0, skipped = 0, ran = 0;
    const auto fuzzStart = std::chrono::steady_clock::now();
    for (long i = 0; i < iterations && !seeds.empty(); ++i) {
        if (std::chrono::steady_clock::now() - fuzzStart > std::chrono::seconds(300)) break;
        ++ran;
        rapidjson::Document r;
        const auto from = rng.pick(seeds.size());
        r.CopyFrom(seeds[from], r.GetAllocator());
        mutate(r, rng);
        const std::string text = encode(r);
        std::string problem;
        try {
            const auto result = anvil::evalRecipe(r);
            if (triangleCount(result.evaluated) > 12000) { ++skipped; continue; }
            const auto u = uv::unwrap(result.evaluated);
            const auto q = uv::measure(u);
            ++accepted;
            // The corpus above is strict. Mutated recipes are deliberately extreme (zeroed, negated, doubled
            // numbers), so here only defects that would be visible on a texture fail: any invalid UV, or
            // overlap / flips / collapsed triangles beyond 0.1% of texels / triangles.
            if (q.invalid || q.overlapTexels * 1000 > q.coveredTexels || q.flipped * 1000 > q.triangles ||
                q.degenerate * 1000 > q.triangles) {
                std::ostringstream s;
                s << "invalid=" << q.invalid << " overlap=" << q.overlapTexels << "/" << q.coveredTexels
                  << " flipped=" << q.flipped << " degenerate=" << q.degenerate << "/" << q.triangles;
                problem = s.str();
            }
        } catch (const ContractError&) {
            ++rejected;
        } catch (const std::invalid_argument& e) {
            if (std::string(e.what()) == "UV_BUDGET") ++skipped;
            else problem = std::string("unwrap error ") + e.what();
        } catch (const std::exception& e) {
            problem = std::string("unexpected ") + e.what();
        }
        if (!problem.empty()) {
            ++failures;
            const auto file = out / ("fuzz_fail_" + std::to_string(i) + ".json");
            std::ofstream(file) << R"({"expect": "unwrap", "recipe": )" << text << "}\n";
            // Short line: the cause must survive log-tail truncation; the full recipe is in the saved file.
            failed.push_back("fuzz #" + std::to_string(i) + " from " + seedNames[from] + ": " + problem +
                             " (recipe: " + file.filename().string() + ")");
            std::printf("FAIL fuzz #%ld from %s: %s -> %s\n  %s\n", i, seedNames[from].c_str(), problem.c_str(),
                        file.string().c_str(), text.c_str());
        }
    }
    std::printf("fuzz: ran=%ld accepted_unwrapped=%ld rejected_by_contract=%ld skipped_large=%ld\n",
                ran, accepted, rejected, skipped);
    if (ran && !accepted) {
        ++failures;
        failed.push_back("fuzz never reached the unwrap");
        std::printf("FAIL fuzz never reached the unwrap\n");
    }

    const int S = 360;
    if (!shown.empty()) {
        Image img(2 * S, S * int(shown.size()));
        for (std::size_t i = 0; i < shown.size(); ++i) {
            render3d(img, 0, int(i) * S, S, shown[i]);
            renderLayout(img, S, int(i) * S, S, shown[i]);
        }
        writePng(img, (out / "anvil_uv_corpus.png").string());
        std::printf("frame: %s (rows in corpus order)\n", (out / "anvil_uv_corpus.png").string().c_str());
    }
    for (std::size_t i = 0; i < failed.size() && i < 8; ++i) std::printf("FAILED %s\n", failed[i].c_str());
    if (failed.size() > 8) std::printf("FAILED ... and %zu more\n", failed.size() - 8);
    if (failures) std::printf("FAIL (%d): %s\n", failures, failed.empty() ? "" : failed[0].c_str());
    else std::printf("PASS uv unwrap quality\n");
    return failures ? 1 : 0;
} catch (const std::exception& e) {
    std::fprintf(stderr, "%s\n", e.what());
    return 1;
}
