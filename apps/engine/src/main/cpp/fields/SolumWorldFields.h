#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <vector>

namespace solum::world_fields {

struct Cell { float x{}, y{}, density{}; };
struct Source { int x, y; float vx, vy, density; };

// Local 2D velocity and scalar density, in cells per fixed step. No renderer state.
class Grid {
public:
    explicit Grid(int side) : n(side), cells(n*n), next(n*n), divergence(n*n),
        pressure(n*n), scratch(n*n) {}

    const Cell& at(int x, int y) const { return cells[index(x, y)]; }

    void step(const Source* sources, std::size_t count, int iterations) {
        for (std::size_t s = 0; s < count; ++s) {
            const auto& src = sources[s];
            // Fixed, bounded footprint; sources outside the grid contribute only at overlap.
            for (int dy = -2; dy <= 2; ++dy) for (int dx = -2; dx <= 2; ++dx) {
                int x = src.x + dx, y = src.y + dy;
                if (x < 0 || y < 0 || x >= n || y >= n) continue;
                float w = 0.04f * (5 - std::abs(dx) - std::abs(dy));
                auto& c = cells[index(x, y)];
                c.x += w*src.vx; c.y += w*src.vy; c.density += w*src.density;
            }
        }
        for (int y = 0; y < n; ++y) for (int x = 0; x < n; ++x) {
            const auto& c = at(x, y);
            float sx = std::clamp(x-c.x, 0.f, float(n-1));
            float sy = std::clamp(y-c.y, 0.f, float(n-1));
            int ix = int(sx), iy = int(sy);
            auto a = at(ix, iy), b = at(ix+1, iy), d = at(ix, iy+1), e = at(ix+1, iy+1);
            float u = sx-ix, v = sy-iy;
            auto blend = [&](float Cell::*m) {
                float top = a.*m + u*(b.*m-a.*m), bottom = d.*m + u*(e.*m-d.*m);
                return top + v*(bottom-top);
            };
            next[index(x, y)] = {0.96f*blend(&Cell::x), 0.96f*blend(&Cell::y),
                                 0.98f*blend(&Cell::density)};
        }
        cells.swap(next);
        if (iterations <= 0) return;

        // Fixed-work Jacobi projection for SOLUM's cost comparison, not Ninja's filter.
        for (int y = 0; y < n; ++y) for (int x = 0; x < n; ++x)
            divergence[index(x,y)] = 0.5f*(at(x+1,y).x-at(x-1,y).x + at(x,y+1).y-at(x,y-1).y);
        std::fill(pressure.begin(), pressure.end(), 0.f);
        auto p = [&](int x, int y) { return pressure[index(x,y)]; };
        for (int i = 0; i < iterations; ++i) {
            for (int y = 0; y < n; ++y) for (int x = 0; x < n; ++x)
                scratch[index(x,y)] = 0.25f*(p(x-1,y)+p(x+1,y)+p(x,y-1)+p(x,y+1)
                                           -divergence[index(x,y)]);
            pressure.swap(scratch);
        }
        for (int y = 0; y < n; ++y) for (int x = 0; x < n; ++x) {
            auto& c = cells[index(x,y)];
            c.x -= 0.5f*(p(x+1,y)-p(x-1,y));
            c.y -= 0.5f*(p(x,y+1)-p(x,y-1));
        }
    }

private:
    int index(int x, int y) const {
        return std::clamp(y, 0, n-1)*n + std::clamp(x, 0, n-1);
    }
    int n;
    std::vector<Cell> cells, next;
    std::vector<float> divergence, pressure, scratch;
};

} // namespace solum::world_fields
