// Source CDO neutral-grey oracle: UE5.1 FilmToneMap matches 0.18 -> 0.18.
// Before the source-view adapter exists, exercise the actual current Filament
// ACESLegacy operator. The baseline must FAIL this source contract.
#include <filament/ToneMapper.h>
#include "ColorSpaceUtils.h"
#if __has_include("SolumSourceFilmToneMapper.h")
#include "SolumSourceFilmToneMapper.h"
#endif
#include <cmath>
#include <cstdio>
int main() {
#if __has_include("SolumSourceFilmToneMapper.h")
    solum::SourceFilmToneMapper mapper;
#else
    filament::ACESLegacyToneMapper mapper;
#endif
    auto middle=mapper(filament::math::float3(.18f));
    if (std::abs(middle.x-.18f)>.0005f || std::abs(middle.y-.18f)>.0005f
            || std::abs(middle.z-.18f)>.0005f) {
        std::printf("FAIL SOURCE_MIDDLE_GREY EXPECTED=.18 ACTUAL=%g,%g,%g\n",
            middle.x,middle.y,middle.z);
        return 1;
    }
    auto black=mapper(filament::math::float3(0));
    if (black.x>1e-6f || black.y>1e-6f || black.z>1e-6f) return 2;
    float previous=0;
    for (int n=-50;n<=100;n++) {
        float input=std::exp2(n*.1f);
        auto value=mapper(filament::math::float3(input));
        if (!std::isfinite(value.x) || !std::isfinite(value.y) || !std::isfinite(value.z)
                || value.y<previous-1e-5f || std::abs(value.x-value.y)>.002f
                || std::abs(value.z-value.y)>.002f) return 3;
        previous=value.y;
    }
    auto red=filament::Rec2020_to_sRGB * mapper(
        filament::sRGB_to_Rec2020 * filament::math::float3(25,1.43888f,0));
    std::printf("PASS SOURCE_GREY_BLACK_MONOTONIC INPUT_LAVA_RGB=25,1.43888,0 OUTPUT_LINEAR_RGB=%g,%g,%g\n",
        red.x,red.y,red.z);
    return 0;
}
