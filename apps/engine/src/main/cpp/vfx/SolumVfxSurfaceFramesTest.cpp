#include "SolumVfxSurfaceFrames.h"
#include "SolumVfxConstructionParticles.h"
#include "SolumVfxConstructionSource.h"
#include <cassert>
#include <cstdio>
#include <limits>
using namespace solum::vfx;
static bool near(float a,float b){return std::abs(a-b)<.0002f;}
static float3 decodedNormal(const float* q) {
    return {2*(q[0]*q[2]+q[3]*q[1]),2*(q[1]*q[2]-q[3]*q[0]),1-2*(q[0]*q[0]+q[1]*q[1])};
}
static void particles() {
    using namespace solum::vfx::construction;
    const float mesh[]={0,0,0,0,0,0,0,1, 1,0,0,1,0,0,0,1, 0,1,0,0,1,0,0,1};
    const uint16_t elements[]={0,1,2};const uint32_t owners[]={0,0,0};
    ParticleBirth birth{0,2,2,0,{1,2,3},{2,0,0},{0,-2,0}};
    const Key sizes[]={{0,1},{1,3}},alpha[]={{0,0},{1,1}};
    const ParticleColorKey rgb[]={{0,1,0,0,4},{1,0,1,0,2}};
    ParticleGeometry p;
    assert(p.prepare(&birth,1,mesh,3,elements,3,owners,true,{sizes,2},rgb,2,alpha,2)==GeometryError::OK);
    PhaseState phase;phase.active=true;phase.visibility=1;
    assert(p.evaluate(phase,-.1)==GeometryError::HIDDEN&&p.liveParticles()==0);
    assert(p.evaluate(phase,1)==GeometryError::OK&&p.liveParticles()==1);
    assert(near(p.vertices()[0],3)&&near(p.vertices()[1],1)&&near(p.vertices()[2],3));
    assert(near(p.vertices()[8],7)); // size2 * smooth size-life2
    assert(near(p.particleTints()[0],2)&&near(p.particleTints()[1],1)&&near(p.particleTints()[3],.5));
    const auto before=p.vertices();
    assert(p.evaluate(phase,std::numeric_limits<double>::quiet_NaN())==GeometryError::VALUES&&p.vertices()==before);
    assert(p.evaluate(phase,2)==GeometryError::HIDDEN&&p.liveParticles()==0);
    assert(p.evaluate(phase,1)==GeometryError::OK&&p.vertices()==before);
    float params[]={0,0,0,1,0,0,0,1,0,0,0,1,.25f,.5f,1,1,0,0,0,0,0,0,0,0};
    float out[75];uint16_t ix[3];
    assert(appendLitSurface(p.vertices().data(),p.tangentFrames().data(),nullptr,3,elements,3,params,
        out,3,ix,3,false,0,0,p.particleTints())==SurfaceError::OK);
    assert(near(out[5],.5f)&&near(out[6],.5f)&&near(out[8],.5f));
    params[12]=std::numeric_limits<float>::max();out[0]=123;
    assert(appendLitSurface(p.vertices().data(),p.tangentFrames().data(),nullptr,3,elements,3,params,
        out,3,ix,3,false,0,0,p.particleTints())==SurfaceError::VALUES&&out[0]==123);
    // Rejected edits retain a complete previous prepared population.
    const uint32_t broken[]={0,1,0};
    assert(p.prepare(&birth,1,mesh,3,elements,3,broken,true,{sizes,2},rgb,2,alpha,2)==GeometryError::INPUT);
    assert(p.evaluate(phase,1)==GeometryError::OK&&p.vertices()==before);
    birth.drag=1e-12;
    assert(p.prepare(&birth,1,mesh,3,elements,3,owners,false,{},nullptr,0,nullptr,0)==GeometryError::OK);
    assert(p.evaluate(phase,1)==GeometryError::OK);
    assert(near(p.vertices()[0],3)&&near(p.vertices()[1],1));
    phase.active=false;assert(p.evaluate(phase,1)==GeometryError::HIDDEN&&p.liveParticles()==0);
    std::puts("SOLUM_CPP_PARTICLE_GEOMETRY=PASS analytic_drag_gravity size_life hdr_gradient alpha source_stream seek end atomic");
}
static void particleFade() {
    using namespace solum::vfx::construction;
    const float mesh[]={0,0,0,0,0,0,0,1, 1,0,0,1,0,0,0,1, 0,1,0,0,1,0,0,1,
        0,0,0,0,0,0,0,1, 1,0,0,1,0,0,0,1, 0,1,0,0,1,0,0,1};
    const uint16_t elements[]={0,1,2,3,4,5}; const uint32_t owners[]={0,0,0,1,1,1};
    ParticleBirth births[]={{0,2,1,0,{0,0,0},{1,0,0},{0,0,0}},
        {.5,2,1,0,{0,0,0},{1,0,0},{0,0,0}}};
    const ParticleColorKey rgb[]={{0,.5,.25,.125,4}}; const Key alpha[]={{0,.8}};
    ParticleGeometry p; ParticleFade fade; fade.inSeconds=1; fade.outSeconds=1.5;
    assert(p.prepare(births,2,mesh,6,elements,6,owners,true,{},rgb,1,alpha,1,fade)==GeometryError::OK);
    PhaseState phase;phase.active=true;phase.visibility=1;
    for(double time:{.25,.5,.75,1.,1.25,1.75,2.,2.25,.75}) {
        assert(p.evaluate(phase,time)==GeometryError::OK);
        for(int i=0;i<2;i++) {
            const double age=time-births[i].birth;
            // Zero tangent angles give linear easing, with overlap multiplied.
            double expected=age<0||age>=2?0:.8*std::min(1.,age)*std::min(1.,(2-age)/1.5);
            assert(near(p.particleTints()[i*12+3],float(expected)));
            assert(near(p.particleTints()[i*12],2)&&near(p.particleTints()[i*12+1],1));
        }
    }
    assert(p.evaluate(phase,2.5)==GeometryError::HIDDEN);
    assert(p.evaluate(phase,.75)==GeometryError::OK);
    const std::vector<float> previous(p.particleTints(),p.particleTints()+24);
    for(double invalid:{-.1,.0005,61.,std::numeric_limits<double>::quiet_NaN()}) {
        fade.inSeconds=invalid;
        assert(p.prepare(births,2,mesh,6,elements,6,owners,true,{},rgb,1,alpha,1,fade)==GeometryError::INPUT);
        assert(p.evaluate(phase,.75)==GeometryError::OK&&std::equal(previous.begin(),previous.end(),p.particleTints()));
    }
    fade.inSeconds=1;fade.inStartAngle=41;
    assert(p.prepare(births,2,mesh,6,elements,6,owners,true,{},rgb,1,alpha,1,fade)==GeometryError::INPUT);
    assert(p.evaluate(phase,.75)==GeometryError::OK&&std::equal(previous.begin(),previous.end(),p.particleTints()));
    std::puts("SOLUM_CPP_PARTICLE_FADE=PASS staggered_birth overlap hdr seek end rejected_edit_atomic");
}
static void sourceCapsule() {
    using namespace solum::vfx::construction;
    const std::string a(64,'a'),b(64,'b'),c(64,'c');
    std::string raw=R"({"schema":"solum.vfx.authoring-source/v1","revision":7,"derived_recipe_sha256":")"+a+
        R"(","semantic_program":{"schema":"solum.vfx.design/v1","intent":"retention only"},"resource_jobs":[{"id":"mask.1","kind":"MASK_STACK","parameters":{"label":"Привет ✨"},"inputs":[],"outputs":[{"resource_id":"tex.1","sha256":")"+b+
        R"("}],"producer_sha256":")"+c+R"("}],"provenance":{"scope":"native test"}})";
    SourceDocument doc;assert(doc.prepare(raw)==nullptr);
    assert(doc.resourceIds.size()==1 && doc.resourceIds[0]=="tex.1");
    for(unsigned char value:doc.canonical)assert(value<128);
    SourceDocument again;assert(again.prepare(doc.canonical)==nullptr && again.canonical==doc.canonical);
    assert(doc.check(a,{{"tex.1",b}})==nullptr);
    assert(std::string(doc.check(c,{{"tex.1",b}}))=="SOURCE_DERIVED_RECIPE_STALE");
    assert(std::string(doc.check(a,{{"tex.1",c}}))=="SOURCE_RESOURCE_BINDING_STALE");
    assert(std::string(doc.check(a,{}))=="SOURCE_RESOURCE_BINDING_STALE");
    const auto before=doc.canonical;
    auto duplicate=raw;auto at=duplicate.find("\"revision\":7");
    duplicate.replace(at,12,"\"revision\":7,\"revision\":8");
    assert(doc.prepare(duplicate)!=nullptr && doc.canonical==before);
    auto bad=raw;at=bad.find("MASK_STACK");bad.replace(at,10,"EXEC_CODE");
    assert(std::string(doc.prepare(bad))=="SOURCE_JOB_CAPABILITY" && doc.canonical==before);
    bad=raw;at=bad.find("native test");bad.replace(at,11,std::string("\xc0\xaf",2));
    assert(std::string(doc.prepare(bad))=="SOURCE_JSON_INVALID" && doc.canonical==before);
    bad=raw;at=bad.find("\"inputs\":[]");
    bad.replace(at,11,"\"inputs\":[{\"resource_id\":\"tex.1\",\"sha256\":\""+c+"\"}]");
    assert(std::string(doc.prepare(bad))=="SOURCE_RESOURCE_HASH_CONFLICT" && doc.canonical==before);
    assert(doc.prepare(std::string(SourceDocument::MAX_BYTES+1,' '))!=nullptr && doc.canonical==before);
    auto ref=[](const std::string& name,const std::string& digest) {
        return "{\"resource_id\":\""+name+"\",\"sha256\":\""+digest+"\"}";
    };
    auto job=[&](const std::string& name,const std::string& input,const std::string& output) {
        return "{\"id\":\""+name+"\",\"kind\":\"MASK_STACK\",\"parameters\":{},\"inputs\":["+input+
            "],\"outputs\":["+output+"],\"producer_sha256\":\""+c+"\"}";
    };
    auto jobs=[&](const std::string& list) {
        auto value=raw;auto start=value.find("\"resource_jobs\":[")+17;
        auto end=value.find(",\"provenance\":");
        value.replace(start,end-start-1,list);return value;
    };
    // Consumer before producer is valid. An input can instead be an external
    // resource; either case is checked against the trusted catalog at binding.
    auto chain=jobs(job("consumer",ref("mid",b),ref("final",b))+","+job("producer",ref("external",b),ref("mid",b)));
    SourceDocument graph;assert(graph.prepare(chain)==nullptr);
    assert(graph.resourceIds.size()==3);
    auto unchanged=graph.canonical;
    auto multiple=jobs(job("a","",ref("same",b))+","+job("b","",ref("same",b)));
    assert(std::string(graph.prepare(multiple))=="SOURCE_RESOURCE_MULTIPLE_PRODUCERS"&&graph.canonical==unchanged);
    auto self=jobs(job("a",ref("same",b),ref("same",b)));
    assert(std::string(graph.prepare(self))=="SOURCE_JOB_SELF_DEPENDENCY"&&graph.canonical==unchanged);
    auto cycle=jobs(job("a",ref("two",b),ref("one",b))+","+job("b",ref("one",b),ref("two",b)));
    assert(std::string(graph.prepare(cycle))=="SOURCE_JOB_DEPENDENCY_CYCLE"&&graph.canonical==unchanged);
    std::puts("CONSTRUCTION_SOURCE_CAPSULE=PASS unicode duplicate atomic stale_recipe resource_closure kind byte_budget;SEMANTIC_COMPILER=NOT_PROVEN");
    std::puts("CONSTRUCTION_SOURCE_JOB_DAG=PASS reversed_order external_input single_writer self_cycle atomic;JOB_EXECUTION=NOT_PROVEN");
}
int main() {
    sourceCapsule();
    particles();particleFade();
    std::vector<float> mesh={0,0,0,0,0,-.4472136f,.8944272f,0,
        1,.5f,0,1,0,-.4472136f,.8944272f,0,
        0,0,-1,0,1,0,1,0};
    const std::vector<float> original=mesh;
    const uint16_t source[]={0,1,2};std::vector<float> frames;
    assert(deriveSurfaceTangents(mesh.data(),3,source,3,frames)==SurfaceError::OK);
    assert(mesh==original && frames.size()==12 && near(frames[0],.8944272f) && near(frames[1],.4472136f));
    float parameters[]={0,0,0,2,0,0,0,1,0,0,0,3, 1,.5f,.25f,1, .1f,.2f,.3f,.4f,.2f,.3f,.4f,.5f};
    std::vector<float> vertices(6*25,-999);uint32_t indices[6]={99,99,99,99,99,99};
    assert(appendLitSurface(mesh.data(),frames.data(),nullptr,3,source,3,parameters,
        vertices.data(),6,indices,6,true,0,0)==SurfaceError::OK);
    auto n=decodedNormal(vertices.data()+13);
    assert(near(n.x,-.2425356f) && near(n.y,.9701425f));
    n=decodedNormal(vertices.data()+2*25+13);assert(near(n.y,1));
    assert(vertices[25]==2 && vertices[6]==.5f && vertices[21]==.2f && indices[2]==2);
    const auto before=vertices;parameters[3]=0;
    assert(appendLitSurface(mesh.data(),frames.data(),nullptr,3,source,3,parameters,
        vertices.data(),6,indices,6,true,3,3)==SurfaceError::TRANSFORM);
    assert(vertices==before && indices[3]==99);parameters[3]=-2;
    assert(appendLitSurface(mesh.data(),frames.data(),nullptr,3,source,3,parameters,
        vertices.data(),6,indices,6,true,3,3)==SurfaceError::OK);
    n=decodedNormal(vertices.data()+3*25+13);assert(near(n.x,.2425356f) && vertices[3*25+16]>0);
    assert(appendLitSurface(mesh.data(),frames.data(),nullptr,3,source,3,parameters,
        vertices.data(),6,indices,6,true,6,6)==SurfaceError::CAPACITY);
    uint16_t narrow[3]={};
    assert(appendLitSurface(mesh.data(),frames.data(),nullptr,3,source,3,parameters,
        vertices.data(),6,narrow,3,false,0,0)==SurfaceError::OK && narrow[2]==2);
    std::vector<float> xy={0,0,0,0,0,0,0,1, 1,0,0,1,0,0,0,1, 0,1,0,0,1,0,0,1};
    assert(deriveSurfaceTangents(xy.data(),3,source,3,frames)==SurfaceError::OK && frames[0]==1);
    for(int v=0;v<3;v++){xy[v*8+3]=0;xy[v*8+4]=0;}
    assert(deriveSurfaceTangents(xy.data(),3,source,3,frames)==SurfaceError::UV_FRAME && frames.empty());
    // Independent inverse-transpose oracle over a range of nonuniform scales.
    assert(deriveSurfaceTangents(mesh.data(),3,source,3,frames)==SurfaceError::OK);
    for(int i=1;i<=100;i++) {
        parameters[3]=.1f+i*.07f;parameters[7]=.2f+i*.031f;parameters[11]=1;
        assert(appendLitSurface(mesh.data(),frames.data(),nullptr,3,source,3,parameters,
            vertices.data(),6,indices,6,true,0,0)==SurfaceError::OK);
        const double nx=double(mesh[5])/parameters[3],ny=double(mesh[6])/parameters[7];
        const double length=std::sqrt(nx*nx+ny*ny);n=decodedNormal(vertices.data()+13);
        assert(near(n.x,float(nx/length)) && near(n.y,float(ny/length)));
    }
    frames[3]=std::numeric_limits<float>::quiet_NaN();const auto valid=vertices;
    assert(appendLitSurface(mesh.data(),frames.data(),nullptr,3,source,3,parameters,
        vertices.data(),6,indices,6,true,0,0)==SurfaceError::TRANSFORM && vertices==valid);
    std::puts("SOLUM_CPP_SURFACE_FRAMES=PASS analytic2types scales100 atomic capacity indices16/32");
}
