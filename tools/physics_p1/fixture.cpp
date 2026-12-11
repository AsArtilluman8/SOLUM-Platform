// Isolated feasibility fixture, NOT a scene backend. Lifecycle/filter pattern from
// Jolt v5.3.0 HelloWorld (Jorrit Rouwe, MIT); solver is linked Jolt, never custom motion.
#include <Jolt/Jolt.h>
#include <Jolt/RegisterTypes.h>
#include <Jolt/Core/Factory.h>
#include <Jolt/Core/TempAllocator.h>
#include <Jolt/Core/JobSystemSingleThreaded.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Body/BodyLock.h>
#include <cmath>
#include <cstdio>
#include <cstdlib>
using namespace JPH;
static void require(bool ok, const char *reason) {
    if (!ok) { std::fprintf(stderr,"JOLT_P1=FAIL OWNER=fixture REASON=%s\n",reason); std::exit(1); }
}
class Broad final : public BroadPhaseLayerInterface {
public:
    uint GetNumBroadPhaseLayers() const override { return 2; }
    BroadPhaseLayer GetBroadPhaseLayer(ObjectLayer layer) const override { return BroadPhaseLayer((uint8)layer); }
#if defined(JPH_EXTERNAL_PROFILE) || defined(JPH_PROFILE_ENABLED)
    const char *GetBroadPhaseLayerName(BroadPhaseLayer layer) const override { return "fixture"; }
#endif
};
class Pair final : public ObjectLayerPairFilter {
public: bool ShouldCollide(ObjectLayer a,ObjectLayer b) const override { return a == 1 || b == 1; }
};
class VsBroad final : public ObjectVsBroadPhaseLayerFilter {
public: bool ShouldCollide(ObjectLayer a,BroadPhaseLayer b) const override { return a == 1 || b.GetValue() == 1; }
};
class Contacts final : public ContactListener {
public:
    unsigned added = 0;
    void OnContactAdded(const Body &,const Body &,const ContactManifold &,ContactSettings &settings) override {
        require(std::abs(settings.mCombinedFriction-.4f)<1e-6f,"COMBINED_FRICTION");
        require(settings.mCombinedRestitution==0,"COMBINED_RESTITUTION");
        ++added;
    }
};
int main() {
    RegisterDefaultAllocator(); Factory::sInstance = new Factory; RegisterTypes();
    {
        Broad broad; Pair pairs; VsBroad vs; Contacts contacts;
        TempAllocatorImpl temp(4 * 1024 * 1024);
        JobSystemSingleThreaded jobs(1024);
        PhysicsSystem world;
        world.Init(32,0,64,64,broad,vs,pairs);
        world.SetContactListener(&contacts);
        world.SetGravity(Vec3(0,-9.81f,0));
        BodyInterface &bodies = world.GetBodyInterface();
        BodyCreationSettings ground(new BoxShape(Vec3(10,.5f,10)),RVec3(0,-.5,0),
            Quat::sIdentity(),EMotionType::Static,0);
        ground.mFriction = .4f; ground.mRestitution = 0;
        BodyID floor = bodies.CreateAndAddBody(ground,EActivation::DontActivate);
        require(!floor.IsInvalid(),"FLOOR_CREATE");
        for(int cycle=0;cycle<3;++cycle) {
            BodyCreationSettings box(new BoxShape(Vec3(.1f,.1f,.1f)),RVec3(0,2,0),
                Quat::sIdentity(),EMotionType::Dynamic,1);
            // Same P0 fixture: certified .2m solid cube, density 1000kg/m3 -> 8kg.
            box.mOverrideMassProperties = EOverrideMassProperties::CalculateInertia;
            box.mMassPropertiesOverride.mMass = 8;
            box.mFriction = .4f; box.mRestitution = 0;
            BodyID id = bodies.CreateAndAddBody(box,EActivation::Activate);
            require(!id.IsInvalid(),"BOX_CREATE");
            {
                BodyLockRead lock(world.GetBodyLockInterface(),id);
                require(lock.Succeeded(),"BODY_READ_LOCK");
                require(std::abs(lock.GetBody().GetMotionProperties()->GetInverseMass()-.125f)<1e-6f,"ACTUAL_MASS");
            }
            unsigned before = contacts.added;
            float minY=2, finalY=2;
            for(int tick=0;tick<600;++tick) {
                require(world.Update(1.f/60,1,&temp,&jobs)==EPhysicsUpdateError::None,"UPDATE_ERROR");
                float y = bodies.GetPosition(id).GetY();
                require(std::isfinite(y),"NONFINITE_POSITION");
                require(y >= .07f,"PENETRATION_OVER_3CM");
                minY = std::min(minY,y); finalY = y;
                if(tick%60==0) std::printf("cycle=%d,tick=%d,y_m=%.6f,vy_m_s=%.6f\n",cycle,tick,y,bodies.GetLinearVelocity(id).GetY());
            }
            require(contacts.added > before,"NO_REAL_CONTACT");
            require(finalY >= .07f && finalY <= .12f && minY < 1,"DROP_REST");
            require(!bodies.IsActive(id),"DID_NOT_SLEEP");
            bodies.AddImpulse(id,Vec3(0,8,0));
            require(bodies.IsActive(id),"DID_NOT_WAKE");
            require(std::abs(bodies.GetLinearVelocity(id).GetY()-1)<.001f,"MASS_IMPULSE_RESPONSE");
            std::printf("CYCLE=%d REST_Y=%.6f ACTUAL_MASS_KG=8 FRICTION=%.3f RESTITUTION=%.3f CONTACTS=%u SLEEP_WAKE=PASS\n",
                cycle,finalY,bodies.GetFriction(id),bodies.GetRestitution(id),contacts.added-before);
            bodies.RemoveBody(id); bodies.DestroyBody(id);
        }
        bodies.RemoveBody(floor); bodies.DestroyBody(floor);
        require(world.GetNumBodies()==0,"LEAKED_BODIES");
    }
    UnregisterTypes(); delete Factory::sInstance; Factory::sInstance=nullptr;
    std::puts("JOLT_P1=PASS DT=1/60 CYCLES=3 DROP_REST_CONTACT_SLEEP_WAKE_REMOVE=true FRICTION_COMBINE=GEOMETRIC_MEAN RESTITUTION_COMBINE=MAX SCENE_UI=NOT_CONNECTED");
}
