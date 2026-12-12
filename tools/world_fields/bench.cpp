#include "SolumWorldFields.h"

#include <array>
#include <chrono>
#include <iostream>
#include <string_view>

using namespace solum::world_fields;
namespace {
constexpr double camonBudgetMs = 1.0;

bool smoke() {
    Grid empty(32), transport(32), projected(32);
    empty.step(nullptr, 0, 4);
    Source source{16, 16, 1, 0, 1};
    transport.step(&source, 1, 0);
    projected.step(&source, 1, 4);
    auto t = transport.at(16, 16), p = projected.at(16, 16);
    return empty.at(16, 16).density == 0 && t.density > 0 && t.x > 0 &&
        p.density == t.density && p.x < t.x && std::isfinite(p.x) &&
        transport.at(0, 0).density == 0;
}
}

int main(int argc, char** argv) {
    const bool camon = argc == 2 && std::string_view(argv[1]) == "--camon-gate";
    if (argc != 1 && !camon) return 2;
    if (!smoke()) { std::cerr << "World Fields smoke failed\n"; return 1; }
    bool passed = true;
    std::cout << "side,sources,pressure_iterations,p95_ms,max_ms,limit_ms\n";
    for (int side : {32, 64, 128}) for (int count : {0, 1, 16, 64}) for (int iterations : {0, 4, 12}) {
        Grid grid(side);
        std::array<Source, 64> sources{};
        for (int i = 0; i < count; ++i)
            sources[i] = {2+(17*i+5)%(side-4), 2+(23*i+7)%(side-4),
                          (i%2 ? -0.8f : 0.8f), (i%3 ? 0.4f : -0.8f), 0.3f};
        for (int i = 0; i < 32; ++i) grid.step(sources.data(), count, iterations);
        std::array<double, 200> times{};
        for (auto& ms : times) {
            auto start = std::chrono::steady_clock::now();
            grid.step(sources.data(), count, iterations);
            ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now()-start).count();
        }
        double density = 0;
        for (int y = 0; y < side; ++y) for (int x = 0; x < side; ++x) {
            auto c = grid.at(x,y);
            passed &= std::isfinite(c.x) && std::isfinite(c.y) && std::isfinite(c.density);
            density += c.density;
        }
        passed &= count ? density > 0 : density == 0;
        std::sort(times.begin(), times.end());
        const double p95 = times[189]; // nearest rank, 190th of 200 samples
        // Keep a separate host smoke ceiling; it is not a phone measurement.
        const double limit = side == 64 && count == 16 && iterations == 4
            ? (camon ? camonBudgetMs : 10.0) : 0.0;
        passed &= p95 > 0 && (!limit || p95 <= limit);
        std::cout << side << ',' << count << ',' << iterations << ',' << p95 << ','
                  << times.back() << ',' << limit << '\n';
    }
    if (!passed) std::cerr << "World Fields correctness or timing gate failed\n";
    return passed ? 0 : 1;
}
