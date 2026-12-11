#pragma once
#include "../matter/SolumMatterFracture.h"
#include <Jolt/Physics/Collision/Shape/BoxShape.h>
#include <Jolt/Physics/Collision/Shape/ConvexHullShape.h>
#include <Jolt/Physics/Body/BodyCreationSettings.h>
#include <Jolt/Physics/Body/BodyLock.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <Jolt/Physics/Collision/ContactListener.h>
#include <chrono>

namespace solum::physics {
// Per-object owner inside existing World, not a second physics manager/solver.
// First bounded scope: axis-aligned extruded convex slab. Contact callbacks only
// capture fixed-size data; hull/body preparation occurs after joined Update.
class JoltFractureSlab {
public:
    using Vec=JPH::Vec3;using Poly=solum::matter::fracture::Piece;
    struct Vertex{Vec position;JPH::Quat tangent;};
    struct Chunk{JPH::BodyID body;Poly geometry;std::vector<Vertex> mesh;};
    solum::matter::fracture::Profile profile;
    double width,height;JPH::RVec3 origin;uint32_t seed;
    JPH::BodyID source;std::vector<Chunk> chunks;
    std::vector<Vertex> sourceMesh;
    bool pending=false,broken=false;unsigned reason=0; // 0 intact,1 fractured,10 geometry,11 hull,12 body budget
    uint64_t breakTick=0;double contactEnergy=0,prepareMicros=0;
    JPH::BodyID attacker;Vec impactNormal=Vec::sZero();
    double preEnergy=0,preNormalSpeed=0,projectileMass=0,influenceRadius=.25;
    double releasedEnergy=0,releasedImpulse=0,availableEnergy=0,availableImpulse=0;
    solum::matter::fracture::Point hit;
    unsigned activeVertices=0;

    JoltFractureSlab(const solum::matter::fracture::Profile&p,double w,double h,JPH::RVec3Arg o,uint32_t s)
        :profile(p),width(w),height(h),origin(o),seed(s){
        solum::matter::fracture::validate(p,w,h);chunks.reserve(solum::matter::fracture::kMaxPieces);
        auto rectangle=solum::matter::fracture::describe({{-w/2,-h/2},{w/2,-h/2},{w/2,h/2},{-w/2,h/2}},p,w,h);
        sourceMesh=mesh(rectangle,p.thickness);activeVertices=sourceMesh.size();
    }
    bool create(JPH::PhysicsSystem& physics){
        JPH::BodyCreationSettings settings(new JPH::BoxShape(Vec(width/2,height/2,profile.thickness/2),
            float(std::min(.001,profile.thickness*.1))),origin,JPH::Quat::sIdentity(),JPH::EMotionType::Static,0);
        source=physics.GetBodyInterface().CreateAndAddBody(settings,JPH::EActivation::DontActivate);
        return !source.IsInvalid();
    }
    static double kinetic(const JPH::Body&body){
        double mass=1/body.GetMotionProperties()->GetInverseMass();auto w=body.GetAngularVelocity();
        return .5*mass*body.GetLinearVelocity().LengthSq()+.5*w.Dot(body.GetInverseInertia().Inversed3x3().Multiply3x3(w));
    }
    void contact(const JPH::Body&a,const JPH::Body&b,const JPH::ContactManifold&m,uint64_t tick){
        if(broken||pending||reason)return;
        bool first=a.GetID()==source;if(!first&&b.GetID()!=source)return;
        const auto &other=first?b:a;if(!other.IsDynamic()||other.GetMotionProperties()->GetInverseMass()<=0)return;
        if(m.mRelativeContactPointsOn1.empty())return;
        JPH::RVec3 point=JPH::RVec3::sZero();
        for(unsigned i=0;i<m.mRelativeContactPointsOn1.size();i++)point+=first?m.GetWorldSpaceContactPointOn1(i):m.GetWorldSpaceContactPointOn2(i);
        point/=double(m.mRelativeContactPointsOn1.size());
        Vec normal=first?-m.mWorldSpaceNormal:m.mWorldSpaceNormal;
        double speed=other.GetPointVelocity(point).Dot(normal);
        if(speed<=0||!std::isfinite(speed))return;
        Vec r=Vec(point-other.GetCenterOfMassPosition());
        double inverseEffective=other.GetMotionProperties()->GetInverseMass()+normal.Dot(
            other.GetInverseInertia().Multiply3x3(r.Cross(normal)).Cross(r));
        double energy=.5*speed*speed/inverseEffective;
        contactEnergy=std::max(contactEnergy,energy);
        if(energy<profile.threshold_j)return;
        hit={double(point.GetX()-origin.GetX()),double(point.GetY()-origin.GetY())};
        attacker=other.GetID();impactNormal=normal;preEnergy=kinetic(other);
        projectileMass=1/other.GetMotionProperties()->GetInverseMass();preNormalSpeed=other.GetLinearVelocity().Dot(normal);
        double radius=0;
        for(unsigned i=0;i<m.mRelativeContactPointsOn1.size();i++)radius=std::max(radius,
            double((m.GetWorldSpaceContactPointOn1(i)-point).Length()));
        influenceRadius=std::max(radius*2,.15*std::min(width,height));
        contactEnergy=energy;breakTick=tick;pending=true;
    }
    static std::vector<Vertex> mesh(const Poly&piece,double thickness){
        std::vector<Vertex> vertices;vertices.reserve((4*piece.polygon.size()-4)*3);
        auto tri=[&](Vec a,Vec b,Vec c){
            Vec n=(b-a).Cross(c-a).NormalizedOr(Vec::sAxisZ());
            auto q=JPH::Quat::sFromTo(Vec::sAxisZ(),n);if(q.GetW()<0)q=-q;
            q=JPH::Quat(q.GetX(),q.GetY(),q.GetZ(),std::max(q.GetW(),1e-6f)).Normalized();
            for(Vec p:{a,b,c})vertices.push_back({p,q});
        };
        auto p=[&](unsigned i,double z){auto v=piece.polygon[i];return Vec(v.x-piece.centroid.x,v.y-piece.centroid.y,z);};
        double z=thickness/2;unsigned n=piece.polygon.size();
        for(unsigned i=1;i+1<n;i++){tri(p(0,z),p(i,z),p(i+1,z));tri(p(0,-z),p(i+1,-z),p(i,-z));}
        for(unsigned i=0;i<n;i++){unsigned j=(i+1)%n;tri(p(i,-z),p(j,-z),p(j,z));tri(p(i,-z),p(j,z),p(i,z));}
        return vertices;
    }
    void commit(JPH::PhysicsSystem& physics){
        if(!pending||broken)return;pending=false;
        auto start=std::chrono::steady_clock::now();std::vector<Chunk> staged;staged.reserve(solum::matter::fracture::kMaxPieces);
        auto &bodies=physics.GetBodyInterface();
        try{
            auto pieces=solum::matter::fracture::generate(profile,width,height,hit,seed);
            for(auto &piece:pieces){
                JPH::Array<Vec> points;points.reserve(piece.polygon.size()*2);
                for(auto p:piece.polygon)for(double z:{-profile.thickness/2,profile.thickness/2})
                    points.push_back(Vec(p.x-piece.centroid.x,p.y-piece.centroid.y,z));
                JPH::ConvexHullShapeSettings hull(points,float(std::min(.0005,profile.thickness*.05)));
                hull.mHullTolerance=1e-5f;auto shape=hull.Create();
                if(shape.HasError()){reason=11;throw std::runtime_error("FRACTURE_CONVEX_HULL_FAILED");}
                auto pos=origin+Vec(piece.centroid.x,piece.centroid.y,0);
                JPH::BodyCreationSettings settings(shape.Get(),pos,JPH::Quat::sIdentity(),
                    piece.supported?JPH::EMotionType::Static:JPH::EMotionType::Dynamic,piece.supported?0:1);
                settings.mFriction=.5f;settings.mRestitution=.05f;
                settings.mOverrideMassProperties=JPH::EOverrideMassProperties::CalculateInertia;
                settings.mMassPropertiesOverride.mMass=float(piece.mass);
                auto triangles=mesh(piece,profile.thickness);
                auto body=bodies.CreateBody(settings);
                if(!body){reason=12;throw std::runtime_error("FRACTURE_BODY_BUDGET");}
                staged.push_back({body->GetID(),std::move(piece),std::move(triangles)});
            }
            // Deferred, conservative impact approximation for a mounted parent:
            // only a part of the projectile's ACTUAL post-solve KE/momentum loss
            // may drive fragments. Remaining momentum goes to fixed supports;
            // no random velocities, no claim this is the measured contact impulse.
            {
                JPH::BodyLockRead lock(physics.GetBodyLockInterface(),attacker);
                if(lock.Succeeded()){
                    availableEnergy=std::max(0.,preEnergy-kinetic(lock.GetBody())-profile.threshold_j);
                    availableImpulse=std::max(0.,projectileMass*(preNormalSpeed-lock.GetBody().GetLinearVelocity().Dot(impactNormal)));
                }
            }
            double weightedMass=0,weightedSquareMass=0;
            auto weight=[&](const Poly&p){double dx=p.centroid.x-hit.x,dy=p.centroid.y-hit.y;
                return std::exp(-.5*(dx*dx+dy*dy)/(influenceRadius*influenceRadius));};
            for(const auto &c:staged)if(!c.geometry.supported){double w=weight(c.geometry);
                weightedMass+=c.geometry.mass*w;weightedSquareMass+=c.geometry.mass*w*w;}
            double amplitude=weightedMass>0&&weightedSquareMass>0?std::min({10.,
                availableImpulse/weightedMass,std::sqrt(2*availableEnergy/weightedSquareMass)}):0;
            // All new volumes/colliders/bodies exist before SOURCE is removed.
            bodies.RemoveBody(source);bodies.DestroyBody(source);source=JPH::BodyID();
            activeVertices=0;
            for(auto &chunk:staged){
                bodies.AddBody(chunk.body,chunk.geometry.supported?JPH::EActivation::DontActivate:JPH::EActivation::Activate);activeVertices+=chunk.mesh.size();
                if(!chunk.geometry.supported){double speed=amplitude*weight(chunk.geometry);
                    bodies.AddImpulse(chunk.body,impactNormal*float(chunk.geometry.mass*speed));
                    releasedEnergy+=.5*chunk.geometry.mass*speed*speed;releasedImpulse+=chunk.geometry.mass*speed;
                }
            }
            chunks=std::move(staged);broken=true;reason=1;
        }catch(const std::exception&){
            for(auto &chunk:staged)bodies.DestroyBody(chunk.body);
            if(!reason)reason=10; // SOURCE intact; bounded reason available in stats.
        }
        prepareMicros=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count();
    }
    bool write(JPH::PhysicsSystem& physics,float*out,size_t floats)const{
        if(floats!=solum::matter::fracture::kMaxRenderVertices*7)return false;
        std::fill(out,out+floats,0.f);for(size_t i=6;i<floats;i+=7)out[i]=1;
        size_t cursor=0;
        auto emit=[&](const std::vector<Vertex>&mesh,JPH::RMat44Arg transform,JPH::QuatArg rotation){
            for(const auto &v:mesh){
                auto p=transform*v.position;auto q=rotation*v.tangent;if(q.GetW()<0)q=-q;
                if(!std::isfinite(p.GetX())||!std::isfinite(p.GetY())||!std::isfinite(p.GetZ())||cursor+7>floats)return false;
                out[cursor++]=p.GetX();out[cursor++]=p.GetY();out[cursor++]=p.GetZ();
                out[cursor++]=q.GetX();out[cursor++]=q.GetY();out[cursor++]=q.GetZ();out[cursor++]=q.GetW();
            }return true;
        };
        if(!broken)return emit(sourceMesh,JPH::RMat44::sTranslation(origin),JPH::Quat::sIdentity());
        for(const auto &chunk:chunks){JPH::BodyLockRead lock(physics.GetBodyLockInterface(),chunk.body);if(!lock.Succeeded())return false;
            if(!emit(chunk.mesh,lock.GetBody().GetWorldTransform(),lock.GetBody().GetRotation()))return false;}
        return true;
    }
    void statistics(JPH::PhysicsSystem&physics,double*out)const{
        unsigned dynamic=0;double mass=0,maxSpeed=0,minY=origin.GetY(),energy=0;
        for(auto &c:chunks){mass+=c.geometry.mass;dynamic+=!c.geometry.supported;
            JPH::BodyLockRead lock(physics.GetBodyLockInterface(),c.body);if(!lock.Succeeded())continue;
            const auto &body=lock.GetBody();maxSpeed=std::max(maxSpeed,double(body.GetLinearVelocity().Length()));
            minY=std::min(minY,double(body.GetPosition().GetY()));
            if(!c.geometry.supported)energy+=.5*c.geometry.mass*body.GetLinearVelocity().LengthSq();
        }
        out[0]=broken;out[1]=chunks.size();out[2]=dynamic;out[3]=broken?mass:width*height*profile.thickness*profile.density;
        out[4]=breakTick;out[5]=contactEnergy;out[6]=maxSpeed;out[7]=minY;out[8]=reason;
        out[9]=prepareMicros;out[10]=activeVertices;out[11]=energy;out[12]=hit.x;out[13]=hit.y;
        out[14]=releasedEnergy;out[15]=releasedImpulse;out[16]=availableEnergy;out[17]=availableImpulse;
    }
    void close(JPH::PhysicsSystem&physics){
        auto &b=physics.GetBodyInterface();if(!source.IsInvalid()){b.RemoveBody(source);b.DestroyBody(source);source=JPH::BodyID();}
        for(auto &c:chunks){b.RemoveBody(c.body);b.DestroyBody(c.body);}chunks.clear();
    }
};
} // namespace solum::physics
