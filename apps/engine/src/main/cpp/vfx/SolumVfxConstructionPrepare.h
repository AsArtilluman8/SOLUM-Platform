#pragma once
// Cold authored particle preparation, NOT a renderer or Niagara/Blender RNG port.
// Opt-in versioned SOLUM sampling -> existing SVXPART2/SVXMESH2 packets. No
// paths, frame recordings or per-effect cases; runtime stays ParticleGeometry.
#include "SolumVfxConstructionSource.h"
#include "SolumVfxConstructionParticles.h"
#include <cstring>
#include <initializer_list>

namespace solum::vfx::construction {
class SourceParticlePrepare final {
    using V=rapidjson::Value;
    using A=rapidjson::Document::AllocatorType;
    using Vec=std::array<double,3>;
    struct Reject {const char* reason;};
    static void need(bool ok,const char* reason){if(!ok)throw Reject{reason};}
    static void fields(const V& v,std::initializer_list<const char*> names) {
        need(v.IsObject(),"PREPARE_OBJECT_REQUIRED");
        for(auto i=v.MemberBegin();i!=v.MemberEnd();++i) {
            bool found=false;for(auto n:names)if(i->name==n){found=true;break;}
            need(found,"PREPARE_UNSUPPORTED_FIELD");
        }
    }
    static const V& get(const V& v,const char* name) {
        need(v.IsObject()&&v.HasMember(name),"PREPARE_REQUIRED_FIELD");return v[name];
    }
    static std::string text(const V& v) {
        need(v.IsString(),"PREPARE_STRING_REQUIRED");return {v.GetString(),v.GetStringLength()};
    }
    static double number(const V& v,double lo,double hi) {
        need(v.IsNumber()&&std::isfinite(v.GetDouble())&&v.GetDouble()>=lo&&v.GetDouble()<=hi,"PREPARE_NUMBER_RANGE");
        return v.GetDouble();
    }
    static Vec vector(const V& v,double lo=-10000,double hi=10000) {
        need(v.IsArray()&&v.Size()==3,"PREPARE_VECTOR");
        return {number(v[0],lo,hi),number(v[1],lo,hi),number(v[2],lo,hi)};
    }
    static Vec axis(Vec v){return {v[0],v[2],-v[1]};}
    static Vec cross(Vec a,Vec b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
    static Vec unit(Vec v) {
        double n=0;for(double x:v)n+=x*x;need(n>1e-12,"PREPARE_PLANE_DEGENERATE");
        for(double& x:v)x/=std::sqrt(n);return v;
    }
    struct Random {
        // PCG-XSH-RR64/32, fixed odd stream; specified unsigned wrap arithmetic.
        // Stable authored contract, not compatibility with Python/UE generators.
        uint64_t state=0;
        explicit Random(uint64_t seed){next();state+=seed;next();}
        uint32_t next(){uint64_t old=state;state=old*6364136223846793005ULL+1442695040888963407ULL;
            uint32_t x=uint32_t(((old>>18)^old)>>27),r=uint32_t(old>>59);return (x>>r)|(x<<((-r)&31));}
        double uniform(){return double(next())/4294967296.;}
    };
    static double scalar(const V& v,Random& rng,double lo,double hi) {
        if(v.IsArray()) {
            need(v.Size()==2,"PREPARE_SCALAR_RANGE");double a=number(v[0],lo,hi),b=number(v[1],lo,hi);
            need(a<=b,"PREPARE_SCALAR_RANGE_ORDER");return a+(b-a)*rng.uniform();
        }
        return number(v,lo,hi);
    }
    template<class T> static void bits(std::string& out,T value) {
        static_assert(sizeof(T)==2||sizeof(T)==4||sizeof(T)==8);
        uint64_t u=0;
        if constexpr(sizeof(T)==2){uint16_t n;std::memcpy(&n,&value,2);u=n;}
        if constexpr(sizeof(T)==4){uint32_t n;std::memcpy(&n,&value,4);u=n;}
        if constexpr(sizeof(T)==8)std::memcpy(&u,&value,8);
        // Copy into an integer of the SAME width before widening, then emit
        // explicit little-endian wire independent of native byte order.
        for(size_t i=0;i<sizeof(T);++i)out.push_back(char((u>>(8*i))&255));
    }
    static V hex(const std::string& bytes,A& a) {
        static constexpr char digits[]="0123456789abcdef";std::string out;out.reserve(bytes.size()*2);
        for(unsigned char x:bytes){out.push_back(digits[x>>4]);out.push_back(digits[x&15]);}
        return V(out.data(),rapidjson::SizeType(out.size()),a);
    }
    static std::vector<Key> keys(const V& v,size_t max,double lo,double hi) {
        need(v.IsArray()&&v.Size()<=max,"PREPARE_CURVE_BUDGET");std::vector<Key> result;double prev=-1;
        for(auto& k:v.GetArray()) {
            need(k.IsArray()&&k.Size()==2,"PREPARE_CURVE_KEY");double t=number(k[0],0,1);
            need(t>prev,"PREPARE_CURVE_ORDER");prev=t;result.push_back({t,number(k[1],lo,hi)});
        }return result;
    }
    static V batch(const V& node,const V& materials,uint64_t seed,size_t ordinal,A& a,size_t& total,bool viewProfile,bool emitterProfile,bool modifierProfile) {
        fields(node,{"id","op","shape","count","distribution","center","spread","size","materials","motion",
            "aspect","alignment","plane_normal","plane_up","size_over_life","rotation","angular_velocity","instance_tint"});
        bool spin=node.HasMember("rotation")||node.HasMember("angular_velocity");
        need(!spin||modifierProfile,"PREPARE_ROTATION_REQUIRES_MODIFIERS_V4");
        need(text(get(node,"op"))=="scatter"&&text(get(node,"shape"))=="sprite","PREPARE_REPRESENTATION_UNSUPPORTED");
        const std::string alignment=text(get(node,"alignment"));
        bool camera=alignment=="camera";
        need(alignment=="plane"||(camera&&viewProfile),"PREPARE_DYNAMIC_CAMERA_REQUIRES_SPRITE_V2");
        const auto& num=get(node,"count");need(num.IsUint()&&num.GetUint()>=1&&num.GetUint()<=128,"PREPARE_POPULATION_BUDGET");
        size_t count=num.GetUint();
        const auto& names=get(node,"materials");need(names.IsArray()&&names.Size()==1,"PREPARE_SINGLE_MATERIAL_PROFILE");
        std::string material=text(names[0]);need(materials.IsObject()&&materials.HasMember(material.c_str()),"PREPARE_MATERIAL_MISSING");
        const auto& m=materials[material.c_str()];const auto& sprite=get(m,"sprite");
        need(!camera||(!node.HasMember("plane_normal")&&!node.HasMember("plane_up")),"PREPARE_CAMERA_PLANE_FIELDS_CONFLICT");
        // Camera packets store canonical XY offsets in native space. These
        // external Z-up axes become native +Z normal,+Y up after axis mapping.
        Vec normal=camera?Vec{0,-1,0}:unit(vector(get(node,"plane_normal")));
        Vec up=camera?Vec{0,0,1}:vector(get(node,"plane_up"));
        double projection=0;for(int k=0;k<3;k++)projection+=up[k]*normal[k];
        for(int k=0;k<3;k++)up[k]-=projection*normal[k];up=unit(up);Vec right=cross(up,normal);
        Vec center=vector(get(node,"center")),spread=vector(get(node,"spread"),0,10000);
        Vec aspect=node.HasMember("aspect")?vector(node["aspect"],.00001,100):Vec{1,1,1};
        need(aspect[2]==1,"PREPARE_PLANAR_ASPECT_Z");
        const auto& motion=get(node,"motion");fields(motion,{"birth","life","velocity","gravity","drag","emission","velocity_spread","radial_speed"});
        bool variedVelocity=motion.HasMember("velocity_spread")||motion.HasMember("radial_speed");
        need(!variedVelocity||modifierProfile,"PREPARE_VELOCITY_REQUIRES_MODIFIERS_V4");
        bool rate=false;double rateHz=0,emissionStart=0,emissionEnd=0;
        if(motion.HasMember("emission")) {
            need(emitterProfile,"PREPARE_EMISSION_REQUIRES_EMITTER_V3");
            const auto& e=motion["emission"];fields(e,{"mode","rate_hz"});
            need(text(get(e,"mode"))=="rate","PREPARE_EMISSION_MODE");
            rateHz=number(get(e,"rate_hz"),.00001,1000);
            const auto& window=get(motion,"birth");need(window.IsArray()&&window.Size()==2,"PREPARE_RATE_WINDOW");
            emissionStart=number(window[0],0,30);emissionEnd=number(window[1],0,30);
            need(emissionEnd>emissionStart,"PREPARE_RATE_WINDOW_ORDER");
            // Explicit SOLUM integral-rate contract: no particle at activation;
            // birth i occurs at start+(i+1)/Hz,including an exact stop boundary.
            // Count is a cold capacity for this declared profile,not a request
            // to invent random births. Never truncate excess emissions.
            double cycles=(emissionEnd-emissionStart)*rateHz;
            double tolerance=1e-10*std::max(1.,std::abs(cycles));
            double emitted=std::floor(cycles+tolerance);
            need(emitted>=1,"PREPARE_RATE_EMPTY_WINDOW");
            need(emitted<=double(count),"PREPARE_RATE_CAPACITY_EXCEEDED");
            count=size_t(emitted);rate=true;
        }
        total+=count;need(total<=128,"PREPARE_TOTAL_POPULATION_BUDGET");
        Vec velocity=motion.HasMember("velocity")?vector(motion["velocity"]):Vec{};
        Vec velocitySpread=motion.HasMember("velocity_spread")?vector(motion["velocity_spread"],0,1000):Vec{};
        Vec gravity=motion.HasMember("gravity")?vector(motion["gravity"]):Vec{};
        double drag=motion.HasMember("drag")?number(motion["drag"],0,100):0;
        Random rng(seed+ordinal*1009ULL);
        // Independent optional stream: enabling velocity variation must not
        // resample positions,life,size,spin or subsequent particles' identities.
        Random velocityRng((seed+ordinal*1009ULL)^0xd1b54a32d192ed03ULL);
        std::vector<ParticleBirth> births;
        std::vector<float> vertices;std::vector<uint16_t> indices;std::vector<uint32_t> owners;
        const std::string distribution=text(get(node,"distribution"));
        need(distribution=="box"||distribution=="sphere","PREPARE_DISTRIBUTION_UNSUPPORTED");
        for(size_t i=0;i<count;i++) {
            Vec p=center;
            // Fixed draw order:3position draws,birth if range,life if range,size if range.
            double x=rng.uniform(),y=rng.uniform(),z=rng.uniform();
            if(distribution=="box")for(int k=0;k<3;k++)p[k]+=((k==0?x:k==1?y:z)*2-1)*spread[k];
            else {double h=2*x-1,phi=6.2831853071795864769*y,r=std::cbrt(z),q=std::sqrt(std::max(0.,1-h*h));
                p[0]+=r*q*std::cos(phi)*spread[0];p[1]+=r*q*std::sin(phi)*spread[1];p[2]+=r*h*spread[2];}
            ParticleBirth birth{};birth.birth=rate?std::min(emissionEnd,emissionStart+double(i+1)/rateHz)
                :scalar(get(motion,"birth"),rng,0,30);
            birth.life=scalar(get(motion,"life"),rng,.00001,30);birth.size=scalar(get(node,"size"),rng,0,1000);birth.drag=drag;
            if(node.HasMember("rotation"))birth.rotation=scalar(node["rotation"],rng,-10000,10000);
            if(node.HasMember("angular_velocity"))birth.angularVelocity=scalar(node["angular_velocity"],rng,-10000,10000);
            need(birth.birth+birth.life<=30+1e-9,"PREPARE_LIFETIME_RANGE");
            Vec initialVelocity=velocity;
            if(variedVelocity) {
                for(int k=0;k<3;k++)if(velocitySpread[k]!=0)
                    initialVelocity[k]+=(2*velocityRng.uniform()-1)*velocitySpread[k];
                if(motion.HasMember("radial_speed")) {
                    double speed=scalar(motion["radial_speed"],velocityRng,-1000,1000);
                    Vec direction{};double length2=0;
                    for(int k=0;k<3;k++){direction[k]=p[k]-center[k];length2+=direction[k]*direction[k];}
                    if(length2>1e-20)for(double& d:direction)d/=std::sqrt(length2);
                    else {
                        // At a point source the radial direction is undefined:
                        // explicit uniform sphere sampling,not an arbitrary axis.
                        double h=2*velocityRng.uniform()-1,phi=6.2831853071795864769*velocityRng.uniform();
                        double q=std::sqrt(std::max(0.,1-h*h));direction={q*std::cos(phi),q*std::sin(phi),h};
                    }
                    for(int k=0;k<3;k++)initialVelocity[k]+=direction[k]*speed;
                }
            }
            p=axis(p);auto v=axis(initialVelocity),g=axis(gravity);
            for(int k=0;k<3;k++){birth.position[k]=p[k];birth.velocity[k]=v[k];birth.gravity[k]=g[k];}births.push_back(birth);
            const double uv[4][2]={{0,0},{1,0},{1,1},{0,1}};
            auto n=axis(normal);
            for(int j=0;j<4;j++) {
                Vec local{};for(int k=0;k<3;k++)local[k]=(uv[j][0]-.5)*aspect[0]*right[k]+(.5-uv[j][1])*aspect[1]*up[k];
                local=axis(local);for(double d:local)vertices.push_back(float(d));
                vertices.push_back(float(uv[j][0]));vertices.push_back(float(uv[j][1]));
                for(double d:n)vertices.push_back(float(d));owners.push_back(uint32_t(i));
            }
            // UV top-left winding agrees with declared +normal.
            for(uint16_t j:{uint16_t(0),uint16_t(2),uint16_t(1),uint16_t(0),uint16_t(3),uint16_t(2)})indices.push_back(uint16_t(i*4+j));
        }
        std::vector<Key> sizes,alphas;std::vector<ParticleColorKey> colors;
        if(node.HasMember("size_over_life"))sizes=keys(node["size_over_life"],32,0,10000);
        if(sprite.HasMember("over_life")) {
            const auto& over=sprite["over_life"];fields(over,{"colors","alphas"});
            if(over.HasMember("alphas"))alphas=keys(over["alphas"],8,0,1);
            if(over.HasMember("colors")) {
                const auto& rows=over["colors"];need(rows.IsArray()&&rows.Size()<=8,"PREPARE_COLOR_BUDGET");double prev=-1;
                for(auto& row:rows.GetArray()) {
                    need(row.IsArray()&&row.Size()==3,"PREPARE_COLOR_KEY");double t=number(row[0],0,1);need(t>prev,"PREPARE_COLOR_ORDER");prev=t;
                    auto rgb=vector(row[1],0,1);colors.push_back({t,rgb[0],rgb[1],rgb[2],number(row[2],0,100)});
                }
            }
        }
        ParticleFade fade;
        if(sprite.HasMember("fade")) {
            const auto& f=sprite["fade"];fields(f,{"fade_in","fade_out"});
            for(auto name:{"fade_in","fade_out"})if(f.HasMember(name)) {
                const auto& value=f[name];fields(value,{"seconds","angles"});
                double seconds=number(get(value,"seconds"),0,30);const auto& angles=get(value,"angles");
                need(angles.IsArray()&&angles.Size()==2,"PREPARE_FADE_ANGLES");
                double start=number(angles[0],-89,89),end=number(angles[1],-89,89);
                if(std::string(name)=="fade_in"){fade.inSeconds=seconds;fade.inStartAngle=start;fade.inEndAngle=end;}
                else {fade.outSeconds=seconds;fade.outStartAngle=start;fade.outEndAngle=end;}
            }
        }
        ParticleGeometry geometry;
        need(geometry.prepare(births.data(),count,vertices.data(),count*4,indices.data(),indices.size(),owners.data(),true,
             {sizes.data(),sizes.size()},colors.data(),colors.size(),alphas.data(),alphas.size(),fade,camera)==GeometryError::OK,"PREPARE_EXISTING_EXECUTOR_REJECTED");
        std::vector<double> data{camera?2.:1.,double(count),double(sizes.size()),double(colors.size()),double(alphas.size())};
        for(auto& b:births){data.insert(data.end(),{b.birth,b.life,b.size,b.drag});for(double x:b.position)data.push_back(x);
            for(double x:b.velocity)data.push_back(x);for(double x:b.gravity)data.push_back(x);}
        for(auto& k:sizes)data.insert(data.end(),{k.time,k.value});
        for(auto& k:colors)data.insert(data.end(),{k.time,k.r,k.g,k.b,k.intensity});
        for(auto& k:alphas)data.insert(data.end(),{k.time,k.value});
        data.insert(data.end(),{fade.inSeconds,fade.inStartAngle,fade.inEndAngle,fade.outSeconds,fade.outStartAngle,fade.outEndAngle});
        if(spin)for(const auto& b:births)data.insert(data.end(),{b.rotation,b.angularVelocity});
        std::string packet=spin?"SVXPART4":camera?"SVXPART3":"SVXPART2",mesh="SVXMESH2";
        bits(packet,uint32_t(count*4));bits(packet,uint32_t(indices.size()));bits(packet,uint32_t(data.size()));
        for(double x:data)bits(packet,x);for(auto x:owners)bits(packet,x);for(auto x:indices)bits(packet,x);
        bits(mesh,uint32_t(2));bits(mesh,uint32_t(count*4));bits(mesh,uint32_t(indices.size()));bits(mesh,uint32_t(8));
        for(float x:vertices)bits(mesh,x);for(auto x:indices)bits(mesh,x);
        V result(rapidjson::kObjectType);result.AddMember("layer",V(get(node,"id"),a),a);
        result.AddMember("material",V(material.c_str(),a),a);result.AddMember("particles",uint32_t(count),a);
        result.AddMember("packet_hex",hex(packet,a),a);result.AddMember("base_mesh_hex",hex(mesh,a),a);
        result.AddMember("position_space","SOLUM_Y_UP_METRES_FROM_AUTHORED_Z_UP",a);
        result.AddMember("packet_kind","PARTICLE_BIRTHS",a);return result;
    }
public:
    static const char* prepare(const std::string& raw,std::string& output) {
        std::string lowered;if(auto reason=SourceDocument::lowerSemantic(raw,lowered))return reason;
        try {
            rapidjson::Document doc;doc.Parse(lowered.data(),lowered.size());auto& a=doc.GetAllocator();
            const auto& recipe=get(doc,"recipe");const auto& provenance=get(get(get(recipe,"provenance"),"construction"),"input_provenance");
            std::string generator=text(get(provenance,"particle_generator"));
            bool modifierProfile=generator=="solum.pcg32-modifiers/v4";
            bool emitterProfile=generator=="solum.pcg32-emitter/v3"||modifierProfile;
            bool viewProfile=generator=="solum.pcg32-sprite/v2"||emitterProfile;
            need(viewProfile||generator=="solum.pcg32-plane-sprite/v1","PREPARE_GENERATOR_VERSION_REQUIRED");
            need(get(recipe,"lights").IsArray()&&recipe["lights"].Empty(),"PREPARE_LIGHT_ASSEMBLY_NOT_CONNECTED");
            const auto& nodes=get(recipe,"nodes");need(nodes.IsArray()&&nodes.Size()>=1&&nodes.Size()<=16,"PREPARE_LAYER_BUDGET");
            const auto& seed=get(recipe,"seed");need(seed.IsUint(),"PREPARE_SEED");
            V batches(rapidjson::kArrayType);size_t total=0,ordinal=0;
            for(const auto& node:nodes.GetArray())batches.PushBack(batch(node,get(recipe,"materials"),seed.GetUint(),ordinal++,a,total,viewProfile,emitterProfile,modifierProfile),a);
            doc.AddMember("prepared_batches",batches,a);
            doc.AddMember("generator",V(generator.c_str(),a),a);
            rapidjson::StringBuffer buffer;rapidjson::Writer<rapidjson::StringBuffer> writer(buffer);
            need(doc.Accept(writer)&&buffer.GetSize()<=1024*1024,"PREPARE_OUTPUT_BUDGET");
            output.assign(buffer.GetString(),buffer.GetSize());return nullptr;
        }catch(const Reject& r){return r.reason;}
        catch(...){return "PREPARE_NATIVE_STORAGE";}
    }
};
}
