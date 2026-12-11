// Bounded P2 Android Jolt adapter. It is intentionally independent of Filament/Vulkan.
// Jolt 5.3.0 integration follows its MIT HelloWorld lifecycle/filter pattern; no custom solver.
#include <jni.h>

#include <Jolt/Jolt.h>
#include <Jolt/RegisterTypes.h>
#include <Jolt/Core/Factory.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Core/JobSystemSingleThreaded.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include "../../apps/engine/src/main/cpp/matter/SolumMatterFluid.h"
#include "../../apps/engine/src/main/cpp/physics/SolumJoltDeformablePanel.h"
#include "../../apps/engine/src/main/cpp/physics/SolumJoltFractureSlab.h"
#include "../../apps/engine/src/main/cpp/physics/SolumJoltSpatialQueries.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <cstdint>
#include <limits>
#include <memory>
#include <mutex>
#include <unordered_map>
#include <utility>
#include <vector>

using namespace JPH;

namespace {
constexpr int kStatic = 0;
constexpr int kDynamic = 1;
constexpr int kKinematic = 2;
constexpr int kContactBegin = 0;
constexpr int kContactStay = 1;
constexpr int kContactEnd = 2;

class Broad final : public BroadPhaseLayerInterface {
public:
    uint GetNumBroadPhaseLayers() const override { return 2; }
    BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer layer) const override {
        return BroadPhaseLayer((uint8)layer);
    }
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    const char *GetBroadPhaseLayerName(BroadPhaseLayer) const override { return "solum_p2"; }
#endif
};

class Pair final : public ObjectLayerPairFilter {
public:
    bool ShouldCollide(ObjectLayer first, ObjectLayer second) const override {
        return first == 1 || second == 1;
    }
};

class VsBroad final : public ObjectVsBroadPhaseLayerFilter {
public:
    bool ShouldCollide(ObjectLayer layer, BroadPhaseLayer broad) const override {
        return layer == 1 || broad.GetValue() == 1;
    }
};

struct ContactRecord {
    int phase = kContactBegin;
    uint64_t tick = 0;
    uint32_t first = 0;
    uint64_t first_generation = 0;
    uint32_t second = 0;
    uint64_t second_generation = 0;
    float point[3] = {0, 0, 0};
    float normal[3] = {0, 1, 0};
    float impulse = std::numeric_limits<float>::quiet_NaN();
};

struct Entry {
    BodyID id;
    uint64_t generation = 0;
    int kind = kStatic;
    Vec3 half_extents = Vec3::sZero();
    bool buoyant = false;
    double envelope_volume = 0, mass = 0;
};

class World;

class Contacts final : public ContactListener {
public:
    explicit Contacts(World &world) : world_(world) {}
    void OnContactAdded(const Body &, const Body &, const ContactManifold &,
        ContactSettings &) override;
    void OnContactPersisted(const Body &, const Body &, const ContactManifold &,
        ContactSettings &) override;
    void OnContactRemoved(const SubShapeIDPair &) override;
private:
    World &world_;
};

class World final {
public:
    ~World(){for(auto &entry:fractures)entry.second->close(physics);}
    World() : listener(*this), temp(4 * 1024 * 1024), jobs(1024) {
        physics.Init(64, 0, 128, 128, broad, vs_broad, pairs);
        physics.SetContactListener(&listener);
        physics.SetGravity(Vec3(0, -9.81f, 0));
        ready = true;
    }

    bool createBox(int kind, float hx, float hy, float hz, double mass, float friction,
        float restitution, RVec3Arg position, QuatArg rotation, uint32_t &raw, uint64_t &gen) {
        if (!ready || !finite(hx) || !finite(hy) || !finite(hz) || hx <= 0 || hy <= 0 || hz <= 0
            || !finite(friction) || friction < 0 || friction > 1 || !finite(restitution)
            || restitution < 0 || restitution > 1) return false;
        EMotionType motion;
        ObjectLayer layer;
        EActivation activation;
        if (kind == kDynamic) {
            if (!std::isfinite(mass) || mass < std::numeric_limits<float>::min()
                || !std::isfinite(static_cast<float>(mass))) return false;
            motion = EMotionType::Dynamic; layer = 1; activation = EActivation::Activate;
        } else if (kind == kKinematic) {
            motion = EMotionType::Kinematic; layer = 1; activation = EActivation::DontActivate;
        } else if (kind == kStatic) {
            motion = EMotionType::Static; layer = 0; activation = EActivation::DontActivate;
        } else {
            return false;
        }
        BodyCreationSettings settings(new BoxShape(Vec3(hx, hy, hz)), position, rotation,
            motion, layer);
        settings.mFriction = friction;
        settings.mRestitution = restitution;
        if (kind == kDynamic) {
            settings.mOverrideMassProperties = EOverrideMassProperties::CalculateInertia;
            settings.mMassPropertiesOverride.mMass = (float)mass;
        }
        BodyID id = physics.GetBodyInterface().CreateAndAddBody(settings, activation);
        if (id.IsInvalid()) return false;
        raw = id.GetIndexAndSequenceNumber();
        uint32_t index = id.GetIndex();
        gen = ++next_generation_by_index[index];
        entries.emplace(raw, Entry {id, gen, kind, Vec3(hx,hy,hz),false,0,mass});
        return true;
    }

    bool destroy(uint32_t raw, uint64_t generation) {
        auto it = entries.find(raw);
        if (it == entries.end() || it->second.generation != generation) return false;
        BodyInterface &bodies = physics.GetBodyInterface();
        bodies.RemoveBody(it->second.id);
        bodies.DestroyBody(it->second.id);
        panels.erase(raw);
        for(auto &event:launches)if(event.raw==raw&&event.generation==generation)event.fired=true;
        entries.erase(it);
        erase_contact_cache(raw);
        return true;
    }

    bool step(float delta) {
        if (!ready || delta != 1.0f / 60.0f) return false;
        for(auto &event:launches)if(!event.fired&&event.at<=tick+1){
            auto it=entries.find(event.raw);event.fired=true;
            if(it!=entries.end()&&it->second.generation==event.generation){
                auto &b=physics.GetBodyInterface();
                b.SetPositionRotationAndVelocity(it->second.id,event.position,event.rotation,event.velocity,Vec3::sZero());
                b.ActivateBody(it->second.id);
            }
        }
        // Native fixed-step ownership: no per-body JNI, temporary arrays or heap work.
        if (fluid_enabled) {
            BodyInterface &bodies=physics.GetBodyInterface();
            for (const auto &pair:entries) {
                const Entry &entry=pair.second;
                if (!entry.buoyant) continue;
                float factor=static_cast<float>(solum::matter::buoyancy_factor(
                    fluid.density_kg_m3,entry.envelope_volume,entry.mass));
                const auto p=bodies.GetCenterOfMassPosition(entry.id);
                const auto water=solum::matter::sample_surface(fluid,fluid_surface,p.GetX(),p.GetZ(),double(tick)/60,&fluid_bed);
                if(!water.inside)continue;
                bodies.ApplyBuoyancyImpulse(entry.id,RVec3(p.GetX(),water.height,p.GetZ()),
                    Vec3(water.nx,water.ny,water.nz),factor,fluid.linear_drag,fluid.angular_drag,
                    Vec3(water.vx,water.vy,water.vz),physics.GetGravity(),delta);
            }
        }
        ++tick;
        if(physics.Update(delta, 1, &temp, &jobs)!=EPhysicsUpdateError::None)return false;
        for(auto &entry:panels)entry.second->update(physics,delta);
        for(auto &entry:fractures)entry.second->commit(physics);
        return true;
    }
    uint64_t create_fracture(const solum::matter::fracture::Profile&p,double width,double height,RVec3Arg origin,uint32_t seed){
        if(!ready||!fractures.empty())return 0; // one bounded fracture parent per World for now.
        auto object=std::make_unique<solum::physics::JoltFractureSlab>(p,width,height,origin,seed);
        if(!object->create(physics))return 0;
        uint64_t id=++nextFracture;fractures.emplace(id,std::move(object));return id;
    }
    bool fracture_buffer(uint64_t id,float*out,size_t floats){
        auto it=fractures.find(id);return it!=fractures.end()&&it->second->write(physics,out,floats);
    }
    bool fracture_statistics(uint64_t id,double*out){
        auto it=fractures.find(id);if(it==fractures.end())return false;it->second->statistics(physics,out);return true;
    }
    bool box_buffer(uint32_t raw,uint64_t generation,float*out,size_t floats){
        auto it=entries.find(raw);if(it==entries.end()||it->second.generation!=generation||floats!=36*7)return false;
        const Vec3 h=it->second.half_extents;if(h.ReduceMin()<=0)return false;
        BodyLockRead lock(physics.GetBodyLockInterface(),it->second.id);if(!lock.Succeeded())return false;
        auto world=lock.GetBody().GetWorldTransform();auto rotation=lock.GetBody().GetRotation();size_t cursor=0;
        for(Vec3 n:{Vec3::sAxisX(),-Vec3::sAxisX(),Vec3::sAxisY(),-Vec3::sAxisY(),Vec3::sAxisZ(),-Vec3::sAxisZ()}){
            Vec3 u=n.Cross(std::abs(n.GetZ())>.5f?Vec3::sAxisY():Vec3::sAxisZ()).Normalized(),v=n.Cross(u);
            Vec3 center=n*n.Abs().Dot(h);u*=u.Abs().Dot(h);v*=v.Abs().Dot(h);
            Vec3 corner[]={center-u-v,center+u-v,center+u+v,center-u+v};
            auto q=rotation*Quat::sFromTo(Vec3::sAxisZ(),n);if(q.GetW()<0)q=-q;
            q=Quat(q.GetX(),q.GetY(),q.GetZ(),std::max(q.GetW(),1e-6f)).Normalized();
            for(unsigned c:{0u,1u,2u,0u,2u,3u}){auto p=world*corner[c];
                out[cursor++]=p.GetX();out[cursor++]=p.GetY();out[cursor++]=p.GetZ();
                out[cursor++]=q.GetX();out[cursor++]=q.GetY();out[cursor++]=q.GetZ();out[cursor++]=q.GetW();
            }
        }return true;
    }
    bool destroy_fracture(uint64_t id){
        auto it=fractures.find(id);if(it==fractures.end())return false;it->second->close(physics);fractures.erase(it);return true;
    }

    bool create_panel(const solum::matter::DeformationProfile& material,unsigned cells,float width,
            RVec3Arg origin,uint32_t &raw,uint64_t &generation,bool separable=true){
        if(!ready||panels.size()>=6)return false;
        auto panel=std::make_unique<solum::physics::JoltDeformablePanel>(material,cells,width,separable);
        panel->settings->mVertexRadius=.015f;
        SoftBodyCreationSettings config(panel->settings,origin,Quat::sIdentity(),1);
        config.mUpdatePosition=false;config.mAllowSleeping=false;config.mNumIterations=10;
        config.mLinearDamping=1.2f;config.mMaxLinearVelocity=40;
        config.mFriction=.4f;config.mRestitution=0;
        BodyID id=physics.GetBodyInterface().CreateAndAddSoftBody(config,EActivation::Activate);
        if(id.IsInvalid())return false;
        raw=id.GetIndexAndSequenceNumber();generation=++next_generation_by_index[id.GetIndex()];
        panel->id=id;
        entries.emplace(raw,Entry{id,generation,3,Vec3::sZero(),false,0,panel->mass});
        panels.emplace(raw,std::move(panel));return true;
    }
    bool queue_launch(uint32_t raw,uint64_t generation,RVec3Arg p,QuatArg q,Vec3Arg impulse,uint64_t at){
        auto it=entries.find(raw);
        if(it==entries.end()||it->second.generation!=generation||it->second.kind!=kDynamic
            ||at<=tick||at>tick+60000
            ||!std::isfinite(impulse.GetX())||!std::isfinite(impulse.GetY())||!std::isfinite(impulse.GetZ()))return false;
        Vec3 velocity=impulse/float(it->second.mass);
        if(!std::isfinite(velocity.LengthSq())||velocity.Length()>100)return false;
        Launch event{raw,generation,at,p,q,velocity,false};
        for(auto &old:launches)if(old.fired){old=event;return true;}
        if(launches.size()>=32)return false;
        launches.push_back(event);return true;
    }
    solum::physics::JoltDeformablePanel* panel_for(uint32_t raw,uint64_t generation){
        auto e=entries.find(raw);auto p=panels.find(raw);
        return e!=entries.end()&&e->second.generation==generation&&p!=panels.end()?p->second.get():nullptr;
    }
    bool panel_buffer(uint32_t raw,uint64_t generation,float* data,size_t floats){
        auto p=panel_for(raw,generation);return p&&p->write_vertices(physics,data,floats);
    }
    bool panel_stats(uint32_t raw,uint64_t generation,double* data){
        auto p=panel_for(raw,generation);return p&&p->statistics(physics,data);
    }

    bool set_fluid(bool enabled,double y,double density,float linear,float angular) {
        try {
            solum::matter::FluidPlane proposed {y,density,linear,angular};
            solum::matter::validate(proposed);
            for (const auto &pair:entries) if(pair.second.buoyant)
                solum::matter::buoyancy_factor(density,pair.second.envelope_volume,pair.second.mass);
            fluid=proposed;fluid_surface={};fluid_bed={};fluid_enabled=enabled;return true;
        }catch(const std::exception&){return false;}
    }
    bool set_fluid_surface(const double* v,int count) {
        try {
            if(!fluid_enabled)return false;
            solum::matter::FluidSurface proposed{true,v[0],v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8],v[9],v[10]};
            if(count>=12){
                if(!std::isfinite(v[11])||(v[11]!=0&&v[11]!=1&&v[11]!=2))return false;
                proposed.wave_model=static_cast<int>(v[11]);
            }
            if(count==13)proposed.wind_radians=v[12];
            solum::matter::validate(proposed);
            fluid_surface=proposed;return true;
        }catch(const std::exception&){return false;}
    }
    bool set_fluid_bed(solum::matter::FluidBed proposed){
        try{
            if(!fluid_enabled)return false;
            solum::matter::validate(proposed);
            fluid_bed=std::move(proposed);return true;
        }catch(const std::exception&){return false;}
    }

    bool attach_buoyant_box(uint32_t raw,uint64_t generation,double density,float wall,
            bool full,double contents_density) {
        auto it=entries.find(raw);
        if(it==entries.end()||it->second.generation!=generation||it->second.kind!=kDynamic)return false;
        try {
            Entry &entry=it->second;const Vec3 h=entry.half_extents;
            auto c=solum::matter::box_construction(h.GetX(),h.GetY(),h.GetZ(),density,wall,full,contents_density);
            solum::matter::buoyancy_factor(fluid.density_kg_m3,c.outer_volume_m3,c.mass_kg);
            BodyLockWrite lock(physics.GetBodyLockInterface(),entry.id);
            if(!lock.Succeeded())return false;
            MotionProperties *motion=lock.GetBody().GetMotionProperties();
            double actual_mass=1.0/double(motion->GetInverseMass());
            // Never silently change mass behind the author's FixtureSpec/document owner.
            if(!std::isfinite(actual_mass)||std::abs(actual_mass-c.mass_kg)>c.mass_kg*2e-5)return false;
            for(double inertia:c.inertia_kg_m2)
                if(!std::isfinite(static_cast<float>(inertia))||static_cast<float>(inertia)<=0)return false;
            MassProperties properties;properties.mMass=static_cast<float>(c.mass_kg);
            properties.mInertia=Mat44::sIdentity();
            properties.mInertia.SetDiagonal3(Vec3(c.inertia_kg_m2[0],c.inertia_kg_m2[1],c.inertia_kg_m2[2]));
            motion->SetMassProperties(EAllowedDOFs::All,properties);
            entry.buoyant=true;entry.envelope_volume=c.outer_volume_m3;entry.mass=c.mass_kg;
            return true;
        }catch(const std::exception&){return false;}
    }

    bool fluid_readback(uint32_t raw,uint64_t generation,double *out) {
        auto it=entries.find(raw);
        if(it==entries.end()||it->second.generation!=generation||!it->second.buoyant)return false;
        BodyLockRead lock(physics.GetBodyLockInterface(),it->second.id);
        if(!lock.Succeeded())return false;
        const Body &body=lock.GetBody();
        float total=0,submerged=0;Vec3 center=Vec3::sZero();
        const auto p=body.GetCenterOfMassPosition();
        const auto water=solum::matter::sample_surface(fluid,fluid_surface,p.GetX(),p.GetZ(),double(tick)/60,&fluid_bed);
        if(fluid_enabled&&water.inside)body.GetSubmergedVolume(RVec3(p.GetX(),water.height,p.GetZ()),
            Vec3(water.nx,water.ny,water.nz),total,submerged,center);
        RVec3 point=body.GetCenterOfMassPosition()+center;
        Vec3 v=body.GetLinearVelocity();
        out[0]=it->second.mass;out[1]=it->second.envelope_volume;out[2]=submerged;
        out[3]=point.GetX();out[4]=point.GetY();out[5]=point.GetZ();
        out[6]=v.GetX();out[7]=v.GetY();out[8]=v.GetZ();out[9]=body.GetAngularVelocity().Length();
        out[10]=double(tick);out[11]=fluid_enabled?solum::matter::buoyancy_factor(fluid.density_kg_m3,
            it->second.envelope_volume,it->second.mass):0;
        return true;
    }

    bool snapshot(uint32_t raw, uint64_t generation, RVec3 &position, Quat &rotation) {
        auto it = entries.find(raw);
        if (it == entries.end() || it->second.generation != generation) return false;
        physics.GetBodyInterface().GetPositionAndRotation(it->second.id, position, rotation);
        return finite(position.GetX()) && finite(position.GetY()) && finite(position.GetZ())
            && finite(rotation.GetX()) && finite(rotation.GetY()) && finite(rotation.GetZ())
            && finite(rotation.GetW());
    }

    bool properties(uint32_t raw, uint64_t generation,
        double &mass, double &friction, double &restitution) {
        auto it = entries.find(raw);
        if (it == entries.end() || it->second.generation != generation) return false;
        BodyLockRead lock(physics.GetBodyLockInterface(), it->second.id);
        if (!lock.Succeeded()) return false;
        const Body &body = lock.GetBody();
        const MotionProperties *motion = body.GetMotionProperties();
        mass = motion != nullptr && motion->GetInverseMass() > 0.0f
            ? 1.0 / double(motion->GetInverseMass()) : 0.0;
        friction = body.GetFriction();
        restitution = body.GetRestitution();
        return std::isfinite(mass) && std::isfinite(friction)
            && std::isfinite(restitution);
    }

    bool set_target(uint32_t raw, uint64_t generation, int expected_kind,
        RVec3Arg position, QuatArg rotation) {
        auto it = entries.find(raw);
        if (it == entries.end() || it->second.generation != generation
            || it->second.kind != expected_kind) return false;
        physics.GetBodyInterface().SetPositionAndRotation(
            it->second.id, position, rotation,
            expected_kind == kKinematic ? EActivation::Activate : EActivation::DontActivate);
        return true;
    }

    uint64_t generation_for(uint32_t raw) const {
        auto it = entries.find(raw);
        return it == entries.end() ? 0 : it->second.generation;
    }

    solum::physics::SpatialResult query(unsigned kind, Vec3Arg origin, Vec3Arg delta,
            Vec3Arg half, QuatArg rotation, unsigned mask, uint32_t excluded) {
        if (!ready) { solum::physics::SpatialResult result; result.status = 3; return result; }
        return solum::physics::spatialQuery(physics, kind, origin, delta, half, rotation, mask, excluded);
    }

    void record_contact(int phase, const Body &first, const Body &second,
        const ContactManifold &manifold) {
        for(auto &entry:fractures)entry.second->contact(first,second,manifold,tick);
        uint32_t first_raw = first.GetID().GetIndexAndSequenceNumber();
        uint32_t second_raw = second.GetID().GetIndexAndSequenceNumber();
        uint64_t first_gen = generation_for(first_raw);
        uint64_t second_gen = generation_for(second_raw);
        if (first_gen == 0 || second_gen == 0) return;
        ContactRecord record;
        record.phase = phase;
        record.tick = tick;
        record.first = first_raw;
        record.first_generation = first_gen;
        record.second = second_raw;
        record.second_generation = second_gen;
        RVec3 point = manifold.GetWorldSpaceContactPointOn1(0);
        Vec3 normal = manifold.mWorldSpaceNormal;
        record.point[0] = point.GetX(); record.point[1] = point.GetY(); record.point[2] = point.GetZ();
        record.normal[0] = normal.GetX(); record.normal[1] = normal.GetY(); record.normal[2] = normal.GetZ();
        // Contact callbacks occur before solve; Jolt does not provide an actual impulse here.
        record.impulse = std::numeric_limits<float>::quiet_NaN();
        contacts.push_back(record);
        contact_cache[pair_key(first_raw, second_raw)] = record;
    }

    void record_removed(const SubShapeIDPair &pair) {
        uint32_t first_raw = pair.GetBody1ID().GetIndexAndSequenceNumber();
        uint32_t second_raw = pair.GetBody2ID().GetIndexAndSequenceNumber();
        auto it = contact_cache.find(pair_key(first_raw, second_raw));
        if (it == contact_cache.end()) return;
        ContactRecord record = it->second;
        record.phase = kContactEnd;
        record.tick = tick;
        contacts.push_back(record);
        contact_cache.erase(it);
    }

    std::vector<ContactRecord> drain_contacts() {
        std::vector<ContactRecord> result;
        result.swap(contacts);
        return result;
    }

    bool ready = false;
    uint64_t tick = 0;

private:
    struct Launch{uint32_t raw;uint64_t generation,at;RVec3 position;Quat rotation;Vec3 velocity;bool fired;};
    std::vector<Launch> launches;
    uint64_t nextFracture=0;
    std::unordered_map<uint64_t,std::unique_ptr<solum::physics::JoltFractureSlab>> fractures;
    std::unordered_map<uint32_t,std::unique_ptr<solum::physics::JoltDeformablePanel>> panels;
    solum::matter::FluidPlane fluid;
    solum::matter::FluidSurface fluid_surface;
    solum::matter::FluidBed fluid_bed;
    bool fluid_enabled=false;
    static bool finite(float value) { return std::isfinite(value); }
    static uint64_t pair_key(uint32_t first, uint32_t second) {
        uint32_t low = std::min(first, second);
        uint32_t high = std::max(first, second);
        return (uint64_t(low) << 32) | uint64_t(high);
    }
    void erase_contact_cache(uint32_t raw) {
        for (auto it = contact_cache.begin(); it != contact_cache.end();) {
            uint32_t low = uint32_t(it->first >> 32);
            uint32_t high = uint32_t(it->first);
            if (low == raw || high == raw) it = contact_cache.erase(it); else ++it;
        }
    }

    Broad broad;
    Pair pairs;
    VsBroad vs_broad;
    Contacts listener;
    TempAllocatorImpl temp;
    JobSystemSingleThreaded jobs;
    PhysicsSystem physics;
    std::unordered_map<uint32_t, Entry> entries;
    std::unordered_map<uint32_t, uint64_t> next_generation_by_index;
    std::unordered_map<uint64_t, ContactRecord> contact_cache;
    std::vector<ContactRecord> contacts;
};

void Contacts::OnContactAdded(const Body &first, const Body &second,
    const ContactManifold &manifold, ContactSettings &) {
    world_.record_contact(kContactBegin, first, second, manifold);
}

void Contacts::OnContactPersisted(const Body &first, const Body &second,
    const ContactManifold &manifold, ContactSettings &) {
    world_.record_contact(kContactStay, first, second, manifold);
}

void Contacts::OnContactRemoved(const SubShapeIDPair &pair) { world_.record_removed(pair); }

std::mutex g_jolt_mutex;
uint32_t g_world_count = 0;

bool acquire_jolt() {
    std::lock_guard<std::mutex> lock(g_jolt_mutex);
    if (g_world_count == 0) {
        RegisterDefaultAllocator();
        Factory::sInstance = new Factory;
        RegisterTypes();
    }
    ++g_world_count;
    return true;
}

void release_jolt() {
    std::lock_guard<std::mutex> lock(g_jolt_mutex);
    if (g_world_count == 0) return;
    --g_world_count;
    if (g_world_count == 0) {
        UnregisterTypes();
        delete Factory::sInstance;
        Factory::sInstance = nullptr;
    }
}

World *from_handle(jlong handle) { return reinterpret_cast<World *>(handle); }

bool copy_rigid(JNIEnv *env, jfloatArray matrix, RVec3 &position, Quat &rotation) {
    if (matrix == nullptr || env->GetArrayLength(matrix) != 16) return false;
    jfloat m[16];
    env->GetFloatArrayRegion(matrix, 0, 16, m);
    for (float value : m) if (!std::isfinite(value)) return false;
    if (std::abs(m[3]) > 0.0001f || std::abs(m[7]) > 0.0001f || std::abs(m[11]) > 0.0001f
        || std::abs(m[15] - 1.0f) > 0.0001f) return false;
    const float x2 = m[0] * m[0] + m[1] * m[1] + m[2] * m[2];
    const float y2 = m[4] * m[4] + m[5] * m[5] + m[6] * m[6];
    const float z2 = m[8] * m[8] + m[9] * m[9] + m[10] * m[10];
    const float xy = m[0] * m[4] + m[1] * m[5] + m[2] * m[6];
    const float xz = m[0] * m[8] + m[1] * m[9] + m[2] * m[10];
    const float yz = m[4] * m[8] + m[5] * m[9] + m[6] * m[10];
    if (std::abs(x2 - 1.0f) > 0.001f || std::abs(y2 - 1.0f) > 0.001f
        || std::abs(z2 - 1.0f) > 0.001f || std::abs(xy) > 0.001f
        || std::abs(xz) > 0.001f || std::abs(yz) > 0.001f) return false;
    float qx, qy, qz, qw;
    float trace = m[0] + m[5] + m[10];
    if (trace > 0.0f) {
        float s = std::sqrt(trace + 1.0f) * 2.0f;
        qw = 0.25f * s; qx = (m[6] - m[9]) / s; qy = (m[8] - m[2]) / s; qz = (m[1] - m[4]) / s;
    } else if (m[0] > m[5] && m[0] > m[10]) {
        float s = std::sqrt(1.0f + m[0] - m[5] - m[10]) * 2.0f;
        qw = (m[6] - m[9]) / s; qx = 0.25f * s; qy = (m[4] + m[1]) / s; qz = (m[8] + m[2]) / s;
    } else if (m[5] > m[10]) {
        float s = std::sqrt(1.0f + m[5] - m[0] - m[10]) * 2.0f;
        qw = (m[8] - m[2]) / s; qx = (m[4] + m[1]) / s; qy = 0.25f * s; qz = (m[9] + m[6]) / s;
    } else {
        float s = std::sqrt(1.0f + m[10] - m[0] - m[5]) * 2.0f;
        qw = (m[1] - m[4]) / s; qx = (m[8] + m[2]) / s; qy = (m[9] + m[6]) / s; qz = 0.25f * s;
    }
    position = RVec3(m[12], m[13], m[14]);
    rotation = Quat(qx, qy, qz, qw).Normalized();
    return true;
}

void write_rigid(float *m, RVec3Arg position, QuatArg q) {
    const float x = q.GetX(), y = q.GetY(), z = q.GetZ(), w = q.GetW();
    const float xx = x * x, yy = y * y, zz = z * z;
    const float xy = x * y, xz = x * z, yz = y * z;
    const float wx = w * x, wy = w * y, wz = w * z;
    m[0] = 1 - 2 * (yy + zz); m[1] = 2 * (xy + wz); m[2] = 2 * (xz - wy); m[3] = 0;
    m[4] = 2 * (xy - wz); m[5] = 1 - 2 * (xx + zz); m[6] = 2 * (yz + wx); m[7] = 0;
    m[8] = 2 * (xz + wy); m[9] = 2 * (yz - wx); m[10] = 1 - 2 * (xx + yy); m[11] = 0;
    m[12] = position.GetX(); m[13] = position.GetY(); m[14] = position.GetZ(); m[15] = 1;
}
solum::matter::DeformationProfile panel_profile(JNIEnv* env,jdoubleArray array){
    solum::matter::require(array&&env->GetArrayLength(array)==8,"PANEL_PROFILE_REQUIRED");
    double v[8];env->GetDoubleArrayRegion(array,0,8,v);
    solum::matter::DeformationProfile p{v[0],v[1],v[2],v[3],v[4],v[5],v[6],v[7]};
    solum::matter::validate(p);return p;
}
void panel_error(JNIEnv* env,const char* reason){
    if(env->ExceptionCheck())return;
    std::string message=std::string("OWNER=JoltDeformation;REASON_CODE=")+reason
        +";INPUT_STATE=panel_api;EXPECTED=valid_owned_SI_state;ACTUAL=rejected;ACTION_TAKEN=KEEP_SOURCE";
    jclass type=env->FindClass("java/lang/IllegalArgumentException");
    if(type){env->ThrowNew(type,message.c_str());env->DeleteLocalRef(type);}
}
solum::matter::fracture::Profile fracture_profile(JNIEnv*e,jdoubleArray array){
    solum::matter::require(array&&e->GetArrayLength(array)==6,"FRACTURE_PROFILE_REQUIRED");
    double v[6];e->GetDoubleArrayRegion(array,0,6,v);
    solum::matter::require(std::isfinite(v[4])&&v[4]>=0&&v[4]<=2&&v[4]==std::floor(v[4])&&
        std::isfinite(v[5])&&v[5]>=0&&v[5]<=1&&v[5]==std::floor(v[5]),"FRACTURE_PATTERN_REQUIRED");
    return {v[0],v[1],v[2],v[3],solum::matter::fracture::Pattern(unsigned(v[4])),solum::matter::fracture::Support(unsigned(v[5]))};
}
void fracture_error(JNIEnv*e,const char*reason){
    if(e->ExceptionCheck())return;
    std::string message=std::string("OWNER=JoltFracture;REASON_CODE=")+reason+
        ";INPUT_STATE=slab_api;EXPECTED=bounded_owned_SI_geometry;ACTUAL=rejected;ACTION_TAKEN=KEEP_SOURCE";
    auto type=e->FindClass("java/lang/IllegalArgumentException");if(type){e->ThrowNew(type,message.c_str());e->DeleteLocalRef(type);}
}
} // namespace

extern "C" JNIEXPORT jdoubleArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeFractureExample(JNIEnv*e,jclass,jint index){
    if(index<0||index>2){fracture_error(e,"EXAMPLE_INDEX");return nullptr;}
    auto p=solum::matter::fracture::examples[index];double v[]={p.density,p.thickness,p.threshold_j,p.grain_y_metric,double(p.pattern),double(p.support)};
    auto result=e->NewDoubleArray(6);if(result)e->SetDoubleArrayRegion(result,0,6,v);return result;
}
extern "C" JNIEXPORT jint JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeFractureVertexBudget(JNIEnv*,jclass){return solum::matter::fracture::kMaxRenderVertices;}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeCreateFracture(JNIEnv*e,jclass,jlong handle,jdoubleArray p,
        jfloat width,jfloat height,jfloat x,jfloat y,jfloat z,jint seed){
    try{
        auto w=from_handle(handle);solum::matter::require(w&&std::isfinite(x)&&std::isfinite(y)&&std::isfinite(z),"FRACTURE_WORLD_ORIGIN");
        return w->create_fracture(fracture_profile(e,p),width,height,RVec3(x,y,z),uint32_t(seed));
    }catch(const std::exception&x){fracture_error(e,x.what());return 0;}
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeFractureBuffer(JNIEnv*e,jclass,jlong handle,jlong id,jobject buffer){
    auto w=from_handle(handle);void*out=buffer?e->GetDirectBufferAddress(buffer):nullptr;auto size=buffer?e->GetDirectBufferCapacity(buffer):0;
    return w&&out&&size>0&&size%4==0&&w->fracture_buffer(id,(float*)out,size/4);
}
extern "C" JNIEXPORT jdoubleArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeFractureStats(JNIEnv*e,jclass,jlong handle,jlong id){
    auto w=from_handle(handle);double v[18];if(!w||!w->fracture_statistics(id,v))return nullptr;
    auto result=e->NewDoubleArray(18);if(result)e->SetDoubleArrayRegion(result,0,18,v);return result;
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeDestroyFracture(JNIEnv*,jclass,jlong handle,jlong id){
    auto w=from_handle(handle);return w&&w->destroy_fracture(id);
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeBoxBuffer(JNIEnv*e,jclass,jlong handle,jlong raw,jlong generation,jobject buffer){
    auto w=from_handle(handle);void*out=buffer?e->GetDirectBufferAddress(buffer):nullptr;auto size=buffer?e->GetDirectBufferCapacity(buffer):0;
    return w&&out&&size==36*28&&w->box_buffer(raw,generation,(float*)out,size/4);
}

extern "C" JNIEXPORT jdoubleArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativePanelExample(JNIEnv* e,jclass,jint index){
    if(index<0||index>=3){panel_error(e,"PANEL_EXAMPLE_INDEX");return nullptr;}
    const auto& p=solum::matter::kSheetExamples[index];
    double data[]={p.density,p.young_modulus,p.poisson,p.thickness,p.yield_strain,p.fracture_strain,p.plastic_rate,p.fracture_toughness};
    auto result=e->NewDoubleArray(8);if(result)e->SetDoubleArrayRegion(result,0,8,data);return result;
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeValidatePanel(JNIEnv* e,jclass,jdoubleArray profile,jint cells,jfloat width){
    try{panel_profile(e,profile);solum::matter::require(cells>=3&&cells<=12&&std::isfinite(width)&&width>=.5f&&width<=4,"PANEL_GRID_BUDGET");}
    catch(const std::exception& x){panel_error(e,x.what());}
}
static jlongArray create_panel_jni(JNIEnv* e,jlong handle,jdoubleArray profile,
        jint cells,jfloat width,jfloat x,jfloat y,jfloat z,bool separable){
    try{
        World* w=from_handle(handle);solum::matter::require(w,"WORLD_REQUIRED");
        solum::matter::require(std::isfinite(x)&&std::isfinite(y)&&std::isfinite(z),"PANEL_ORIGIN_INVALID");
        uint32_t raw;uint64_t gen;
        if(!w->create_panel(panel_profile(e,profile),cells,width,RVec3(x,y,z),raw,gen,separable))return nullptr;
        jlong data[]={jlong(raw),jlong(gen)};auto result=e->NewLongArray(2);
        if(result)e->SetLongArrayRegion(result,0,2,data);else w->destroy(raw,gen);return result;
    }catch(const std::exception& x){panel_error(e,x.what());return nullptr;}
}
extern "C" JNIEXPORT jlongArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeCreatePanel(JNIEnv* e,jclass,jlong handle,jdoubleArray profile,
        jint cells,jfloat width,jfloat x,jfloat y,jfloat z){return create_panel_jni(e,handle,profile,cells,width,x,y,z,true);}
extern "C" JNIEXPORT jlongArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeCreatePanelV2(JNIEnv* e,jclass,jlong handle,jdoubleArray profile,
        jint cells,jfloat width,jfloat x,jfloat y,jfloat z,jboolean separable){
    return create_panel_jni(e,handle,profile,cells,width,x,y,z,separable==JNI_TRUE);
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativePanelBuffer(JNIEnv* e,jclass,jlong handle,jlong raw,jlong gen,jobject buffer){
    auto w=from_handle(handle);void* data=buffer?e->GetDirectBufferAddress(buffer):nullptr;
    jlong size=buffer?e->GetDirectBufferCapacity(buffer):0;
    return w&&data&&size>0&&size%sizeof(float)==0&&w->panel_buffer(raw,gen,(float*)data,size/sizeof(float))?JNI_TRUE:JNI_FALSE;
}
extern "C" JNIEXPORT jdoubleArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativePanelStats(JNIEnv* e,jclass,jlong handle,jlong raw,jlong gen){
    auto w=from_handle(handle);double values[11];if(!w||!w->panel_stats(raw,gen,values))return nullptr;
    auto result=e->NewDoubleArray(11);if(result)e->SetDoubleArrayRegion(result,0,11,values);return result;
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeQueueLaunch(JNIEnv* e,jclass,jlong handle,jlong raw,jlong gen,
        jfloatArray matrix,jfloat ix,jfloat iy,jfloat iz,jlong at){
    auto w=from_handle(handle);RVec3 p;Quat q;
    return w&&copy_rigid(e,matrix,p,q)&&w->queue_launch(raw,gen,p,q,Vec3(ix,iy,iz),at)?JNI_TRUE:JNI_FALSE;
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeCreateWorld(JNIEnv *, jclass) {
    try {
        acquire_jolt();
        return reinterpret_cast<jlong>(new World());
    } catch (...) {
        release_jolt();
        return 0;
    }
}

extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeDestroyWorld(JNIEnv *, jclass, jlong handle) {
    World *world = from_handle(handle);
    if (world == nullptr) return;
    delete world;
    release_jolt();
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeIsReady(JNIEnv *, jclass, jlong handle) {
    World *world = from_handle(handle);
    return world != nullptr && world->ready ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jlongArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeCreateBoxBody(
    JNIEnv *env, jclass, jlong handle, jint kind, jfloat hx, jfloat hy, jfloat hz,
    jdouble mass, jfloat friction, jfloat restitution, jfloatArray matrix) {
    World *world = from_handle(handle);
    if (world == nullptr) return nullptr;
    RVec3 position;
    Quat rotation;
    if (!copy_rigid(env, matrix, position, rotation)) return nullptr;
    uint32_t raw = 0;
    uint64_t generation = 0;
    if (!world->createBox(kind, hx, hy, hz, mass, friction, restitution, position, rotation,
            raw, generation)) return nullptr;
    jlong values[2] = {jlong(raw), jlong(generation)};
    jlongArray result = env->NewLongArray(2);
    if (result != nullptr) env->SetLongArrayRegion(result, 0, 2, values);
    return result;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeDestroyBody(
    JNIEnv *, jclass, jlong handle, jlong raw, jlong generation) {
    World *world = from_handle(handle);
    return world != nullptr && world->destroy(uint32_t(raw), uint64_t(generation))
        ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeStep(
    JNIEnv *env, jclass, jlong handle, jfloat delta) {
    World *world = from_handle(handle);
    try{return world != nullptr && world->step(delta) ? JNI_TRUE : JNI_FALSE;}
    catch(const std::exception& error){panel_error(env,error.what());return JNI_FALSE;}
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeSetFluidPlane(
    JNIEnv *,jclass,jlong handle,jboolean enabled,jdouble y,jdouble density,jfloat linear,jfloat angular) {
    World *world=from_handle(handle);
    return world&&world->set_fluid(enabled,y,density,linear,angular)?JNI_TRUE:JNI_FALSE;
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeSetFluidSurface(
    JNIEnv *env,jclass,jlong handle,jdoubleArray parameters) {
    World *world=from_handle(handle);
    if(!world||!parameters)return JNI_FALSE;
    const auto count=env->GetArrayLength(parameters);
    if(count!=11&&count!=12&&count!=13)return JNI_FALSE;
    double values[13]={};env->GetDoubleArrayRegion(parameters,0,count,values);
    if(env->ExceptionCheck())return JNI_FALSE;
    return world->set_fluid_surface(values,count)?JNI_TRUE:JNI_FALSE;
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeSetFluidBed(
    JNIEnv *env,jclass,jlong handle,jint columns,jint rows,jdoubleArray bounds,jfloatArray heights){
    World* world=from_handle(handle);
    if(!world||!bounds||!heights||columns<2||rows<2||columns>512||rows>512
        ||env->GetArrayLength(heights)!=columns*rows)return JNI_FALSE;
    const auto count=env->GetArrayLength(bounds);
    if(count!=5&&count!=6)return JNI_FALSE;
    try{
        double v[6]={};env->GetDoubleArrayRegion(bounds,0,count,v);if(env->ExceptionCheck())return JNI_FALSE;
        solum::matter::FluidBed bed;bed.columns=columns;bed.rows=rows;
        bed.min_x=v[0];bed.max_x=v[1];bed.min_z=v[2];bed.max_z=v[3];bed.mask_depth=v[4];
        bed.runup_blend_m=v[5];
        bed.heights.resize(size_t(columns)*rows);
        env->GetFloatArrayRegion(heights,0,columns*rows,bed.heights.data());
        if(env->ExceptionCheck())return JNI_FALSE;
        return world->set_fluid_bed(std::move(bed))?JNI_TRUE:JNI_FALSE;
    }catch(const std::exception&){return JNI_FALSE;}
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeAttachBuoyantBox(
    JNIEnv *,jclass,jlong handle,jlong raw,jlong generation,jdouble density,jfloat wall,jboolean full,jdouble contents) {
    World *world=from_handle(handle);
    return world&&world->attach_buoyant_box(uint32_t(raw),uint64_t(generation),density,wall,full,contents)?JNI_TRUE:JNI_FALSE;
}
extern "C" JNIEXPORT jdoubleArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeFluidReadback(
    JNIEnv *e,jclass,jlong handle,jlong raw,jlong generation) {
    World *world=from_handle(handle);double values[12];
    if(!world||!world->fluid_readback(uint32_t(raw),uint64_t(generation),values))return nullptr;
    jdoubleArray result=e->NewDoubleArray(12);if(result)e->SetDoubleArrayRegion(result,0,12,values);return result;
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeCurrentTick(
    JNIEnv *, jclass, jlong handle) {
    World *world = from_handle(handle);
    return world == nullptr ? 0 : jlong(world->tick);
}

extern "C" JNIEXPORT jfloatArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeReadRigidSnapshot(
    JNIEnv *env, jclass, jlong handle, jlong raw, jlong generation) {
    World *world = from_handle(handle);
    if (world == nullptr) return nullptr;
    RVec3 position;
    Quat rotation;
    if (!world->snapshot(uint32_t(raw), uint64_t(generation), position, rotation)) return nullptr;
    float values[16];
    write_rigid(values, position, rotation);
    jfloatArray result = env->NewFloatArray(16);
    if (result != nullptr) env->SetFloatArrayRegion(result, 0, 16, values);
    return result;
}

extern "C" JNIEXPORT jdoubleArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeReadBodyProperties(
    JNIEnv *env, jclass, jlong handle, jlong raw, jlong generation) {
    World *world = from_handle(handle);
    if (world == nullptr) return nullptr;
    double values[3];
    if (!world->properties(uint32_t(raw), uint64_t(generation),
            values[0], values[1], values[2])) return nullptr;
    jdoubleArray result = env->NewDoubleArray(3);
    if (result != nullptr) env->SetDoubleArrayRegion(result, 0, 3, values);
    return result;
}

extern "C" JNIEXPORT jdoubleArray JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeDrainContactsPacked(
    JNIEnv *env, jclass, jlong handle) {
    World *world = from_handle(handle);
    if (world == nullptr) return nullptr;
    std::vector<ContactRecord> contacts = world->drain_contacts();
    jdoubleArray result = env->NewDoubleArray(jsize(contacts.size() * 13));
    if (result == nullptr || contacts.empty()) return result;
    std::vector<jdouble> packed;
    packed.reserve(contacts.size() * 13);
    for (const ContactRecord &contact : contacts) {
        packed.insert(packed.end(), {jdouble(contact.phase), jdouble(contact.tick),
            jdouble(contact.first), jdouble(contact.first_generation), jdouble(contact.second),
            jdouble(contact.second_generation), jdouble(contact.point[0]), jdouble(contact.point[1]),
            jdouble(contact.point[2]), jdouble(contact.normal[0]), jdouble(contact.normal[1]),
            jdouble(contact.normal[2]), jdouble(contact.impulse)});
    }
    env->SetDoubleArrayRegion(result, 0, jsize(packed.size()), packed.data());
    return result;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeSetKinematicTarget(
    JNIEnv *env, jclass, jlong handle, jlong raw, jlong generation, jfloatArray matrix) {
    World *world = from_handle(handle);
    if (world == nullptr) return JNI_FALSE;
    RVec3 position;
    Quat rotation;
    return copy_rigid(env, matrix, position, rotation)
        && world->set_target(uint32_t(raw), uint64_t(generation), kKinematic, position, rotation)
        ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeSetStaticTransformAtSafeBoundary(
    JNIEnv *env, jclass, jlong handle, jlong raw, jlong generation, jfloatArray matrix) {
    World *world = from_handle(handle);
    if (world == nullptr) return JNI_FALSE;
    RVec3 position;
    Quat rotation;
    return copy_rigid(env, matrix, position, rotation)
        && world->set_target(uint32_t(raw), uint64_t(generation), kStatic, position, rotation)
        ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_solum_engine_physics_SolumJoltPhysicsBackend_nativeSpatialQuery(
    JNIEnv *env, jclass, jlong handle, jint kind, jfloatArray input,
    jint mask, jlong excluded, jobject output) {
    World *world = from_handle(handle);
    // Native-order packet: header24 (status,count,truncated,reserved,tick64), then16*48.
    constexpr size_t bytes = 24 + solum::physics::SpatialResult::capacity * 48;
    if (!world || !input || env->GetArrayLength(input) != 13 || !output
            || excluded < -1 || excluded > 0x7fffffffLL) return JNI_FALSE;
    auto *out = static_cast<unsigned char *>(env->GetDirectBufferAddress(output));
    if (!out || env->GetDirectBufferCapacity(output) != bytes) return JNI_FALSE;
    jfloat values[13];
    env->GetFloatArrayRegion(input, 0, 13, values);
    if (env->ExceptionCheck()) return JNI_FALSE;
    auto result = world->query(unsigned(kind), Vec3(values[0], values[1], values[2]),
        Vec3(values[3], values[4], values[5]), Vec3(values[6], values[7], values[8]),
        Quat(values[9], values[10], values[11], values[12]), unsigned(mask), uint32_t(excluded));
    std::memset(out, 0, bytes);
    uint32_t header[] = {result.status, result.count, result.truncated ? 1u : 0u, 0};
    std::memcpy(out, header, sizeof(header));
    std::memcpy(out + 16, &world->tick, 8);
    for (unsigned i = 0; i < result.count; ++i) {
        const auto &hit = result.hits[i];
        auto *row = out + 24 + i * 48;
        uint32_t ids[] = {hit.body, hit.subShape};
        float data[] = {hit.fraction, hit.penetration, float(hit.point.GetX()),
            float(hit.point.GetY()), float(hit.point.GetZ()), hit.normal.GetX(),
            hit.normal.GetY(), hit.normal.GetZ()};
        uint64_t generation = world->generation_for(hit.body);
        std::memcpy(row, ids, 8); std::memcpy(row + 8, data, 32);
        std::memcpy(row + 40, &generation, 8);
    }
    return JNI_TRUE;
}
