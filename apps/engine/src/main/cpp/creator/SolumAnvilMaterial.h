#pragma once
#include "SolumCreatorContract.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <string_view>
#include <vector>

namespace solum::creator::anvil {
// Cold material bake. The existing renderer consumes ordinary PBR maps;
// no duplicate in-frame material graph, shader runtime or Android owner.
struct MaterialRecipe {
    std::string pattern;
    unsigned size,cells;
    std::uint32_t seed;
    double roughness,metallic,relief;
    std::array<double,3> dark,light; // linear RGB
    static double unit(const Json& v){
        require(v.IsNumber()&&std::isfinite(v.GetDouble())&&v.GetDouble()>=0&&v.GetDouble()<=1,
            "ANVIL_MATERIAL_CHANNEL_RANGE");return v.GetDouble();
    }
    static MaterialRecipe decode(const Json& o){
        fields(o,{"schema","version","pattern","size","cells","seed",
                  "roughness","metallic","relief","dark","light"});
        require(string(o["schema"])=="solum.anvil.material"&&o["version"].IsUint()&&
            o["version"].GetUint()==1,"ANVIL_MATERIAL_RECIPE_VERSION");
        require(o["size"].IsUint()&&o["cells"].IsUint()&&o["seed"].IsUint(),"ANVIL_MATERIAL_GRID_FORMAT");
        MaterialRecipe r{string(o["pattern"],1,24),o["size"].GetUint(),o["cells"].GetUint(),
            o["seed"].GetUint(),unit(o["roughness"]),unit(o["metallic"]),unit(o["relief"]),{},{}};
        require(r.pattern=="masonry"||r.pattern=="brushed"||r.pattern=="weave"||r.pattern=="fibers"||r.pattern=="pores",
            "ANVIL_MATERIAL_PATTERN");
        require((r.size==64||r.size==128||r.size==256)&&r.cells>=2&&r.cells<=16&&r.cells%2==0,
            "ANVIL_MATERIAL_GRID_BUDGET");
        for(auto key:{"dark","light"}){
            require(o[key].IsArray()&&o[key].Size()==3,"ANVIL_MATERIAL_COLOR_FORMAT");
            auto& dst=std::string_view(key)=="dark"?r.dark:r.light;
            for(unsigned i=0;i<3;++i)dst[i]=unit(o[key][i]);
        }
        return r;
    }

    static double fract(double x){return x-std::floor(x);}
    static double mix(double a,double b,double t){return a+(b-a)*t;}
    static double ramp(double x){x=std::clamp(x,0.,1.);return x*x*(3-2*x);}
    static unsigned wrap(int i,unsigned n){
        const auto count=static_cast<int>(n);
        return static_cast<unsigned>((i%count+count)%count);
    }
    double noiseAt(unsigned x,unsigned y)const{
        std::uint32_t n=seed^(x*0x9e3779b9u)^(y*0x85ebca6bu);
        n ^= n >> 16; n *= 0x7feb352du; n ^= n>>15;
        n *= 0x846ca68bu; n ^= n>>16;
        return (n&0xffff)/65535.;
    }
    double noise(double u,double v,unsigned nx,unsigned ny)const{
        const double x=u*nx,y=v*ny;
        const int a=static_cast<int>(std::floor(x)),b=static_cast<int>(std::floor(y));
        const auto i=wrap(a,nx),j=wrap(b,ny),next=(i+1)%nx,top=(j+1)%ny;
        return mix(mix(noiseAt(i,j),noiseAt(next,j),ramp(fract(x))),
                   mix(noiseAt(i,top),noiseAt(next,top),ramp(fract(x))),ramp(fract(y)));
    }
    struct Sample { double tone,slope,rough; };
    Sample evaluate(double u,double v)const{
        constexpr double Tau=6.283185307179586;
        const double m=noise(u,v,cells,cells), grain=noise(u,v,cells*5,cells*5);
        if(pattern=="masonry"){
            const int row=static_cast<int>(std::floor(v*cells));
            const double x=u*cells+.5*(wrap(row,cells)%2),y=v*cells;
            const double f=fract(x),g=fract(y);
            const double edge=std::min(std::min(f,1-f),std::min(g,1-g));
            const double wall=ramp((edge-.020)/.07);
            const auto block=noiseAt(wrap(static_cast<int>(std::floor(x)),cells),wrap(row,cells));
            return {.22+(wall*(.15+.34*block+.17*m))+.09*grain,
                wall*(.71+.17*m)+.07*grain, std::clamp(roughness+(.5-grain)*.18+(1-wall)*.11,0.,1.)};
        }
        if(pattern=="brushed"){
            const double brush=noise(u,v,cells,cells*12);
            const double tarnish=noise(u,v,3,3);
            return {.10+.54*brush+.27*tarnish,.32+.26*brush+.10*m,
                std::clamp(roughness+(brush-.5)*.28,0.,1.)};
        }
        if(pattern=="pores"){
            // skin: cellular pits (one jittered pore per cell of a cells*6 grid, periodic) and fine crossing
            // micro-lines; tone is a soft mottling (colour mostly comes from the skin tool's vertex colours)
            const unsigned n=cells*6;const double x=u*n,y=v*n;
            const int cx=static_cast<int>(std::floor(x)),cy=static_cast<int>(std::floor(y));
            double best=9;
            for(int j=-1;j<=1;++j)for(int i=-1;i<=1;++i){
                const auto hx=noiseAt(wrap(cx+i,n),wrap(cy+j,n)),hy=noiseAt(wrap(cx+i,n)+977u,wrap(cy+j,n)+131u);
                const double dx=cx+i+hx-x,dy=cy+j+hy-y;best=std::min(best,dx*dx+dy*dy);}
            const double pit=1-ramp(std::sqrt(best)/.28);
            const double lines=std::pow(std::abs(std::sin(Tau*(u*cells*2+v*cells*.7+.4*m))),24.)
                               +std::pow(std::abs(std::sin(Tau*(v*cells*2-u*cells*.6+.4*grain))),24.);
            return {.55+.30*m+.15*grain-.20*pit,.55-.45*pit-.10*lines+.08*grain,
                std::clamp(roughness+.10*pit+(grain-.5)*.10,0.,1.)};
        }
        if(pattern=="fibers"){
            // Across-fiber variation is much faster than variation along the fiber.
            // Periodic drift keeps both UV edges seamless without identical straight lines.
            const double x=u+.009*std::sin(v*Tau)+.003*std::sin(v*2*Tau+u*Tau);
            const double fine=noise(x,v,cells*7,4),groups=noise(x,v,cells,3);
            const double streak=.5+.5*std::sin(Tau*(x*cells*6+.30*groups));
            const double shade=std::clamp(.08+.42*fine+.32*groups+.13*streak,0.,1.);
            return {shade,.62*fine+.24*streak+.14*groups,
                std::clamp(roughness+(groups-.5)*.34+(fine-.5)*.16,0.,1.)};
        }
        const auto gx=std::sin(u*cells*Tau),gy=std::sin(v*cells*Tau);
        const double alt=(std::cos(u*cells*Tau*.5)*std::cos(v*cells*Tau*.5)+1)*.5;
        const double ridges=mix(gx*gx,gy*gy,alt);
        return {.22+.55*ridges+.15*m,.24+.57*ridges+.14*grain,
            std::clamp(roughness+(ridges-.5)*.16,0.,1.)};
    }
    static unsigned byte(double x){
        return static_cast<unsigned>(std::lround(255*std::clamp(x,0.,1.)));
    }
    static double srgb(double x){return x<=.0031308?12.92*x:1.055*std::pow(x,1/2.4)-.055;}
    static void emitByte(std::string& dest,unsigned v){
        constexpr char digits[]="0123456789abcdef";
        dest.push_back(digits[v>>4]);dest.push_back(digits[v&15]);
    }
    void bake(JsonWriter& out)const{
        std::array<std::string,3> maps;
        for(auto& map:maps)map.reserve(6*size*size);
        const double step=1./size;
        for(unsigned y=0;y<size;++y)for(unsigned x=0;x<size;++x){
            const auto u=(x+.5)*step,v=(y+.5)*step;
            const auto p=evaluate(u,v);
            for(unsigned i=0;i<3;++i)emitByte(maps[0],byte(srgb(mix(dark[i],light[i],p.tone))));
            emitByte(maps[1],255);emitByte(maps[1],byte(p.rough));emitByte(maps[1],byte(metallic));
            const double du=-relief*1.7*(evaluate(u+step,v).slope-evaluate(u-step,v).slope);
            const double dv=-relief*1.7*(evaluate(u,v+step).slope-evaluate(u,v-step).slope);
            const double n=std::sqrt(1+du*du+dv*dv);
            for(double c:{du/n,dv/n,1/n})emitByte(maps[2],byte(.5+.5*c));
        }
        out.StartObject();out.Key("size");out.Uint(size);
        out.Key("encoding");out.String("RGB8_HEX");
        out.Key("baseColorSrgb");writeString(out,maps[0]);
        out.Key("metallicRoughnessLinear");writeString(out,maps[1]);
        out.Key("normalLinear");writeString(out,maps[2]);
        out.EndObject();
    }
};
} // namespace solum::creator::anvil
