// SOLUM authoring UI adapter. Does not own a recipe, renderer, or simulation.
#include <filagui/ImGuiHelper.h>
#include <filament/Renderer.h>
#include <filament/Viewport.h>
#include <utils/Panic.h>
#include <imgui.h>
#include <jni.h>
#include <algorithm>
#include <cmath>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>
#include <cstdio>
#include <exception>
#include <cstdlib>
#include <vector>

namespace {
struct Node {
    std::string id, label;
    int type;
    ImVec2 position;
    float value, minimum, maximum;
    int rows=1;
    std::vector<int> pinIndices;
};
struct Link { int from, to; };
struct Pin { std::string id,label;int node,type,direction,row; };
struct Ui {
    filament::Engine* engine;
    filament::View* view;
    ImGuiContext* context;
    std::unique_ptr<filagui::ImGuiHelper> helper;
    const std::thread::id thread = std::this_thread::get_id();
    std::vector<Node> nodes;
    std::vector<Link> links;
    std::vector<Pin> pins;
    std::string feedback;
    bool rejected=false;
    int selected = -1, pendingPin = -1;
    int draggedNode = -1;
    // One bounded edit intent, acknowledged by takeAction. No document mutation.
    int action = 0, actionNode = -1;
    float actionValue = 0, actionOther = -1;
    int revision = 0;
    ImVec2 pan{20, 36};
    float zoom = 1;
    explicit Ui(filament::Engine* e) : engine(e) {
        context = ImGui::CreateContext();
        ImGui::SetCurrentContext(context);
        view = engine->createView();
        try {
            helper.reset(new filagui::ImGuiHelper(engine, view, utils::Path("/system/fonts/Roboto-Regular.ttf"), context));
            auto& io = ImGui::GetIO();
            io.IniFilename = nullptr;
            auto& s = ImGui::GetStyle();
            s.WindowRounding = 0; s.FrameRounding = 5; s.FramePadding = {10, 8};
            s.ItemSpacing = {8, 8}; s.WindowPadding = {14, 12};
            s.Colors[ImGuiCol_WindowBg] = {.07f,.09f,.12f,.97f};
            s.Colors[ImGuiCol_FrameBg] = {.13f,.17f,.21f,1};
            s.Colors[ImGuiCol_Button] = {.12f,.30f,.34f,1};
            s.Colors[ImGuiCol_ButtonHovered] = {.17f,.44f,.47f,1};
            s.Colors[ImGuiCol_Text] = {.90f,.94f,.95f,1};
        } catch (...) {
            engine->destroy(view); ImGui::DestroyContext(context); throw;
        }
    }
    ~Ui() { helper.reset(); engine->destroy(view); }
    void check() const {
        if (thread != std::this_thread::get_id()) throw std::runtime_error("STUDIO_UI_OWNER_THREAD");
        ImGui::SetCurrentContext(context);
    }
    void emit(int code, int node=-1, float value=0, float other=-1) {
        if (action) return; // bounded backpressure: never silently overwrite an edit
        action=code; actionNode=node; actionValue=value; actionOther=other;
    }
    static ImU32 color(int type) {
        static const ImU32 colors[] = {IM_COL32(92,201,180,255),IM_COL32(225,178,104,255),
            IM_COL32(154,159,239,255),IM_COL32(225,139,182,255)};
        return colors[unsigned(type)%4];
    }
    void draw(float width, float height) {
        const float graphTop=height*.46f;
        const float inspector=std::min(300.f,width*.32f);
        ImGui::SetNextWindowPos({0,0}); ImGui::SetNextWindowSize({width,60});
        ImGui::Begin("Studio toolbar",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_NoMove);
        ImGui::TextUnformatted("SOLUM / VFX Studio"); ImGui::SameLine();
        ImGui::BeginDisabled();ImGui::Button("Playback unavailable");ImGui::EndDisabled();
        ImGui::SameLine(); if(ImGui::Button("Restart")) emit(5);
        ImGui::SameLine(); if(ImGui::Button("Undo")) emit(6);
        ImGui::SameLine(); if(ImGui::Button("Redo")) emit(7);
        ImGui::SameLine(); if(ImGui::Button("Save")) emit(8);
        ImGui::End();
        // The open upper region shows the existing world View, never a fake image.
        ImGui::SetNextWindowPos({0,graphTop});
        ImGui::SetNextWindowSize({width-inspector,height-graphTop-50});
        ImGui::Begin("Effect graph",nullptr,ImGuiWindowFlags_NoMove|ImGuiWindowFlags_NoResize|
            ImGuiWindowFlags_NoCollapse|ImGuiWindowFlags_NoScrollbar|ImGuiWindowFlags_NoScrollWithMouse);
        auto origin=ImGui::GetCursorScreenPos(); auto area=ImGui::GetContentRegionAvail();
        auto* d=ImGui::GetWindowDrawList();
        d->PushClipRect(origin,{origin.x+area.x,origin.y+area.y},true);
        for(float x=std::fmod(pan.x,24*zoom);x<area.x;x+=24*zoom)
            for(float y=std::fmod(pan.y,24*zoom);y<area.y;y+=24*zoom)
                d->AddCircleFilled({origin.x+x,origin.y+y},1,IM_COL32(52,64,77,160));
        auto point=[&](int i){const auto& pin=pins[i];const auto& node=nodes[pin.node];
            return ImVec2(origin.x+pan.x+(node.position.x+(pin.direction?180:0))*zoom,
            origin.y+pan.y+(node.position.y+53+pin.row*44)*zoom);};
        for(auto l:links) {
            auto a=point(l.from),b=point(l.to);
            d->AddBezierCubic(a,{a.x+65*zoom,a.y},{b.x-65*zoom,b.y},b,color(pins[l.from].type),2.5f);
        }
        if(pendingPin>=0&&pendingPin<int(pins.size())) {
            auto a=point(pendingPin),b=ImGui::GetIO().MousePos;
            d->AddBezierCubic(a,{a.x+65*zoom,a.y},{b.x-65*zoom,b.y},b,color(pins[pendingPin].type),2);
        }
        bool hit=false;
        for(size_t i=0;i<nodes.size();++i) {
            auto& n=nodes[i];
            ImVec2 p(origin.x+pan.x+n.position.x*zoom,origin.y+pan.y+n.position.y*zoom);
            float nodeHeight=std::max(82.f,40.f+n.rows*44.f);
            d->AddRectFilled(p,{p.x+180*zoom,p.y+nodeHeight*zoom},IM_COL32(29,39,51,255),7);
            d->AddRect(p,{p.x+180*zoom,p.y+nodeHeight*zoom},selected==int(i)?color(n.type):IM_COL32(65,79,94,255),7,0,selected==int(i)?2:1);
            d->AddText(nullptr,ImGui::GetFontSize()*zoom,{p.x+12*zoom,p.y+12*zoom},IM_COL32(228,236,242,255),n.label.c_str());
            for(int j:n.pinIndices) {
                const auto& descriptor=pins[j];
                auto pin=point(j);
                d->AddCircleFilled(pin,6*zoom,color(descriptor.type));
                float labelWidth=ImGui::CalcTextSize(descriptor.label.c_str()).x*zoom;
                d->AddText(nullptr,ImGui::GetFontSize()*zoom,
                    {descriptor.direction?pin.x-12*zoom-labelWidth:pin.x+12*zoom,pin.y-8*zoom},
                    IM_COL32(186,202,214,255),descriptor.label.c_str());
                ImGui::SetCursorScreenPos({pin.x-18,pin.y-18});
                ImGui::PushID(int(j));
                ImGui::InvisibleButton("pin",{36,36});
                if(ImGui::IsItemHovered()) hit=true;
                if(ImGui::IsItemClicked()) {
                    selected=int(i);
                    if(descriptor.direction) pendingPin=int(j);
                    else if(pendingPin>=0) {emit(2,pendingPin,0,int(j)); pendingPin=-1;}
                }
                if(!descriptor.direction&&pendingPin>=0&&ImGui::IsItemHovered()&&ImGui::IsMouseReleased(0)) {
                    emit(2,pendingPin,0,int(j));pendingPin=-1;
                }
                ImGui::PopID();
            }
            ImGui::SetCursorScreenPos({p.x+8,p.y+3}); ImGui::PushID(int(i));
            ImGui::InvisibleButton("node",{164*zoom,32*zoom});
            if(ImGui::IsItemHovered()) hit=true;
            if(ImGui::IsItemClicked()) selected=int(i);
            if(ImGui::IsItemActive() && ImGui::IsMouseDragging(0)) {
                auto delta=ImGui::GetIO().MouseDelta;
                n.position.x+=delta.x/zoom;n.position.y+=delta.y/zoom;
                draggedNode=int(i);
            }
            ImGui::PopID();
        }
        if(ImGui::IsMouseReleased(0)&&draggedNode>=0) {
            const auto& moved=nodes[draggedNode];emit(9,draggedNode,moved.position.x,moved.position.y);draggedNode=-1;
        }
        if(ImGui::IsWindowHovered()&&!hit&&!ImGui::IsAnyItemActive()&&ImGui::IsMouseDragging(0)) {
            auto delta=ImGui::GetIO().MouseDelta;pan.x+=delta.x;pan.y+=delta.y;
        }
        d->PopClipRect(); ImGui::End();
        ImGui::SetNextWindowPos({width-inspector,graphTop});
        ImGui::SetNextWindowSize({inspector,height-graphTop-50});
        ImGui::Begin("Inspector",nullptr,ImGuiWindowFlags_NoMove|ImGuiWindowFlags_NoResize|ImGuiWindowFlags_NoCollapse);
        if(selected>=0&&selected<int(nodes.size())) {
            auto& n=nodes[selected];ImGui::TextWrapped("%s",n.label.c_str());
            ImGui::TextDisabled("Revision %d",revision);
            if(n.minimum<n.maximum) {
                float draft=n.value;
                if(ImGui::SliderFloat("Value",&draft,n.minimum,n.maximum,"%.3f")) emit(1,selected,draft);
                if(ImGui::Button("Reset inherited value")) emit(3,selected);
            } else ImGui::TextWrapped("Select a parameter node to edit its value.");
        } else ImGui::TextWrapped("Select a node. Connect an output to an input; incompatible links are rejected by the compiler.");
        if(action) ImGui::TextWrapped("Applying edit...");
        if(!feedback.empty()) {
            ImGui::PushStyleColor(ImGuiCol_Text,rejected?ImVec4(1,.56f,.48f,1):ImVec4(.36f,.79f,.71f,1));
            ImGui::TextWrapped("%s",feedback.c_str());ImGui::PopStyleColor();
        }
        ImGui::End();
        ImGui::SetNextWindowPos({0,height-50}); ImGui::SetNextWindowSize({width,50});
        ImGui::Begin("Timeline",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_NoMove);
        ImGui::TextUnformatted("Preview uses the current engine clock");
        ImGui::SameLine(); if(ImGui::Button("-")) zoom=std::max(.5f,zoom-.1f);
        ImGui::SameLine(); if(ImGui::Button("+")) zoom=std::min(2.f,zoom+.1f);
        ImGui::End();
    }
};
Ui* checked(jlong handle) {
    if(!handle) throw std::runtime_error("STUDIO_UI_CLOSED");
    auto* ui=reinterpret_cast<Ui*>(handle);ui->check();return ui;
}
void fail(JNIEnv* env,const std::exception& e) {env->ThrowNew(env->FindClass("java/lang/IllegalStateException"),e.what());}
std::string str(JNIEnv* env,jstring value) {
    if(!value||env->GetStringUTFLength(value)>256) throw std::runtime_error("STUDIO_UI_LABEL_BUDGET");
    const char* p=env->GetStringUTFChars(value,nullptr);
    if(!p) throw std::runtime_error("STUDIO_UI_STRING_UNAVAILABLE");
    std::string result(p);env->ReleaseStringUTFChars(value,p);return result;
}
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_solum_engine_vfx_SolumVfxNativeStudio_nCreate(JNIEnv* env,jclass,jlong engine) {
    // A Filament noexcept boundary may terminate before JNI can catch a panic.
    // Targeted diagnostic constructor scope only; preserve previous handler.
    auto previous=std::set_terminate([]{
        try {auto failure=std::current_exception();if(failure)std::rethrow_exception(failure);}
        catch(const utils::Panic& error){std::fprintf(stderr,"STUDIO_UI_FATAL OWNER=FILAGUI_CREATE REASON=%s\n",error.getReason());}
        catch(const std::exception& error){std::fprintf(stderr,"STUDIO_UI_FATAL OWNER=FILAGUI_CREATE REASON=%s\n",error.what());}
        catch(...){std::fprintf(stderr,"STUDIO_UI_FATAL OWNER=FILAGUI_CREATE REASON=NON_STD_EXCEPTION\n");}
        std::fflush(stderr);std::abort();
    });
    struct Restore {std::terminate_handler value;~Restore(){std::set_terminate(value);}} restore{previous};
    try {if(!engine)throw std::runtime_error("STUDIO_UI_ENGINE_REQUIRED");return reinterpret_cast<jlong>(new Ui(reinterpret_cast<filament::Engine*>(engine)));}
    catch(const std::exception& e){fail(env,e);return 0;}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxNativeStudio_nClose(JNIEnv* env,jclass,jlong handle) {
    try{delete checked(handle);}catch(const std::exception& e){fail(env,e);}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxNativeStudio_nSnapshot(JNIEnv* env,jclass,jlong handle,
        jint revision,jobjectArray ids,jobjectArray labels,jintArray types,jfloatArray values,jintArray edges,
        jobjectArray pinIds,jobjectArray pinLabels,jintArray pinInfo) {
    try {
        auto* ui=checked(handle);
        if(!ids||!labels||!types||!values||!edges||!pinIds||!pinLabels||!pinInfo)throw std::runtime_error("STUDIO_UI_SNAPSHOT_REQUIRED");
        int count=env->GetArrayLength(ids),edgeCount=env->GetArrayLength(edges);
        int pinCount=env->GetArrayLength(pinIds);
        if(count>128||env->GetArrayLength(labels)!=count||env->GetArrayLength(types)!=count||
                env->GetArrayLength(values)!=count*5||edgeCount%2||edgeCount>512||revision<0||revision>16777215||
                pinCount>1024||env->GetArrayLength(pinLabels)!=pinCount||env->GetArrayLength(pinInfo)!=pinCount*4)
            throw std::runtime_error("STUDIO_UI_SNAPSHOT_SHAPE");
        std::vector<jint> t(count),links(edgeCount);std::vector<jfloat> v(count*5);
        env->GetIntArrayRegion(types,0,count,t.data());env->GetFloatArrayRegion(values,0,count*5,v.data());
        env->GetIntArrayRegion(edges,0,edgeCount,links.data());
        std::vector<Node> nodes;std::vector<Link> result;std::vector<Pin> pins;
        std::vector<jint> info(pinCount*4);env->GetIntArrayRegion(pinInfo,0,pinCount*4,info.data());
        for(int i=0;i<count;++i) {
            for(int j=0;j<5;++j)if(!std::isfinite(v[i*5+j]))throw std::runtime_error("STUDIO_UI_NONFINITE");
            auto id=(jstring)env->GetObjectArrayElement(ids,i),label=(jstring)env->GetObjectArrayElement(labels,i);
            std::string identity=str(env,id),name=str(env,label);env->DeleteLocalRef(id);env->DeleteLocalRef(label);
            if(identity.empty()||std::any_of(nodes.begin(),nodes.end(),[&](const Node& n){return n.id==identity;}))
                throw std::runtime_error("STUDIO_UI_DUPLICATE_ID");
            if(std::abs(v[i*5])>100000||std::abs(v[i*5+1])>100000||v[i*5+3]>v[i*5+4]||
                v[i*5+2]<v[i*5+3]||v[i*5+2]>v[i*5+4])throw std::runtime_error("STUDIO_UI_PARAMETER_RANGE");
            nodes.push_back({identity,name,t[i],{v[i*5],v[i*5+1]},v[i*5+2],v[i*5+3],v[i*5+4]});
        }
        for(int i=0;i<pinCount;++i) {
            auto id=(jstring)env->GetObjectArrayElement(pinIds,i),label=(jstring)env->GetObjectArrayElement(pinLabels,i);
            std::string identity=str(env,id),name=str(env,label);env->DeleteLocalRef(id);env->DeleteLocalRef(label);
            int owner=info[i*4],type=info[i*4+1],direction=info[i*4+2],row=info[i*4+3];
            if(identity.empty()||owner<0||owner>=count||type<0||type>3||(direction!=0&&direction!=1)||row<0||row>16||
                std::any_of(pins.begin(),pins.end(),[&](const Pin& p){return p.id==identity||
                    (p.node==owner&&p.direction==direction&&p.row==row);}))throw std::runtime_error("STUDIO_UI_PIN_SCHEMA");
            pins.push_back({identity,name,owner,type,direction,row});
            nodes[owner].rows=std::max(nodes[owner].rows,row+1);nodes[owner].pinIndices.push_back(i);
        }
        for(int i=0;i<edgeCount;i+=2){if(links[i]<0||links[i]>=pinCount||links[i+1]<0||links[i+1]>=pinCount||
            pins[links[i]].direction!=1||pins[links[i+1]].direction!=0)
            throw std::runtime_error("STUDIO_UI_LINK_INDEX");result.push_back({links[i],links[i+1]});}
        std::string selectedId=ui->selected>=0&&ui->selected<int(ui->nodes.size())?ui->nodes[ui->selected].id:"";
        if(ui->revision!=revision)ui->feedback.clear();
        ui->nodes=std::move(nodes);ui->links=std::move(result);ui->pins=std::move(pins);ui->revision=revision;
        ui->selected=-1;
        for(int i=0;i<count;++i)if(ui->nodes[i].id==selectedId)ui->selected=i;
        ui->pendingPin=-1;
    }catch(const std::exception& e){fail(env,e);}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxNativeStudio_nStatus(JNIEnv* env,jclass,jlong handle,jint revision,jstring message,jboolean rejected) {
    try{auto* ui=checked(handle);if(ui->revision!=revision)throw std::runtime_error("STUDIO_UI_STATUS_STALE");
        ui->feedback=str(env,message);ui->rejected=rejected;}catch(const std::exception& e){fail(env,e);}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxNativeStudio_nInput(JNIEnv* env,jclass,jlong handle,jfloat x,jfloat y,jboolean down) {
    try{checked(handle);if(!std::isfinite(x)||!std::isfinite(y))throw std::runtime_error("STUDIO_UI_INPUT_NONFINITE");
        auto& io=ImGui::GetIO();io.AddMousePosEvent(x,y);io.AddMouseButtonEvent(0,down);}
    catch(const std::exception& e){fail(env,e);}
}
extern "C" JNIEXPORT void JNICALL
Java_com_solum_engine_vfx_SolumVfxNativeStudio_nRender(JNIEnv* env,jclass,jlong handle,jlong renderer,jint width,jint height,jfloat dt) {
    try{auto* ui=checked(handle);if(!renderer||width<320||height<240||width>8192||height>8192||!std::isfinite(dt)||dt<=0||dt>.25f)
        throw std::runtime_error("STUDIO_UI_FRAME_INPUT");
        ui->view->setViewport({0,0,uint32_t(width),uint32_t(height)});
        ui->helper->setDisplaySize(width,height);
        ui->helper->render(dt,[&](filament::Engine*,filament::View*){ui->draw(width,height);});
        reinterpret_cast<filament::Renderer*>(renderer)->render(ui->view);
    }catch(const std::exception& e){fail(env,e);}
}
extern "C" JNIEXPORT jfloatArray JNICALL
Java_com_solum_engine_vfx_SolumVfxNativeStudio_nTakeAction(JNIEnv* env,jclass,jlong handle) {
    try{auto* ui=checked(handle);float action[]={float(ui->action),float(ui->revision),float(ui->actionNode),ui->actionValue,float(ui->actionOther)};
        auto result=env->NewFloatArray(5);if(!result)return nullptr;
        env->SetFloatArrayRegion(result,0,5,action);ui->action=0;return result;
    }catch(const std::exception& e){fail(env,e);return nullptr;}
}
