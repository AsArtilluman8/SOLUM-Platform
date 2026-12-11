#pragma once
#include "../matter/SolumMatterDeformation.h"
#include <Jolt/Physics/SoftBody/SoftBodyCreationSettings.h>
#include <Jolt/Physics/SoftBody/SoftBodyMotionProperties.h>
#include <Jolt/Physics/Body/BodyLock.h>
#include <Jolt/Physics/PhysicsSystem.h>
#include <vector>
#include <map>

namespace solum::physics {
// Per-body metadata owned by the existing World. Each settings object is UNIQUE, not shared
// between bodies. Mutation happens only after PhysicsSystem::Update has joined all jobs.
struct JoltDeformablePanel {
    using Settings=JPH::SoftBodySharedSettings;
    using Vec=JPH::Vec3;
    struct Seam {
        unsigned weld0,weld1,bend;
        unsigned a0,b0,a1,b1;
        solum::matter::HingeState state;
        double elastic_strain=0;
        double initial_angle=0;
        double dual_width=0,geometry_weight=1;
    };
    struct Membrane {unsigned edge;double initial_length;};
    JPH::Ref<Settings> settings;
    JPH::BodyID id;
    solum::matter::DeformationProfile material;
    unsigned cells;
    float spacing;
    double mass;
    std::vector<Seam> seams;
    std::vector<Seam> diagonals;
    std::vector<Membrane> membrane;
    std::vector<std::array<unsigned,4>> tile_vertices;
    std::vector<Vec> initial;
    std::vector<Vec> shading_normals;
    bool continuous=false;
    std::vector<bool> pinned;
    double last_bending_strain=0,last_weld_residual=0;

    JoltDeformablePanel(const solum::matter::DeformationProfile& p,unsigned n,float width,bool separable=true)
        :settings(new Settings),material(p),cells(n),spacing(width/n),mass(p.density*p.thickness*width*width){
        solum::matter::validate(p);
        solum::matter::require(n>=3&&n<=12&&std::isfinite(width)&&width>=.5f&&width<=4,"PANEL_GRID_BUDGET");
        continuous=!separable;
        if(continuous){build_continuous(width);finish_constraints();return;}
        // Tile-local vertices avoid stretched triangles spanning a broken seam.
        for(unsigned y=0;y<n;y++)for(unsigned x=0;x<n;x++){
            unsigned base=settings->mVertices.size();
            tile_vertices.push_back({base,base+1,base+2,base+3});
            for(unsigned c=0;c<4;c++){
                unsigned gx=x+(c==1||c==2),gy=y+(c>=2);
                Vec v(gx*spacing-width*.5f,gy*spacing-width*.5f,0);
                bool fixed=gx==0||gx==n||gy==0||gy==n;
                settings->mVertices.emplace_back(JPH::Float3(v.GetX(),v.GetY(),v.GetZ()),JPH::Float3(0,0,0),
                    fixed?0:float(4/(p.density*p.thickness*spacing*spacing)));
                initial.push_back(v);pinned.push_back(fixed);
            }
            settings->mFaces.emplace_back(base,base+1,base+2);
            settings->mFaces.emplace_back(base,base+2,base+3);
            // Five edges of the two actual triangles; a sixth cross-brace would
            // add an uncalibrated second resistance to their dihedral bending.
            for(unsigned a=0;a<4;a++)for(unsigned b=a+1;b<4;b++)if(!(a==1&&b==3)){
                membrane.push_back({unsigned(settings->mEdgeConstraints.size()),0});
                settings->mEdgeConstraints.emplace_back(base+a,base+b,float(1/(p.young_modulus*p.thickness)));
            }
            unsigned diagonal=settings->mDihedralBendConstraints.size();
            double length=spacing*std::sqrt(2.),dual=2*spacing/(3*std::sqrt(2.));
            settings->mDihedralBendConstraints.emplace_back(base,base+2,base+1,base+3,
                float(1/solum::matter::hinge_stiffness(p,length,dual)));
            Seam d{};d.bend=diagonal;d.dual_width=dual;d.geometry_weight=length/dual;diagonals.push_back(d);
        }
        auto seam=[&](unsigned a0,unsigned b0,unsigned a1,unsigned b1,unsigned oppositeA,unsigned oppositeB){
            unsigned first=settings->mEdgeConstraints.size();
            settings->mEdgeConstraints.emplace_back(a0,b0,1e-9f);
            settings->mEdgeConstraints.emplace_back(a1,b1,1e-9f);
            unsigned bend=settings->mDihedralBendConstraints.size();
            double dual=2*spacing/3.;
            settings->mDihedralBendConstraints.emplace_back(a0,a1,oppositeA,oppositeB,
                float(1/solum::matter::hinge_stiffness(p,spacing,dual)));
            Seam s{first,first+1,bend,a0,b0,a1,b1,{}};
            s.dual_width=dual;s.geometry_weight=spacing/dual;seams.push_back(s);
        };
        for(unsigned y=0;y<n;y++)for(unsigned x=0;x<n;x++){
            unsigned a=4*(y*n+x);
            if(x+1<n){unsigned b=a+4;seam(a+1,b,a+2,b+3,a,b+1);}
            if(y+1<n){unsigned b=a+4*n;seam(a+3,b,a+2,b+1,a,b+3);}
        }
        finish_constraints();
    }
    void build_continuous(float width){
        // Explicit non-separating shell topology: adjacent faces share their
        // physical vertices. No zero-length welds/numerical seam strain.
        unsigned n=cells;std::vector<double> masses((n+1)*(n+1),0);
        for(unsigned y=0;y<=n;y++)for(unsigned x=0;x<=n;x++){
            Vec v(x*spacing-width*.5f,y*spacing-width*.5f,0);
            bool fixed=x==0||y==0||x==n||y==n;
            settings->mVertices.emplace_back(JPH::Float3(v.GetX(),v.GetY(),0),JPH::Float3(0,0,0),0);
            initial.push_back(v);pinned.push_back(fixed);
        }
        using Key=std::pair<unsigned,unsigned>;
        struct Adjacent{unsigned opposite;double height;};
        std::map<Key,std::vector<Adjacent>> adjacency;
        auto face=[&](unsigned a,unsigned b,unsigned c){
            settings->mFaces.emplace_back(a,b,c);
            double twiceArea=(initial[b]-initial[a]).Cross(initial[c]-initial[a]).Length();
            for(unsigned v:{a,b,c})masses[v]+=material.density*material.thickness*twiceArea/6;
            for(auto edge:std::array<std::array<unsigned,3>,3>{{{a,b,c},{b,c,a},{c,a,b}}}){
                unsigned u=std::min(edge[0],edge[1]),v=std::max(edge[0],edge[1]);
                adjacency[{u,v}].push_back({edge[2],twiceArea/(initial[v]-initial[u]).Length()});
            }
        };
        for(unsigned y=0;y<n;y++)for(unsigned x=0;x<n;x++){
            unsigned a=y*(n+1)+x,b=a+1,c=b+n+1,d=a+n+1;
            tile_vertices.push_back({a,b,c,d});face(a,b,c);face(a,c,d);
        }
        for(unsigned i=0;i<masses.size();i++)if(!pinned[i])settings->mVertices[i].mInvMass=float(1/masses[i]);
        for(const auto &entry:adjacency){
            unsigned a=entry.first.first,b=entry.first.second;const auto &adj=entry.second;
            double length=(initial[b]-initial[a]).Length(),dual=0;
            for(const auto &triangle:adj)dual+=triangle.height/3;
            membrane.push_back({unsigned(settings->mEdgeConstraints.size()),0});
            settings->mEdgeConstraints.emplace_back(a,b,float(length/(material.young_modulus*material.thickness*dual)));
            if(adj.size()==2){
                Seam hinge{};hinge.bend=settings->mDihedralBendConstraints.size();
                hinge.dual_width=dual;hinge.geometry_weight=length/dual;
                settings->mDihedralBendConstraints.emplace_back(a,b,adj[0].opposite,adj[1].opposite,
                    float(1/solum::matter::hinge_stiffness(material,length,dual)));
                diagonals.push_back(hinge);
            }
        }
    }
    void finish_constraints(){
        shading_normals.assign(initial.size(),Vec::sAxisZ());
        settings->CalculateEdgeLengths();settings->CalculateBendConstraintConstants();
        Settings::OptimizationResults remap;settings->Optimize(remap);
        // Pinned 5.3 implementation appends old indices in NEW order, contrary
        // to its header comment. Invert once, cold; never guess remap direction.
        std::vector<unsigned> edgeToNew(remap.mEdgeRemap.size()),bendToNew(remap.mDihedralBendRemap.size());
        for(unsigned i=0;i<remap.mEdgeRemap.size();i++)edgeToNew[remap.mEdgeRemap[i]]=i;
        for(unsigned i=0;i<remap.mDihedralBendRemap.size();i++)bendToNew[remap.mDihedralBendRemap[i]]=i;
        for(auto &edge:membrane){edge.edge=edgeToNew[edge.edge];
            solum::matter::require(settings->mEdgeConstraints[edge.edge].mRestLength>0,"PANEL_MEMBRANE_REMAP");
            edge.initial_length=settings->mEdgeConstraints[edge.edge].mRestLength;}
        for(auto &d:diagonals){d.bend=bendToNew[d.bend];
            d.initial_angle=settings->mDihedralBendConstraints[d.bend].mInitialAngle;d.state.rest_angle=d.initial_angle;}
        for(auto &s:seams){s.weld0=edgeToNew[s.weld0];s.weld1=edgeToNew[s.weld1];
            const auto &w0=settings->mEdgeConstraints[s.weld0],&w1=settings->mEdgeConstraints[s.weld1];
            solum::matter::require(w0.mVertex[0]==s.a0&&w0.mVertex[1]==s.b0&&w1.mVertex[0]==s.a1&&w1.mVertex[1]==s.b1,
                "PANEL_WELD_REMAP");
            s.bend=bendToNew[s.bend];
            const auto &bend=settings->mDihedralBendConstraints[s.bend];
            solum::matter::require(bend.mVertex[0]==s.a0&&bend.mVertex[1]==s.a1,"PANEL_BEND_REMAP");
            s.initial_angle=bend.mInitialAngle;
            s.state.rest_angle=s.initial_angle;}
    }
    static float angle(const Settings::DihedralBend& b,const JPH::SoftBodyMotionProperties& m){
        Vec x0=m.GetVertex(b.mVertex[0]).mPosition,x1=m.GetVertex(b.mVertex[1]).mPosition;
        Vec x2=m.GetVertex(b.mVertex[2]).mPosition,x3=m.GetVertex(b.mVertex[3]).mPosition;
        Vec edge=x1-x0,n1=edge.Cross(x2-x0),n2=(x3-x0).Cross(edge);
        float denom=std::sqrt(n1.LengthSq()*n2.LengthSq());
        if(denom<1e-12f)return b.mInitialAngle;
        float sign=JPH::Sign(n2.Cross(n1).Dot(edge));
        return sign*JPH::ACosApproximate(std::clamp(n1.Dot(n2)/denom,-1.f,1.f));
    }
    void update(JPH::PhysicsSystem& physics,float dt){
        JPH::BodyLockWrite lock(physics.GetBodyLockInterface(),id);if(!lock.Succeeded())return;
        auto &motion=*static_cast<JPH::SoftBodyMotionProperties*>(lock.GetBody().GetMotionProperties());
        last_bending_strain=last_weld_residual=0;
        for(auto &edge:membrane){
            auto &constraint=settings->mEdgeConstraints[edge.edge];
            double length=(motion.GetVertex(constraint.mVertex[0]).mPosition-motion.GetVertex(constraint.mVertex[1]).mPosition).Length();
            if(length>1e-8)constraint.mRestLength=float(solum::matter::plastic_rest_length(material,constraint.mRestLength,length,dt));
        }
        auto diagonalProfile=material;
        // Intra-tile fracture is not represented by this mesh; do not record a
        // fake broken hinge while its shared vertices still carry the material.
        diagonalProfile.fracture_strain=std::numeric_limits<double>::max();
        for(auto &d:diagonals){
            auto &bend=settings->mDihedralBendConstraints[d.bend];
            d.state=solum::matter::update_hinge(diagonalProfile,d.state,angle(bend,motion),0,d.dual_width,dt,d.geometry_weight);
            // A fracture inside a tile cannot be represented by its shared vertices.
            // Keep that topology intact; only explicit seam bonds can separate.
            if(!d.state.broken)bend.mInitialAngle=float(d.state.rest_angle);
        }
        for(auto &s:seams){
            if(s.state.broken)continue;
            auto &bend=settings->mDihedralBendConstraints[s.bend];
            double gap=std::max((motion.GetVertex(s.a0).mPosition-motion.GetVertex(s.b0).mPosition).Length(),
                (motion.GetVertex(s.a1).mPosition-motion.GetVertex(s.b1).mPosition).Length());
            double current=angle(bend,motion);
            last_bending_strain=std::max(last_bending_strain,material.thickness*std::abs(solum::matter::angle_difference(current,s.state.rest_angle))/(2*s.dual_width));
            last_weld_residual=std::max(last_weld_residual,gap/spacing);
            // Weld projection residual is NOT a measured material tensile strain. This first
            // sheet model admits bending strain only; tensile tearing needs a calibrated model.
            s.state=solum::matter::update_hinge(material,s.state,current,0,s.dual_width,dt,s.geometry_weight);
            s.elastic_strain=material.thickness*std::abs(solum::matter::angle_difference(current,s.state.rest_angle))/(2*s.dual_width);
            if(s.state.broken){
                // Effectively zero stiffness, finite alpha (avoids INF*0). Group topology remains
                // immutable and tile render indices never bridge a severed seam.
                settings->mEdgeConstraints[s.weld0].mCompliance=1e16f;
                settings->mEdgeConstraints[s.weld1].mCompliance=1e16f;
                bend.mCompliance=1e16f;
            }else bend.mInitialAngle=float(s.state.rest_angle);
        }
        bool changed=true;
        for(size_t pass=0;changed&&pass<seams.size();pass++){
            changed=false;
            for(auto &s:seams)if(!s.state.broken){
                bool adjacent=false;unsigned a=s.a0/4,b=s.b0/4;
                for(auto &crack:seams)if(crack.state.broken&&
                    (crack.a0/4==a||crack.b0/4==a||crack.a0/4==b||crack.b0/4==b)){adjacent=true;break;}
                if(adjacent&&solum::matter::crack_can_propagate(material,s.elastic_strain,spacing)){
                    s.state.broken=true;changed=true;
                    settings->mEdgeConstraints[s.weld0].mCompliance=1e16f;
                    settings->mEdgeConstraints[s.weld1].mCompliance=1e16f;
                    settings->mDihedralBendConstraints[s.bend].mCompliance=1e16f;
                }
            }
        }
        if(continuous){
            std::fill(shading_normals.begin(),shading_normals.end(),Vec::sZero());
            for(const auto &face:settings->mFaces){
                unsigned a=face.mVertex[0],b=face.mVertex[1],c=face.mVertex[2];
                Vec n=(motion.GetVertex(b).mPosition-motion.GetVertex(a).mPosition).Cross(
                    motion.GetVertex(c).mPosition-motion.GetVertex(a).mPosition);
                shading_normals[a]+=n;shading_normals[b]+=n;shading_normals[c]+=n;
            }
            for(auto &n:shading_normals)n=n.NormalizedOr(Vec::sAxisZ());
        }
    }
    // One caller-owned direct buffer, world-space triangle vertices (6 vertices/tile).
    bool write_vertices(JPH::PhysicsSystem& physics,float* out,size_t floats)const{
        const bool tangents=floats==cells*cells*42;
        if(!tangents&&floats!=cells*cells*18)return false;
        JPH::BodyLockRead lock(physics.GetBodyLockInterface(),id);if(!lock.Succeeded())return false;
        auto &motion=*static_cast<const JPH::SoftBodyMotionProperties*>(lock.GetBody().GetMotionProperties());
        auto world=lock.GetBody().GetCenterOfMassTransform();size_t at=0;
        for(unsigned tile=0;tile<cells*cells;tile++)for(unsigned triangle=0;triangle<2;triangle++){
            const unsigned corners[2][3]={{0,1,2},{0,2,3}};
            JPH::RVec3 v[3];for(unsigned c=0;c<3;c++)v[c]=world*motion.GetVertex(tile_vertices[tile][corners[triangle][c]]).mPosition;
            Vec faceNormal=Vec(v[1]-v[0]).Cross(Vec(v[2]-v[0])).NormalizedOr(Vec::sAxisZ());
            for(unsigned c=0;c<3;c++){
                if(!std::isfinite(v[c].GetX())||!std::isfinite(v[c].GetY())||!std::isfinite(v[c].GetZ()))return false;
                out[at++]=v[c].GetX();out[at++]=v[c].GetY();out[at++]=v[c].GetZ();
                if(tangents){
                    Vec n=continuous?world.Multiply3x3(shading_normals[tile_vertices[tile][corners[triangle][c]]]).NormalizedOr(Vec::sAxisZ()):faceNormal;
                    auto q=JPH::Quat::sFromTo(Vec::sAxisZ(),n);if(q.GetW()<0)q=-q;
                    q=JPH::Quat(q.GetX(),q.GetY(),q.GetZ(),std::max(q.GetW(),1e-6f)).Normalized();
                    out[at++]=q.GetX();out[at++]=q.GetY();out[at++]=q.GetZ();out[at++]=q.GetW();
                }
            }
        }return true;
    }
    bool statistics(JPH::PhysicsSystem& physics,double* out)const{
        JPH::BodyLockRead lock(physics.GetBodyLockInterface(),id);if(!lock.Succeeded())return false;
        auto &motion=*static_cast<const JPH::SoftBodyMotionProperties*>(lock.GetBody().GetMotionProperties());
        double maxZ=0,pinnedError=0,maxSpeed=0,plastic=0,work=0,broken=0,energy=0;
        for(unsigned i=0;i<initial.size();i++){
            const auto& v=motion.GetVertex(i);maxZ=std::max(maxZ,double(std::abs(v.mPosition.GetZ())));
            if(pinned[i])pinnedError=std::max(pinnedError,double((v.mPosition-initial[i]).Length()));
            maxSpeed=std::max(maxSpeed,double(v.mVelocity.Length()));
            if(v.mInvMass>0)energy+=.5*v.mVelocity.LengthSq()/v.mInvMass;
        }
        for(auto &s:seams){plastic+=std::abs(s.state.rest_angle-s.initial_angle);work+=s.state.plastic_work_j;broken+=s.state.broken;}
        for(auto &d:diagonals){plastic+=std::abs(solum::matter::angle_difference(d.state.rest_angle,d.initial_angle));work+=d.state.plastic_work_j;}
        out[0]=maxZ;out[1]=plastic/std::max(size_t(1),seams.size()+diagonals.size());out[2]=broken;out[3]=pinnedError;
        out[4]=maxSpeed;out[5]=mass;out[6]=energy;out[7]=work;
        out[8]=last_bending_strain;out[9]=last_weld_residual;
        // Connectivity, not a broken-link counter, proves material actually detached from supports.
        if(seams.empty()){out[10]=0;return true;}
        std::array<bool,144> attached{};
        for(unsigned tile=0;tile<cells*cells;tile++)for(unsigned c=0;c<4;c++)
            if(pinned[tile*4+c])attached[tile]=true;
        bool changed=true;
        while(changed){changed=false;for(auto &s:seams)if(!s.state.broken){
            unsigned a=s.a0/4,b=s.b0/4;
            if(attached[a]!=attached[b]){attached[a]=attached[b]=true;changed=true;}
        }}
        unsigned detached=0;for(unsigned tile=0;tile<cells*cells;tile++)if(!attached[tile])detached++;
        out[10]=detached;return true;
    }
};
} // namespace solum::physics
