#include "SolumWorldFields.h"

#include <array>
#include <chrono>
#include <cstdlib>
#include <ctime>
#include <iostream>
#include <string_view>

using namespace solum::world_fields;
namespace {
constexpr double camonBudgetMs = 1.0;

double threadMs() {
    timespec ts{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts) != 0) std::abort();
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}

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
    const char* order = std::getenv("FIELDS_REVERSE");
    const bool reverse = order && std::string_view(order) == "1";
    std::cout << "side,sources,pressure_iterations,clock,samples,median_ms,p95_ms,max_ms,limit_ms,wall_median_ms,wall_p95_ms,wall_max_ms\n";
    constexpr std::array sides{32, 64, 128}, passes{0, 4, 12};
    constexpr std::array counts{0, 1, 16, 64};
    for (int i = 0; i < 36; ++i) {
        const int row = reverse ? 35-i : i;
        const int side = sides[row/12], count = counts[row/3%4], iterations = passes[row%3];
        Grid grid(side);
        std::array<Source, 64> sources{};
        for (int i = 0; i < count; ++i)
            sources[i] = {2+(17*i+5)%(side-4), 2+(23*i+7)%(side-4),
                          (i%2 ? -0.8f : 0.8f), (i%3 ? 0.4f : -0.8f), 0.3f};
        for (int i = 0; i < 32; ++i) grid.step(sources.data(), count, iterations);
        const int samples = camon ? 200 : 60;
        std::vector<double> wall, cpu;
        wall.reserve(samples);
        cpu.reserve(samples);
        for (int sample = 0; sample < samples; ++sample) {
            const double cpuStart = camon ? 0 : threadMs();
            const auto start = std::chrono::steady_clock::now();
            grid.step(sources.data(), count, iterations);
            const auto end = std::chrono::steady_clock::now();
            if (!camon) cpu.push_back(threadMs()-cpuStart);
            wall.push_back(std::chrono::duration<double, std::milli>(end-start).count());
        }
        double density = 0;
        for (int y = 0; y < side; ++y) for (int x = 0; x < side; ++x) {
            auto c = grid.at(x,y);
            passed &= std::isfinite(c.x) && std::isfinite(c.y) && std::isfinite(c.density);
            density += c.density;
        }
        passed &= count ? density > 0 : density == 0;
        std::sort(wall.begin(), wall.end());
        std::sort(cpu.begin(), cpu.end());
        const auto& times = camon ? wall : cpu;
        const auto median = [samples](const auto& sorted) {
            return (sorted[samples/2-1] + sorted[samples/2]) * 0.5;
        };
        const int p95Index = (95*samples+99)/100-1;
        const double p95 = times[p95Index];
        // Broad host guardrail, scaled by the number of cells, passes and stamps.
        const double hostLimit = (side*side/1024.0) * (0.5 + 0.2*iterations) + count*0.005;
        const double limit = camon ? (side == 64 && count == 16 && iterations == 4
                                    ? camonBudgetMs : 0.0) : hostLimit;
        if (p95 <= 0 || (limit && p95 > limit)) {
            std::cerr << "Timing gate failed: " << side << ',' << count << ',' << iterations << '\n';
            passed = false;
        }
        std::cout << side << ',' << count << ',' << iterations << ',' << (camon ? "wall" : "thread_cpu")
                  << ',' << samples << ',' << median(times) << ',' << p95 << ',' << times.back()
                  << ',' << limit << ',' << median(wall) << ',' << wall[p95Index] << ',' << wall.back() << '\n';
    }
    if (!passed) std::cerr << "World Fields correctness or timing gate failed\n";
    return passed ? 0 : 1;
}
