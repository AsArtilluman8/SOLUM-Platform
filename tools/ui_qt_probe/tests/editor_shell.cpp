#include <QEventLoop>
#include <QTimer>
#include "UiPreferences.h"
#include "UiFileBrowser.h"
#include "UiGameplayDocument.h"
#include "UiEditorSession.h"
#include "UiGameplayWorkspace.h"
#include "UiProjectSession.h"
#include "prepared_project.h"
#include "project_session.h"
#include <QGuiApplication>
#include <csignal>
#include <unwind.h>
#include <dlfcn.h>
#include <QQmlApplicationEngine>
#include <QQmlComponent>
#include <QQuickWindow>
#include <QQuickItem>
#include <QTemporaryDir>
#include <QJSValue>
#include <QTimer>
#include <QElapsedTimer>
#include <QMouseEvent>
#include <QFontDatabase>
#include <QRawFont>
#include <QJsonObject>
#include <QJsonDocument>
#include <QImage>
#include <iostream>

static QQuickItem* visibleItem(QQuickItem* root,const QString& name){
    if(root->objectName()==name&&root->isVisible())return root;
    for(auto child:root->childItems())if(auto found=visibleItem(child,name))return found;
    return nullptr;
}

// Actual shared owners and exact packaged QML, no mock native singleton implementation.
int main(int argc,char** argv) {
    // Bounded host-only crash evidence, never installed in the engine process.
    std::signal(SIGSEGV,[](int){
        std::fputs("OWNER=QT_EDITOR_HOST_TEST REASON_CODE=SIGSEGV EXPECTED=BOUNDED_TEST_EXIT ACTUAL=NATIVE_FAULT ACTION_TAKEN=SAVE_TRACE_NO_PASS\n",stderr);
        int frames=0;
        _Unwind_Backtrace([](_Unwind_Context* c,void* value){auto& n=*static_cast<int*>(value);if(n++>=24)return _URC_END_OF_STACK;
            const auto ip=_Unwind_GetIP(c);Dl_info info{};dladdr(reinterpret_cast<void*>(ip),&info);
            std::fprintf(stderr,"HOST_FRAME=%d LIB=%s SYMBOL=%s OFFSET=%zx\n",n,info.dli_fname?info.dli_fname:"?",info.dli_sname?info.dli_sname:"?",size_t(ip-reinterpret_cast<uintptr_t>(info.dli_fbase)));return _URC_NO_REASON;
        },&frames);std::_Exit(139);
    });
    QGuiApplication app(argc,argv);QElapsedTimer suiteClock;suiteClock.start(); QTemporaryDir dir;
    const bool loadingOnly=argc>3&&QString::fromLocal8Bit(argv[3])=="--loading-only";
    const int fontId=QFontDatabase::addApplicationFont(":/qt/qml/Solum/EditorProbe/assets/fonts/Onest.ttf");
    if(QFontDatabase::addApplicationFont(":/qt/qml/Solum/EditorProbe/assets/fonts/Exo2.ttf")<0)return 2;
    const auto families=QFontDatabase::applicationFontFamilies(fontId);
    if(fontId<0||!families.contains("Onest")){std::cerr<<"SHELL_FAIL=bundled Onest not loaded\n";return 8;}
    QFont uiFont=app.font();uiFont.setFamily("Onest");app.setFont(uiFont);
    const auto rawFont=QRawFont::fromFont(uiFont);
    if(!rawFont.isValid()||!rawFont.supportsCharacter(uint(0x0416))||!rawFont.supportsCharacter(uint(0x0451))){std::cerr<<"SHELL_FAIL=bundled font lacks Cyrillic glyphs\n";return 8;}
    QDir().mkpath(dir.filePath("files"));
    UiPreferences preferences(dir.filePath("preferences.json"));
    // Existing untouched prototype colors migrate; any customized palette stays untouched.
    auto legacy=preferences.values();
    const QVariantMap oldColors{{"accent","#929eff"},{"bg","#101319"},{"surface","#191e27"},
        {"field","#141923"},{"text","#e5ebf5"},{"muted","#b2bdce"},{"selection","#303652"}};
    for(auto it=oldColors.cbegin();it!=oldColors.cend();++it)legacy[it.key()]=it.value();
    auto writeOld=[&](const QVariantMap &v) {
        QFile file(dir.filePath("old.json"));if(!file.open(QIODevice::WriteOnly))return false;
        return file.write(QJsonDocument(QJsonObject{{"schema",2},{"owner","SOLUM_UI_PREFERENCES"},
            {"values",QJsonObject::fromVariantMap(v)},{"components",QJsonObject{}},{"elements",QJsonObject{}}}).toJson())>0;
    };
    UiPreferences old(dir.filePath("old.json"));
    if(!writeOld(legacy)||!old.load()||old.values()["accent"]!="#c5c4b7")return 7;
    legacy["accent"]="#abcdef";
    if(!writeOld(legacy)||!old.load()||old.values()["accent"]!="#abcdef"||old.values()["bg"]!="#101319")return 7;
    UiFileBrowser folders(dir.filePath("files"),nullptr,dir.filePath("folders.json"));
    UiGameplayDocument gameGraph(dir.filePath("Blueprint.json"));
    int documentChecks=2;
    try{documentChecks+=checkPreparedProject(dir.path());documentChecks+=checkProjectSession(dir.path());}
    catch(const std::exception& error){std::cerr<<"SHELL_FAIL=prepared_project "<<error.what()<<'\n';return 6;}
    auto verify=[&](bool ok,const char* name){if(!ok){std::cerr<<"SHELL_FAIL="<<name<<" reason="<<gameGraph.reason().toStdString()<<'\n';return false;}++documentChecks;std::cout<<"CHECK_PASS native "<<name<<'\n';return true;};
    if(!verify(preferences.licenses().contains("SIL OPEN FONT LICENSE")&&preferences.licenses().contains("MIT License"),"bundled font and icon licenses are available through actual QRC")||
       !verify(preferences.iconSource("floppy-disk",QColor("#ab12cd")).startsWith("data:image/svg+xml;base64,"),"themed save icon uses existing SVG decoder path")||
       !verify(preferences.iconSource("floppy-disk",QColor("#ab12cd"))==preferences.iconSource("floppy-disk",QColor("#ab12cd"))&&preferences.iconSource("floppy-disk",QColor("#ab12cd"))!=preferences.iconSource("floppy-disk",QColor("#1234ab")),"icon tint follows actual theme color and cache key")||
       !verify(preferences.iconSource("../private",QColor("white")).isEmpty(),"icon styling cannot read arbitrary files"))return 6;
    for(const auto& state:{"empty","contents","open"}){
        const auto name=QString("folder-premium-")+state;
        auto rendered=[&](QColor color){const auto uri=preferences.iconSource(name,color);return QImage::fromData(QByteArray::fromBase64(uri.section(',',1).toLatin1()),"SVG");};
        const auto teal=rendered(QColor("#247581")),purple=rendered(QColor("#775991"));
        if(!verify(!teal.isNull()&&teal.size()==QSize(128,112),"actual Qt SVG decoder loads technical folder state")||
           !verify(teal.pixelColor(60,75)!=purple.pixelColor(60,75),"folder insert follows chosen color")||
           !verify(teal.pixelColor(18,60)==purple.pixelColor(18,60),"folder graphite shell is invariant under recolor")||
           !verify(teal.pixelColor(0,0).alpha()==0,"folder SVG background remains transparent"))return 6;
    }
    for(const auto& style:{"faceted","layered"})for(const auto& state:{"empty","contents","open"}){
        const auto uri=preferences.iconSource(QString("folder-")+style+"-"+state,QColor("#247581"));
        const auto image=QImage::fromData(QByteArray::fromBase64(uri.section(',',1).toLatin1()),"SVG");
        if(!verify(!image.isNull()&&image.size()==QSize(128,112),"alternate folder state decodes with actual Qt SVG plugin"))return 6;
    }
    if(!verify(preferences.setValue("folderStyle","faceted")&&preferences.save(),"folder style uses existing preferences persistence"))return 6;
    {UiPreferences reloaded(dir.filePath("preferences.json"));
     if(!verify(reloaded.load()&&reloaded.values()["folderStyle"]=="faceted","saved folder style survives owner recreation")||
        !verify(!reloaded.setValue("folderStyle","unknown")&&reloaded.values()["folderStyle"]=="faceted","unregistered folder style cannot alter saved selection"))return 6;}
    if(!verify(preferences.setValue("folderStyle","framed"),"default framed style restored for full UI regression"))return 6;
    {auto values=preferences.values();values.remove("folderStyle");QFile file(dir.filePath("old_style_v3.json"));
     if(!verify(file.open(QIODevice::WriteOnly),"v3 style migration fixture opened"))return 6;
     file.write(QJsonDocument(QJsonObject{{"schema",3},{"owner","SOLUM_UI_PREFERENCES"},{"values",QJsonObject::fromVariantMap(values)},{"components",QJsonObject{}},{"elements",QJsonObject{}}}).toJson());file.close();
     UiPreferences oldStyle(dir.filePath("old_style_v3.json"));
     if(!verify(oldStyle.load()&&oldStyle.values()["folderStyle"]=="framed"&&oldStyle.values()["accent"]==values["accent"],"old preferences add folder style without changing existing palette"))return 6;}
    if(!verify(folders.createFolder("Materials")&&folders.createFolder("Textures"),"filesystem owner creates actual directories")||
       !verify(folders.treeRows().size()==3,"bounded folder tree has root and both folders")||
       !verify(folders.navigate("Materials")&&folders.createFolder("Masks")&&folders.toggleTree("Materials"),"navigate and expand nested folder in existing owner")||
       !verify(folders.treeRows().size()==4&&folders.treeRows()[2].toMap()["depth"].toInt()==2,"native tree represents hierarchy")||
       !verify(!folders.toggleTree("../")&&!folders.navigate("../"),"tree and navigation cannot escape approved root")||
       !verify(folders.navigate("")&&folders.setFilter("models")&&folders.setSort("recent")&&folders.setQuery("Textures"),"file filtering sorting and query use existing bounded owner")||
       !verify(folders.rows().size()==1&&folders.rows()[0].toMap()["name"]=="Textures","file filters retain folders for navigation")||
       !verify(folders.setFilter("all")&&folders.setQuery(""),"file query restored"))return 6;
    {
        QImage image(32,24,QImage::Format_ARGB32);image.fill(QColor("#36959e"));
        if(!verify(image.save(dir.filePath("files/Preview.png"))&&image.save(dir.filePath("Outside.png")),"real source image fixtures written")||
           !verify(QFile::link(dir.filePath("Outside.png"),dir.filePath("files/External.png")),"external-link negative fixture created"))return 6;
        QFile tooLarge(dir.filePath("files/Oversize.png"));if(!verify(tooLarge.open(QIODevice::WriteOnly)&&tooLarge.resize(8*1024*1024+1),"oversize preview fixture is sparse and bounded"))return 6;tooLarge.close();
        folders.refresh();auto row=[&](QString name){for(const auto& value:folders.rows())if(value.toMap()["name"]==name)return value.toMap();return QVariantMap();};
        if(!verify(row("Materials")["hasContents"].toBool()&&!row("Textures")["hasContents"].toBool(),"empty/with-content folder states derive from actual bounded directory entries")||
           !verify(row("Preview.png")["previewUrl"].toString().startsWith("file:"),"browser exposes bounded native image preview")||
           !verify(row("External.png")["safe"]==false&&row("External.png")["previewUrl"].toString().isEmpty(),"outside-root link cannot expose thumbnail")||
           !verify(row("Oversize.png")["previewUrl"].toString().isEmpty(),"oversize raw image does not enter preview decoder"))return 6;
    }
    if(!verify(gameGraph.ready(),"native document ready") ||
       !verify(gameGraph.action("draft.begin"),"draft begin") ||
       !verify(gameGraph.addNode("Number",400,100),"constant added") ||
       !verify(gameGraph.number("n2",42.0),"constant edited") ||
       !verify(gameGraph.setNodeProperty("n2","caption",QString::fromUtf8("Скорость")),"node caption uses existing property owner") ||
       !verify(!gameGraph.setNodeProperty("n2","caption",QString(65,'x')),"caption budget rejected") ||
       !verify(gameGraph.addNode("Write",650,100),"write added") ||
       !verify(!gameGraph.action("draft.apply"),"invalid draft rejected") ||
       !verify(gameGraph.link("n2:value","n3:arg.0"),"typed value linked") ||
       !verify(gameGraph.link("n0:exec.0","n2:exec.in"),"entry linked") ||
       !verify(gameGraph.link("n2:exec.next","n3:exec.in"),"write execution linked") ||
       !verify(gameGraph.action("draft.apply"),"valid draft applied") ||
       !verify(gameGraph.action("preview"),"native runtime executed") ||
       !verify(gameGraph.action("save"),"native document saved"))return 6;
    QFile saved(dir.filePath("Blueprint.json"));if(!verify(saved.open(QIODevice::ReadOnly),"saved file readable"))return 6;
    auto program=ui_game::Document::decode(saved.readAll().toStdString(),ui_game::enginePureBindings());
    ui_game::Runtime runtime(program,ui_game::enginePureBindings());auto instance=runtime.create("Blueprint");
    if(!verify(runtime.start(instance).accepted,"saved program executes") ||
       !verify(std::get<double>(runtime.readPublic(instance,"value"))==42.0,"saved program writes actual value"))return 6;
    UiGameplayDocument restored(dir.filePath("Blueprint.json"));
    if(!verify(restored.ready()&&restored.snapshot()["nodes"].toList().size()==4,"reload preserves nodes") ||
       !verify(restored.snapshot()["nodes"].toList()[2].toMap()["x"].toDouble()==400.0,"reload preserves layout") ||
       !verify(restored.snapshot()["nodes"].toList()[2].toMap()["caption"].toString()==QString::fromUtf8("Скорость"),"reload preserves caption without altering opcode") ||
       !verify(gameGraph.action("undo")&&gameGraph.snapshot()["nodes"].toList().size()==4,"undo immediate operation retains earlier nodes") ||
       !verify(gameGraph.action("redo")&&gameGraph.snapshot()["nodes"].toList().size()==4,"redo accepted document") ||
       !verify(gameGraph.action("draft.begin"),"second draft") ||
       !verify(!gameGraph.removeNode("n0"),"entry protected") ||
       !verify(!gameGraph.link("n2:value","n3:exec.in"),"wrong pin rejected") ||
       !verify(!gameGraph.number("n2",std::numeric_limits<double>::infinity()),"nonfinite rejected") ||
       !verify(gameGraph.addNode("Boolean",500,400),"bool added") ||
       !verify(gameGraph.setNodeProperty("n2","caption",QString("discarded")),"draft caption edited") ||
       !verify(!gameGraph.link("n4:value","n3:arg.0"),"bool to float rejected") ||
       !verify(gameGraph.action("draft.cancel")&&gameGraph.snapshot()["nodes"].toList().size()==4,"cancel preserves accepted") ||
       !verify(gameGraph.snapshot()["nodes"].toList()[2].toMap()["caption"].toString()==QString::fromUtf8("Скорость"),"cancel restores accepted caption") ||
       !verify(gameGraph.addEvent("CustomEvent"),"custom event created") ||
       !verify(!gameGraph.addEvent("CustomEvent"),"duplicate event rejected") ||
       !verify(gameGraph.selectFunction("begin"),"select begin"))return 6;
    QFile broken(dir.filePath("broken.json"));if(!verify(broken.open(QIODevice::WriteOnly),"malformed fixture writable"))return 6;broken.write("not-json");broken.close();
    UiGameplayDocument invalid(dir.filePath("broken.json"));
    if(!verify(!invalid.ready()&&!invalid.action("save"),"malformed document not overwritten"))return 6;
    UiGameplayDocument immediate(dir.filePath("Immediate.json"));
    if(!verify(immediate.addNode("Add",200,100),"create directly without edit mode")||
       !verify(immediate.action("save"),"save intentionally unconnected authoring")||
       !verify(!immediate.action("preview"),"incomplete authoring cannot execute")||
       !verify(immediate.addEvent("OnTouch"),"event while graph incomplete")||
       !verify(immediate.addEvent("Helper",false),"create function without event registration")||
       !verify(immediate.selectFunction("begin"),"switch function keeps unfinished work")||
       !verify(immediate.addNode("Call",400,200)&&immediate.setNodeProperty("n3","name",QString("Helper")),"native local function call can be authored")||
       !verify(immediate.setNodeProperty("n2","caption",QString("sum")),"rename directly without mode")||
       !verify(immediate.action("undo")&&immediate.snapshot()["nodes"].toList()[2].toMap()["caption"].toString().isEmpty(),"undo caption immediately")||
       !verify(immediate.action("redo")&&immediate.snapshot()["nodes"].toList()[2].toMap()["caption"]=="sum","redo caption immediately")||
       !verify(immediate.move("n2",800,900)&&immediate.action("undo")&&immediate.snapshot()["nodes"].toList()[2].toMap()["x"].toDouble()==200,"undo node movement restores layout")||
       !verify(immediate.action("save"),"save incomplete multi-function document"))return 6;
    UiGameplayDocument immediateReload(dir.filePath("Immediate.json"));
    if(!verify(immediateReload.ready()&&immediateReload.snapshot()["nodes"].toList().size()==4,"incomplete reload remains editable")||
       !verify(!immediateReload.action("preview"),"reloaded incomplete graph still cannot execute"))return 6;
    QFile source(dir.filePath("Immediate.json.authoring.json"));if(!verify(source.open(QIODevice::ReadOnly),"authoring source readable"))return 6;
    const auto authoringBytes=source.readAll().toStdString();bool executableRejected=false;
    try{(void)ui_game::Document::decode(authoringBytes,ui_game::enginePureBindings());}catch(const std::exception&){executableRejected=true;}
    if(!verify(executableRejected,"strict runtime codec rejects authoring schema"))return 6;
    UiGameplayDocument calls(dir.filePath("Calls.json"));
    if(!verify(calls.addEvent("Compute",false)&&calls.addNode("Number",200,100)&&calls.number("n2",7.0)&&calls.addNode("Write",450,100),"create function body immediately")||
       !verify(calls.link("n0:exec.0","n2:exec.in")&&calls.link("n2:exec.next","n3:exec.in")&&calls.link("n2:value","n3:arg.0"),"new function has connectable entry")||
       !verify(calls.selectFunction("begin")&&calls.addNode("Call",200,100)&&calls.setNodeProperty("n2","name",QString("Compute"))&&calls.link("n0:exec.0","n2:exec.in"),"wire actual native function call")||
       !verify(calls.action("save")&&calls.action("preview"),"function call document saves and executes"))return 6;
    QFile callsFile(dir.filePath("Calls.json"));if(!verify(callsFile.open(QIODevice::ReadOnly),"compiled calls readable"))return 6;
    ui_game::Runtime callsRuntime(ui_game::Document::decode(callsFile.readAll().toStdString(),ui_game::enginePureBindings()),ui_game::enginePureBindings());
    auto callsInstance=callsRuntime.create("Blueprint");
    if(!verify(callsRuntime.start(callsInstance).accepted&&std::get<double>(callsRuntime.readPublic(callsInstance,"value"))==7.0,"called function changes actual runtime value"))return 6;
    UiGameplayDocument variables(dir.filePath("Variables.json"));
    if(!verify(!variables.snapshot()["dirty"].toBool(),"clean initial native identity")||
       !verify(variables.setVariable("","speed","float","2.5",true,true),"create exposed float in existing native graph")||
       !verify(variables.snapshot()["dirty"].toBool()&&variables.snapshot()["variables"].toList().size()==2,"variable mutation marks document dirty")||
       !verify(!variables.setVariable("","speed","bool","true",false,false),"duplicate variable rejected")||
       !verify(!variables.setVariable("","bad","float","nan",false,false),"nonfinite variable rejected")||
       !verify(variables.setVariable("speed","pace","float","3.5",false,true),"rename and set native access/default")||
       !verify(variables.addNode("Read",100,100)&&variables.setNodeProperty("n2","name",QString("pace")),"Get uses native variable")||
       !verify(!variables.removeVariable("pace"),"referenced variable removal rejected without breaking nodes")||
       !verify(!variables.setVariable("pace","pace","bool","true",false,false),"in-use type change rejected transactionally")||
       !verify(variables.setVariable("pace","velocity","float","4.5",true,true),"rename rewrites native references")||
       !verify(variables.action("save")&&!variables.snapshot()["dirty"].toBool(),"saved native identity becomes clean"))return 6;
    UiGameplayDocument variablesReload(dir.filePath("Variables.json"));
    const auto members=variablesReload.snapshot()["variables"].toList();
    if(!verify(variablesReload.ready()&&members.size()==2&&members[1].toMap()["name"]=="velocity"&&members[1].toMap()["exposed"].toBool(),"variable metadata and exposure survive reload")||
       !verify(!variablesReload.snapshot()["dirty"].toBool(),"reload identity clean")||
       !verify(variables.removeNode("n2")&&variables.removeVariable("velocity"),"unreferenced variable can be removed")||
       !verify(variables.action("undo")&&variables.snapshot()["variables"].toList().size()==2,"undo deletion restores member")||
       !verify(variables.action("redo")&&variables.snapshot()["variables"].toList().size()==1,"redo deletion preserves native history")||
       !verify(variables.setVariable("","flag","bool","true",false,false)&&variables.setVariable("","count","int","9223372036854775807",false,false),"typed bool and full-range int64 defaults")||
       !verify(variables.snapshot()["variables"].toList().back().toMap()["initial"].toString()=="9223372036854775807","int64 default crosses QML as exact decimal text")||
       !verify(!variables.setVariable("count","count","int","9223372036854775808",false,false),"integer overflow rejected")||
       !verify(variables.selectFunction("begin")&&variables.snapshot()["dirty"].toBool(),"selection cannot clear unsaved changes"))return 6;
    if(!verify(variables.addNode("Read",120,250,"flag"),"typed Get is created in one native transaction")||
       !verify(variables.snapshot()["nodes"].toList().back().toMap()["pins"].toList().back().toMap()["types"].toList().front()=="bool","bound Get output has actual variable type")||
       !verify(variables.addNode("Sequence",100,450),"sequence added")||
       !verify(variables.setNodeProperty("n4","outputs",4),"Sequence adds real native execution pins")||
       !verify(variables.link("n4:exec.3","n1:exec.in"),"new output can be connected")||
       !verify(!variables.setNodeProperty("n4","outputs",2),"connected output cannot be silently deleted")||
       !verify(variables.unlink("n4:exec.3","n1:exec.in")&&variables.setNodeProperty("n4","outputs",2),"disconnected extra outputs can be removed")||
       !verify(!variables.setNodeProperty("n4","outputs",17)&&!variables.setNodeProperty("n4","outputs",2.5),"output count budget and integer contract enforced")||
       !verify(variables.action("undo")&&variables.snapshot()["nodes"].toList().back().toMap()["property_values"].toMap()["n4:outputs"]==4,"undo restores output topology"))return 6;
    UiGameplayDocument membersDoc(dir.filePath("Members.json"));
    if(!verify(membersDoc.addEvent("OnHit")&&membersDoc.addEvent("Compute",false),"event and function bodies created in existing Program")||
       !verify(membersDoc.snapshot()["events"].toList().size()==2&&membersDoc.snapshot()["structureFunctions"].toList().size()==1,"snapshot separates event bindings and functions")||
       !verify(membersDoc.renameFunction("Compute","Calculate")&&membersDoc.snapshot()["nodes"].toList()[0].toMap()["caption"]=="Calculate","function rename updates visible entry title")||
       !verify(membersDoc.selectFunction("begin")&&membersDoc.addNode("Call",100,200,"Calculate"),"catalog target creates exact requested local Call")||
       !verify(membersDoc.renameFunction("Calculate","DoWork")&&membersDoc.snapshot()["nodes"].toList().back().toMap()["property_values"].toMap()["n2:name"]=="DoWork","function rename preserves native Call references")||
       !verify(!membersDoc.removeFunction("DoWork"),"referenced function cannot be deleted")||
       !verify(membersDoc.removeNode("n2")&&membersDoc.removeFunction("DoWork"),"unused function removed")||
       !verify(membersDoc.renameEvent("OnHit","OnDamage")&&membersDoc.selectFunction("OnHit")&&membersDoc.snapshot()["nodes"].toList()[0].toMap()["caption"]=="OnDamage","event rename keeps handler and updates entry caption")||
       !verify(membersDoc.renameFunction("OnHit","HandleDamage"),"handler rename preserves event mapping")||
       !verify(membersDoc.addEvent("Tail",false)&&membersDoc.move("n1",800,900)&&membersDoc.setNodeProperty("n1","caption",QString("Tail end")),"tail function has native layout and caption")||
       !verify(membersDoc.removeFunction("HandleDamage")&&membersDoc.snapshot()["nodes"].toList()[1].toMap()["x"].toDouble()==800,"deleting earlier function remaps later layout")||
       !verify(membersDoc.snapshot()["events"].toList().size()==1&&membersDoc.snapshot()["nodes"].toList()[1].toMap()["caption"]=="Tail end","handler deletion removes its bindings without corrupting captions")||
       !verify(membersDoc.action("undo")&&membersDoc.snapshot()["events"].toList().size()==2&&membersDoc.action("redo"),"member deletion undo and redo preserve event bindings")||
       !verify(!membersDoc.renameFunction("Tail","begin")&&!membersDoc.renameEvent("BeginPlay","NoStart")&&!membersDoc.removeFunction("begin"),"name collisions and builtin entry protection enforced")||
       !verify(membersDoc.action("save"),"member operations save through same authoring codec")||
       !verify(membersDoc.action("draft.begin")&&membersDoc.move("n1",1000,1000)&&membersDoc.action("draft.cancel")&&membersDoc.snapshot()["nodes"].toList()[1].toMap()["x"].toDouble()==800,"legacy transaction cancel restores accepted layout too"))return 6;
    UiGameplayDocument membersReload(dir.filePath("Members.json"));
    if(!verify(membersReload.ready()&&membersReload.selectFunction("Tail")&&membersReload.snapshot()["nodes"].toList()[1].toMap()["caption"]=="Tail end","member rename/delete and remapped layout survive reopening")||
       !verify(!membersReload.addNode("Call",100,200,"Missing")&&membersReload.reason()=="GAME_FUNCTION_MISSING","unknown function target is rejected explicitly")||
       !verify(!membersReload.link("n1:exec.next","n0:exec.in"),"function entry cannot accept an exposed execution wire"))return 6;
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"Preferences",&preferences);
    // E1: actual owner transactions and persistent IDs, not QML-only counters.
    UiGameplayDocument batch(dir.filePath("Batch.json"));
    const auto graphIdentity=batch.snapshot()["graphId"];
    if(!verify(batch.addNode("Number",400,100)&&batch.addNode("Write",700,200)&&batch.link("n2:value","n3:arg.0"),"batch fixture has typed connection")||
       !verify(batch.setNodeProperty("n3","caption",QString("Keep me"))&&batch.removeNode("n2"),"remove middle node succeeds")||
       !verify(batch.snapshot()["nodes"].toList()[2].toMap()["id"]=="n3"&&batch.snapshot()["nodes"].toList()[2].toMap()["x"]==700&&batch.snapshot()["nodes"].toList()[2].toMap()["caption"]=="Keep me","middle deletion preserves neighbor stable ID position caption")||
       !verify(batch.action("undo")&&batch.snapshot()["links"].toList().size()==2,"one undo restores removed node and its edges")||
       !verify(batch.moveNodes({QVariantMap{{"id","n2"},{"x",450},{"y",150}},QVariantMap{{"id","n3"},{"x",750},{"y",250}}}),"group move is one native transaction")||
       !verify(batch.action("undo")&&batch.snapshot()["nodes"].toList()[2].toMap()["x"]==400&&batch.snapshot()["nodes"].toList()[3].toMap()["x"]==700,"one undo restores both node positions")||
       !verify(!batch.moveNodes({QVariantMap{{"id","n2"},{"x",900},{"y",100}},QVariantMap{{"id","Missing"},{"x",1},{"y",2}}})&&batch.snapshot()["nodes"].toList()[2].toMap()["x"]==400,"invalid group member rolls back whole move")||
       !verify(batch.duplicateNodes({"n2","n3"})&&batch.snapshot()["nodes"].toList().size()==6,"duplicate selection creates two new stable IDs")||
       !verify(batch.snapshot()["links"].toList().contains(QVariantMap{{"from","n4:value"},{"to","n5:arg.0"}}),"duplicate remaps internal data connection")||
       !verify(batch.removeNodes({"n4","n5"})&&batch.action("undo")&&batch.snapshot()["nodes"].toList().size()==6,"group delete undone atomically")||
       !verify(!batch.removeNodes({"n0","n4"})&&batch.snapshot()["nodes"].toList().size()==6,"protected entry rejects entire delete")||
       !verify(batch.action("save"),"stable IDs saved in existing authoring codec"))return 6;
    UiGameplayDocument batchReload(dir.filePath("Batch.json"));
    if(!verify(batchReload.ready()&&batchReload.snapshot()["graphId"]==graphIdentity&&batchReload.snapshot()["nodes"].toList()[3].toMap()["id"]=="n3","stable graph and node IDs survive reopening")||
       !verify(batchReload.removeNodes({"n4","n5"})&&batchReload.addNode("Boolean",0,0)&&batchReload.snapshot()["nodes"].toList().back().toMap()["id"]=="n6","deleted IDs are not reassigned after reopen"))return 6;
    UiGameplayDocument wire(dir.filePath("Wire.json"));
    if(!verify(wire.addNode("Number",0,0)&&wire.addConnectedNode("n2:value","Write",300,0),"dangling output creates and connects typed consumer")||
       !verify(wire.action("undo")&&wire.snapshot()["nodes"].toList().size()==3&&wire.snapshot()["links"].toList().size()==1,"one undo removes created node and link")||
       !verify(!wire.addConnectedNode("n2:value","Boolean",300,0)&&wire.snapshot()["nodes"].toList().size()==3,"incompatible auto-connect does not leave orphan node")||
       !verify(wire.addNode("Write",300,0)&&wire.addConnectedNode("n3:arg.0","Number",100,200),"input-origin auto-connect creates producer")||
       !verify(!wire.connectionCatalogue("n3:arg.0").isEmpty(),"native type-filtered catalogue returns compatible producers")||
       !verify(!wire.extendBoundary("n3:arg.0","n0")&&wire.reason()=="GAME_UI_FIXED_EVENT_SIGNATURE","lifecycle BeginPlay signature cannot be extended"))return 6;
    UiGameplayDocument boundary(dir.filePath("Boundary.json"));
    if(!verify(boundary.addEvent("Compute",false)&&boundary.addNode("Add",400,0)&&boundary.extendBoundary("n2:arg.0","n0"),"drop input on function entry adds typed parameter and connects")||
       !verify(boundary.snapshot()["functionInputs"].toList()==QVariantList{"float"}&&boundary.snapshot()["links"].toList().contains(QVariantMap{{"from","n0:input.0"},{"to","n2:arg.0"}}),"new entry pin and data connection read back from native owner")||
       !verify(boundary.action("undo")&&boundary.snapshot()["functionInputs"].toList().isEmpty(),"signature extension and link undone together")||
       !verify(boundary.addNode("Return",700,0)&&boundary.addNode("Number",400,300)&&boundary.extendBoundary("n4:value","n3"),"drop producer on void Return creates typed output")||
       !verify(boundary.snapshot()["functionOutput"]=="float"&&boundary.action("undo")&&boundary.snapshot()["functionOutput"].toString().isEmpty(),"output signature and connection share one undo")||
       !verify(boundary.renameFunction("Compute","Renamed")&&boundary.snapshot()["graphId"]!=graphIdentity,"renaming function does not use display name as identity"))return 6;
    const auto boundaryIdentity=boundary.snapshot()["graphId"];
    if(!verify(boundary.renameFunction("Renamed","Again")&&boundary.snapshot()["graphId"]==boundaryIdentity,"function identity unchanged on rename"))return 6;
    if(!verify(batch.copyNodes({"n2","n3"}),"copy selection uses bounded typed clipboard")||
       !verify(batch.pasteNodes(1200,500)&&batch.snapshot()["nodes"].toList().size()==8,"paste allocates fresh IDs and keeps selected internal connections")||
       !verify(batch.action("undo")&&batch.snapshot()["nodes"].toList().size()==6,"clipboard paste undone as one transaction"))return 6;
    UiGameplayDocument otherFile(dir.filePath("OtherFile.json"));
    if(!verify(otherFile.pasteNodes(300,400)&&otherFile.snapshot()["nodes"].toList().size()==4,"typed clipboard works between document owners")||
       !verify(!otherFile.copyNodes({"n0"}),"copy cannot smuggle protected entry"))return 6;
    const auto legacyRaw=ui_game::Document::encodeAuthoring(program);
    auto legacyPath=dir.filePath("Legacy.json");
    {QFile file(legacyPath+".authoring.json");if(!file.open(QIODevice::WriteOnly)||file.write(QByteArray::fromStdString(legacyRaw))<0)return 6;
     QFile layout(legacyPath+".layout.json");if(!layout.open(QIODevice::WriteOnly))return 6;
     const auto hash=QString::fromLatin1(QCryptographicHash::hash(QByteArray::fromStdString(legacyRaw),QCryptographicHash::Sha256).toHex());
     layout.write(QJsonDocument(QJsonObject{{"schema",2},{"documentSha256",hash},{"positions",QJsonObject{{"0:n2",QJsonArray{123,456}}}},{"captions",QJsonObject{{"0:n2","Legacy caption"}}}}).toJson());}
    UiGameplayDocument legacyOne(legacyPath),legacyTwo(legacyPath);
    if(!verify(legacyOne.ready()&&legacyOne.snapshot()["graphId"]==legacyTwo.snapshot()["graphId"],"legacy migration is deterministic before first save")||
       !verify(legacyOne.snapshot()["nodes"].toList()[2].toMap()["x"]==123&&legacyOne.snapshot()["nodes"].toList()[2].toMap()["caption"]=="Legacy caption","old indexed layout migrates onto persistent authoring IDs")||
       !verify(legacyOne.action("save"),"legacy migration writes authoring v3"))return 6;
    UiGameplayDocument migrated(legacyPath);
    if(!verify(migrated.ready()&&migrated.snapshot()["graphId"]==legacyOne.snapshot()["graphId"]&&migrated.snapshot()["nodes"].toList()[2].toMap()["x"]==123,"migrated IDs and layout survive next open"))return 6;
    {QFile file(legacyPath+".authoring.json");if(!file.open(QIODevice::ReadOnly))return 6;auto document=QJsonDocument::fromJson(file.readAll()).object();auto graphs=document["graphs"].toArray();auto graph=graphs[0].toObject();auto functions=graph["functions"].toArray();auto function=functions[0].toObject();auto nodes=function["nodes"].toArray();auto node=nodes[1].toObject();node["authoringId"]=nodes[0].toObject()["authoringId"];nodes[1]=node;function["nodes"]=nodes;functions[0]=function;graph["functions"]=functions;graphs[0]=graph;document["graphs"]=graphs;
     bool rejected=false;try{ui_game::Document::decodeAuthoring(QJsonDocument(document).toJson().toStdString());}catch(const solum::creator::ContractError& e){rejected=e.code=="GAME_AUTHORING_NODE_DUPLICATE";}
     if(!verify(rejected,"duplicate source identities rejected by native codec"))return 6;}
    const QStringList literalKinds{"String","Vector","Transform","Integer"};
    const QStringList literalTypes{"string","vector","transform","int"};
    const QStringList literalDefaults{"","[0,0,0]","[0,0,0,0,0,0,1,1,1,1]","0"};
    for(int t=0;t<literalKinds.size();++t){
        const auto path=dir.filePath("Literal_"+literalKinds[t]+".json");UiGameplayDocument literal(path);
        if(!verify(literal.setVariable("value","value",literalTypes[t],literalDefaults[t],true,false)&&literal.addNode(literalKinds[t],400,100),"catalogue literal uses existing native value type"))return 6;
        bool changed=t==0?literal.setNodeProperty("n2","literal",QString::fromUtf8("Магия")):t==1?literal.setNodeProperty("n2","literal",QString("[1,2,3]")):t==2?literal.setNodeProperty("n2","translation",QString("[3,2,1]")):literal.setNodeProperty("n2","literal",QString("9223372036854775807"));
        if(!verify(changed&&literal.addNode("Write",650,100,"value")&&literal.link("n2:value","n3:arg.0")&&literal.link("n0:exec.0","n2:exec.in")&&literal.link("n2:exec.next","n3:exec.in"),"typed literal linked into real variable write"))return 6;
        if(t==2&&!verify(!literal.setNodeProperty("n2","rotation",QString("[0,0,0,0]"))&&!literal.setNodeProperty("n2","scale",QString("[1,0,1]")),"transform literal rejects nonunit rotation and zero scale"))return 6;
        if(t==3&&!verify(!literal.setNodeProperty("n2","literal",QString("9223372036854775808")),"int64 literal rejects overflow without double rounding"))return 6;
        if(!verify(literal.references("variable","value").size()==1&&literal.references("variable","value")[0].toMap()["nodeId"]=="n3","reference search returns actual stable node identity")||
           !verify(literal.action("save"),"all native literal types saved through same codec"))return 6;
        UiGameplayDocument reopen(path);if(!verify(reopen.ready()&&reopen.snapshot()["nodes"].toList()[2].toMap()["kind"]==literalKinds[t],"literal kind survives reopening without unsupported projection"))return 6;
        QFile executable(path);if(!executable.open(QIODevice::ReadOnly))return 6;auto p=ui_game::Document::decode(executable.readAll().toStdString(),ui_game::enginePureBindings());ui_game::Runtime machine(p,ui_game::enginePureBindings());auto handle=machine.create("Blueprint");
        if(!verify(machine.start(handle).accepted&&ui_game::type(machine.readPublic(handle,"value"))==ui_game::type(p.graphs[0].functions[0].nodes[2].literal)&&machine.readPublic(handle,"value")==p.graphs[0].functions[0].nodes[2].literal,"saved typed literal executes exact native value"))return 6;
    }
    UiGameplayDocument functionEdit(dir.filePath("FunctionEdit.json"));
    auto configureFunction=[&](QString previous,QString name,QVariantList inputs,QString output,bool access){auto details=functionEdit.functionDetails(previous);return functionEdit.setFunction(previous,details["graphId"].toString(),details["revision"].toInt(),name,inputs,output,access);};
    if(!verify(functionEdit.addEvent("Compute",false,{"float"},"float")&&functionEdit.selectFunction("begin")&&functionEdit.addNode("Call",400,200,"Compute"),"prepare actual local caller for signature editing"))return 6;
    const auto functionIdentity=functionEdit.functionDetails("Compute")["graphId"];
    if(!verify(configureFunction("Compute","Evaluate",{"float","string"},"float",true),"signature rename access and append are one native edit")||
       !verify(functionEdit.functionDetails("Evaluate")["graphId"]==functionIdentity&&functionEdit.functionDetails("Evaluate")["public"]==true&&functionEdit.snapshot()["nodes"].toList().back().toMap()["property_values"].toMap()["n2:name"]=="Evaluate","signature update preserves identity and rewrites caller")||
       !verify(functionEdit.action("undo")&&functionEdit.functionDetails("Compute")["inputs"].toList()==QVariantList{"float"}&&functionEdit.functionDetails("Compute")["public"]==false,"one undo restores signature access and name")||
       !verify(functionEdit.action("redo")&&functionEdit.selectFunction("Evaluate")&&functionEdit.link("n0:input.0","n1:arg.0"),"edited signature can connect function argument into Return"))return 6;
    const auto connectedSignature=functionEdit.snapshot();
    if(!verify(!configureFunction("Evaluate","Broken",{"int","string"},"float",false)&&functionEdit.reason()=="GAME_UI_SIGNATURE_INPUT_IN_USE"&&functionEdit.snapshot()==connectedSignature,"used input signature change rejects whole rename and access update")||
       !verify(!configureFunction("Evaluate","Evaluate",{"float","string"},"int",false)&&functionEdit.reason()=="GAME_UI_SIGNATURE_OUTPUT_IN_USE","connected Return blocks incompatible result change")||
       !verify(functionEdit.unlink("n0:input.0","n1:arg.0")&&configureFunction("Evaluate","Evaluate",{"int","string"},"int",false),"disconnected input and result types can change together")||
       !verify(functionEdit.selectFunction("begin")&&functionEdit.addNode("Integer",700,200)&&functionEdit.link("n3:value","n2:arg.0"),"caller receives revised typed input contract")||
       !verify(!configureFunction("Evaluate","Evaluate",{"bool","string"},"int",false)&&functionEdit.reason()=="GAME_UI_SIGNATURE_INPUT_IN_USE","connected caller argument also protects signature")||
       !verify(configureFunction("Evaluate","Evaluate",{"int"},"int",false)&&functionEdit.snapshot()["links"].toList().contains(QVariantMap{{"from","n3:value"},{"to","n2:arg.0"}}),"trailing unused argument removed without shifting surviving ports")||
       !verify(configureFunction("Evaluate","Evaluate",{"int"},"",true),"unused result removed from all callers")||
       !verify(!functionEdit.snapshot()["nodes"].toList()[2].toMap()["pins"].toList().back().toMap()["output"].toBool(),"void caller has no stale value output"))return 6;
    const auto staleFunction=functionEdit.functionDetails("Evaluate");
    if(!verify(functionEdit.addNode("Number",900,300)&&!functionEdit.setFunction("Evaluate",functionIdentity.toString(),staleFunction["revision"].toInt(),"NoStale",{"int"},"",false)&&functionEdit.reason()=="GAME_UI_REVISION_STALE","stale function form cannot overwrite a later edit")||
       !verify(functionEdit.addEvent("Tick",true,{"float"})&&functionEdit.functionDetails("Tick")["fixedSignature"].toBool(),"Tick details advertise actual fixed host signature")||
       !verify(!configureFunction("Tick","Tick",{"float","float"},"",false)&&functionEdit.reason()=="GAME_UI_FIXED_EVENT_SIGNATURE","fixed lifecycle signature enforced at native boundary")||
       !verify(!configureFunction("Tick","Tick",{"float"},"float",false)&&functionEdit.reason()=="GAME_UI_EVENT_SIGNATURE","event cannot be converted to value-returning function")||
       !verify(functionEdit.action("save"),"edited function details persist through authoring save"))return 6;
    UiGameplayDocument functionEditReopened(dir.filePath("FunctionEdit.json"));
    if(!verify(functionEditReopened.ready()&&functionEditReopened.functionDetails("Evaluate")["graphId"]==functionIdentity&&functionEditReopened.functionDetails("Evaluate")["inputs"].toList()==QVariantList{"int"}&&functionEditReopened.functionDetails("Evaluate")["public"]==true,"function details identities and access reopen intact"))return 6;
    UiGameplayDocument typed(dir.filePath("typed.json"));
    if(!verify(typed.setVariable("","title","string",QString::fromUtf8("Магия"),true,false),"native string variable reuses core type")||
       !verify(typed.setVariable("","direction","vector","[1,2,3]",true,true),"native vector variable reuses core type")||
       !verify(typed.setVariable("","pose","transform","[0,0,0,0,0,0,1,1,1,1]",false,false),"native transform variable validates core quaternion")||
       !verify(!typed.setVariable("pose","pose","transform","[0,0,0,0,0,0,0,1,1,1]",false,false),"invalid transform rejected without partial mutation")||
       !verify(!typed.setVariable("direction","direction","vector","[1,2]",true,true),"wrong vector arity rejected")||
       !verify(typed.action("save"),"all six variable types use existing save codec"))return 6;
    UiGameplayDocument typedReload(dir.filePath("typed.json"));
    if(!verify(typedReload.ready()&&typedReload.snapshot()["variables"].toList().size()==4,"typed variables reopen through same document owner"))return 6;
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"Folders",&folders);
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"GameGraph",&gameGraph);
    const QStringList signatureTypes{"float","int","bool","string","vector","transform"};
    const QStringList sourceValues{"9.5","123","true",QString::fromUtf8("Магия"),"[1,2,3]","[3,2,1,0,0,0,1,1,1,1]"};
    const QStringList zeroValues{"0","0","false","","[0,0,0]","[0,0,0,0,0,0,1,1,1,1]"};
    for(int t=0;t<signatureTypes.size();++t){
        auto path=dir.filePath("signature_"+signatureTypes[t]+".json");UiGameplayDocument typedFunction(path);
        if(!verify(typedFunction.setVariable("value","value",signatureTypes[t],zeroValues[t],true,false)&&
            typedFunction.setVariable("","source",signatureTypes[t],sourceValues[t],true,false),"typed function fixture uses native variable types")||
           !verify(typedFunction.addEvent("Echo",false,{signatureTypes[t]},signatureTypes[t]),"function accepts native input and result signature")||
           !verify(typedFunction.link("n0:input.0","n1:arg.0"),"function argument output connects to typed Return")||
           !verify(!typedFunction.link("n1:exec.next","n1:exec.in"),"Return cannot acquire a fake continuation")||
           !verify(typedFunction.selectFunction("begin")&&typedFunction.addNode("Read",300,100,"source")&&
            typedFunction.addNode("Call",500,100,"Echo")&&typedFunction.addNode("Write",700,100,"value"),"typed Call allocates actual arguments and result register")||
           !verify(typedFunction.link("n0:exec.0","n2:exec.in")&&typedFunction.link("n2:exec.next","n3:exec.in")&&
            typedFunction.link("n3:exec.next","n4:exec.in")&&typedFunction.link("n4:exec.next","n1:exec.in")&&
            typedFunction.link("n2:value","n3:arg.0")&&typedFunction.link("n3:value","n4:arg.0"),"typed Call result flows through native Write")||
           !verify(typedFunction.addNode(t==0?"Boolean":"Number",900,100)&&!typedFunction.link("n5:value","n3:arg.0"),"incompatible argument rejected without replacing valid link")||
           !verify(typedFunction.addEvent("Void",false)&&typedFunction.selectFunction("begin")&&
            !typedFunction.setNodeProperty("n3","name","Void"),"retargeting Call cannot silently discard a signature")||
           !verify(typedFunction.renameFunction("Echo","Identity")&&typedFunction.action("save"),"typed function rename and save preserve call references"))return 6;
        QFile compiled(path);if(!verify(compiled.open(QIODevice::ReadOnly),"typed executable actually saved"))return 6;
        const auto program=ui_game::Document::decode(compiled.readAll().toStdString(),ui_game::enginePureBindings());
        ui_game::Runtime rt(program,ui_game::enginePureBindings());auto id=rt.create("Blueprint");
        if(!verify(rt.start(id).accepted,"actual core executes saved typed Call and Return"))return 6;
        const auto expected=rt.readPublic(id,"source"),actual=rt.readPublic(id,"value");
        const bool equal=actual.index()==expected.index()&&std::visit([&](const auto& value){
            using T=std::decay_t<decltype(value)>;
            if constexpr(std::is_same_v<T,ui_game::Vector>)return value.xyz==std::get<T>(expected).xyz;
            else if constexpr(std::is_same_v<T,ui_game::Transform>)return value.trs==std::get<T>(expected).trs;
            else return value==std::get<T>(expected);
        },actual);
        if(!verify(equal,"typed runtime result equals authored input, not old destination default"))return 6;
        UiGameplayDocument reopened(path);
        if(!verify(reopened.ready()&&reopened.selectFunction("Identity")&&reopened.snapshot()["functionOutput"]==signatureTypes[t],"saved typed function is editable after reopen")||
           !verify(reopened.unlink("n0:input.0","n1:arg.0")&&reopened.link("n0:input.0","n1:arg.0"),"argument wire uses same unlink and reconnect semantics"))return 6;
    }
    UiGameplayWorkspace documents(dir.path(),&gameGraph);
    if(!verify(documents.create(QString::fromUtf8("Щит"))&&documents.active()!=&gameGraph&&documents.active()->dirty(),"new document uses same native adapter and unsaved owner state")||
       !verify(documents.active()->setVariable("","damage","float","25",true,true),"second document edits its own native variables")||
       !verify(!documents.closeDocument(QString::fromUtf8("Щит.json"),"cancel")&&documents.documents().size()==2,"cancel close preserves second document")||
       !verify(documents.closeDocument(QString::fromUtf8("Щит.json"),"save")&&documents.documents().size()==1,"save and close second document")||
       !verify(documents.openFile(QString::fromUtf8("Щит.json"))&&documents.active()->snapshot()["variables"].toList().size()==2,"reopen exact second document data")||
       !verify(!documents.openFile("../outside.json")&&!documents.create("../escape"),"document workspace rejects root escape")||
       !verify(documents.closeDocument(QString::fromUtf8("Щит.json"),"discard")&&documents.select("Blueprint.json"),"return to original document without replacing its history"))return 6;
    if(!verify(documents.create("WriteFailure")&&QDir().mkdir(dir.filePath("WriteFailure.json.authoring.json")),"prepare actual filesystem save failure")||
       !verify(!documents.closeDocument("WriteFailure.json","save")&&documents.activeRef()=="WriteFailure.json"&&documents.active()->dirty(),"failed save cannot close dirty document")||
       !verify(documents.closeDocument("WriteFailure.json","discard")&&documents.select("Blueprint.json"),"explicit discard after rejected save uses original owner"))return 6;
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"GameDocuments",&documents);
    {
        UiGameplayWorkspace previewDocuments(dir.path(),&gameGraph);
        int templateNotifications=0;QObject::connect(&previewDocuments,&UiGameplayWorkspace::changed,[&]{++templateNotifications;});
        if(!verify(previewDocuments.createRotation("SpinProof"),"rotation example is authored with normal native graph operations")||
           !verify(templateNotifications==1,"complete example publishes one coherent workspace notification, not intermediate node edits"))return 6;
        auto* script=previewDocuments.active();
        if(!verify(script->action("save")&&script->preparePreviewInstance(),"example compiles and prepares a separate runtime instance")||
           !verify(script->previewProperties().size()==1&&script->previewProperties()[0].toMap()["name"]=="speed","only instance-editable properties are exposed independently of Public")||
           !verify(script->configurePreviewInstance("speed","180")&&!script->dirty(),"instance override does not alter document default or dirty state")||
           !verify(!script->configurePreviewInstance("angle","7"),"Public alone does not grant instance editing")||
           !verify(script->configurePreviewInstance("speed","",true)&&script->preparePreviewInstance(),"reset restores default without reconstructing prepared instance"))return 6;
        std::vector<double> deltas;QObject::connect(script,&UiGameplayDocument::previewValue,[&](double value){deltas.push_back(value);});
        if(!verify(script->startObjectPreview("angle")&&script->advanceObjectPreview(.5),"separate C++ preview executes actual Tick graph")||
           !verify(!deltas.empty()&&std::abs(deltas.back()-45.)<1.e-9,"rotation intent comes from dt times graph-authored speed")||
           !verify(!script->setVariable("speed","speed","float","1",false,true)&&!previewDocuments.select("Blueprint.json")&&
            !previewDocuments.closeDocument("SpinProof.json","discard"),"active preview fences semantic edits, document replacement and close")||
           !verify(!script->configurePreviewInstance("speed","3"),"instance configuration is locked after Start"))return 6;
        script->stopObjectPreview();
        if(!verify(!script->previewActive()&&!script->dirty()&&script->preparePreviewInstance(),"Stop destroys runtime and retains authored document/history")||
           !verify(script->configurePreviewInstance("speed","180")&&script->startObjectPreview("angle")&&script->advanceObjectPreview(.5)&&std::abs(deltas.back()-90.)<1.e-9,"new isolated instance honors override without changing graph logic")||
           !verify(!script->advanceObjectPreview(-1)&&!script->previewActive(),"runtime fault stops preview without retrying failed state")||
           !verify(script->preparePreviewInstance()&&script->startObjectPreview("angle"),"explicit restart creates clean runtime after fault"))return 6;
        script->stopObjectPreview();
    }
    UiEditorSession editorSession(dir.filePath("editor_session.json"));
    auto sessionWithCamera=[](QString key,QVariantList position){
        QVariantMap cameras; cameras[key]=position;
        QVariantMap view{{"openFunctions",QVariantList{"begin","Loop"}},{"cameras",cameras}};
        QVariantMap documents;documents["Blueprint.json"]=view;
        return QVariantMap{{"documentViews",documents}};
    };
    const auto viewWithFunctions=sessionWithCamera("Blueprint.json::begin",{1.2,15.0,23.0});
    if(!verify(editorSession.update(viewWithFunctions)&&editorSession.flush(),"per-document function tabs and cameras checkpoint through presentation owner")||
       !verify(UiEditorSession(dir.filePath("editor_session.json")).state()==viewWithFunctions,"per-document function views reopen atomically")||
       !verify(!editorSession.update(sessionWithCamera("Other.json::begin",{1.,0.,0.})),"session rejects cross-document camera keys")||
       !verify(!editorSession.update(sessionWithCamera("Blueprint.json::begin",{0.,0.,0.})),"session rejects invalid cached function zoom"))return 6;
    if(!verify(editorSession.update({{"page","graph"},{"panelPortrait",.4},{"zoom",1.2}})&&editorSession.flush(),"native UI session atomic checkpoint")||
       !verify(!editorSession.update({{"dirty",true}}),"session refuses document-owned semantic fields")||
       !verify(!editorSession.update({{"zoom",std::numeric_limits<double>::infinity()}}),"session rejects nonfinite camera")||
       !verify(UiEditorSession(dir.filePath("editor_session.json")).state().value("page")=="graph","native UI session reopens without a QML view")||
       !verify(editorSession.update({}),"empty session for initial layout regression"))return 6;
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"EditorSession",&editorSession);
    UiProjectSession projects(dir.filePath("projects"),&documents,nullptr,&folders);
    std::vector<QVariantMap> projectCommands;
    QObject::connect(&projects,&UiProjectSession::commandRequested,[&](const QString& json){projectCommands.push_back(QJsonDocument::fromJson(json.toUtf8()).object().toVariantMap());});
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"Projects",&projects);
    QQmlApplicationEngine engine;
    engine.load(QUrl::fromLocalFile(QString::fromLocal8Bit(argv[1])));
    if(engine.rootObjects().isEmpty())return 2;
    auto item=qobject_cast<QQuickItem*>(engine.rootObjects().first());
    if(!item)return 3;
    QQuickWindow window;window.resize(360,800);item->setParentItem(window.contentItem());
    item->setSize(window.size());window.show();
    auto projectSnapshot=[&](QJsonObject reply){
        QJsonObject snapshot{{"sceneReady",true},{"editableScene",true},{"ownerEpoch","fixture:project"},{"revision","1"},{"documentId","ui:scene"},{"dirty",false},
            {"projectSceneJson",QString::fromUtf8(QJsonDocument(reply).toJson(QJsonDocument::Compact))}};
        item->setProperty("snapshotJson",QString::fromUtf8(QJsonDocument(snapshot).toJson(QJsonDocument::Compact)));
    };
    QString coldSceneId;
    auto coldSnapshot=[&](QJsonObject reply,bool resident){
        QJsonObject snapshot{{"sceneReady",resident},{"editableScene",false},{"sceneKind",resident?"empty":"cold"},{"ownerEpoch","fixture:cold"},
            {"revision",resident?"1":"-1"},{"documentId",resident?coldSceneId:QString()},{"dirty",false},
            {"projectSceneJson",QString::fromUtf8(QJsonDocument(reply).toJson(QJsonDocument::Compact))}};
        item->setProperty("snapshotJson",QString::fromUtf8(QJsonDocument(snapshot).toJson(QJsonDocument::Compact)));
    };
    auto projectCapture=[&]{const auto request=projectCommands.back();const QByteArray bytes="{\"scene\":\"UI_TRANSPORT_FIXTURE\"}";const auto sha=UiProjectStore::hash(bytes);
        const auto folder=dir.filePath("projects/")+request["projectKey"].toString()+"/blobs";if(!QDir().mkpath(folder))return false;
        QSaveFile file(folder+"/"+sha+".bin");if(!file.open(QIODevice::WriteOnly)||file.write(bytes)!=bytes.size()||!file.commit())return false;
        projectSnapshot({{"phase","CAPTURED"},{"requestId",request["requestId"].toString()},{"projectKey",request["projectKey"].toString()},
            {"ownerEpoch","fixture:project"},{"documentId","ui:scene"},{"resourceId","scene:"+UiProjectStore::hash(QByteArray("ui:scene"))},
            {"token",UiProjectStore::newKey()},{"sha256",sha},{"bytes",bytes.size()}});return true;
    };
    auto projectAck=[&]{const auto request=projectCommands.back();projectSnapshot({{"phase","ACKNOWLEDGED"},{"requestId",request["requestId"].toString()},
        {"projectKey",request["projectKey"].toString()},{"ownerEpoch","fixture:project"},{"token",request["token"].toString()},{"manifestSha256",request["manifestSha256"].toString()}});};
    int checks=documentChecks; QStringList pages={"scene","graph","scene","graph","settings","graph"};
    QTimer timer;int stage=0;QElapsedTimer rateScrubHold;QString uiOpenToken,uiSourceId,uiSceneOnlyKey,uiSceneOnlyHash;
    int geometryStep=loadingOnly?3:0;
    const QStringList popupNames={"editor.documentClose","editor.createProject","editor.createGraph","editor.projectHome","editor.projectSwitch","editor.mapSwitch","licenseDialog","editor.objectPreview","graph.references","graph.memberDelete","assetDetails","variableDialog","eventDialog","editorColor","folderEditor","folderDeleteConfirm"};
    const QList<QSize> popupSizes={{360,800},{800,360},{1080,2352},{2352,1080},{360,280}};
    int popupCase=0;bool popupAwait=false;int resourcesPreviewStep=0;
    QObject::connect(&timer,&QTimer::timeout,&app,[&]{
        std::cerr<<"SHELL_STAGE="<<stage<<" ELAPSED_MS="<<suiteClock.elapsed()<<'\n';
        auto check=[&](bool ok,const char* label){
            if(!ok){std::cerr<<"SHELL_FAIL="<<label<<'\n';app.exit(4);return false;}
            ++checks;std::cout<<"CHECK_PASS qml "<<label<<'\n';return true;
        };
        // Do not spin a nested event loop: await real polish/layout on the next tick.
        if(geometryStep==0){
            window.resize(1080,2352);item->setSize(window.size());item->setProperty("androidDensity",3.0);
            QMetaObject::invokeMethod(item->findChild<QObject*>("editor.projectHome"),"close");
            QMetaObject::invokeMethod(item->findChild<QObject*>("editor.createProject"),"open");
            ++geometryStep;return;
        }else if(geometryStep==1){++geometryStep;return;}
        else if(geometryStep==2){
            auto* dialog=item->findChild<QObject*>("editor.createProject");
            auto* background=qvariant_cast<QQuickItem*>(dialog->property("background"));
            const auto rect=background?background->mapRectToScene(background->boundingRect()):QRectF();
            std::cerr<<"CREATE_PROJECT_BOUNDS="<<rect.x()<<","<<rect.y()<<","<<rect.width()<<","<<rect.height()<<'\n';
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/create_project_density3.png");
            if(!check(background&&rect.width()>0&&rect.left()>=-1&&rect.top()>=-1&&rect.right()<=window.width()+1&&rect.bottom()<=window.height()+1,"create project bounds at Android density3"))return;
            QMetaObject::invokeMethod(dialog,"close");
            item->setProperty("androidDensity",1.0);window.resize(360,800);item->setSize(window.size());
            QMetaObject::invokeMethod(item->findChild<QObject*>("editor.projectHome"),"open");
            ++geometryStep;return;
        }
        if(stage==0){
            auto* home=item->findChild<QObject*>("editor.projectHome");
            if(!check(home&&home->property("visible").toBool(),"real project list is the startup entry"))return;
            QMetaObject::invokeMethod(home,"close");
            auto* loading=item->findChild<QObject*>("editor.loadingScreen");
            item->setProperty("snapshotJson",QString::fromUtf8(R"({"loadProgress":{"active":true,"generation":"test1","stage":"Чтение ресурсов","done":0,"total":0}})"));
            if(!check(loading&&item->property("loadingRequested").toBool()&&loading->property("progress").toDouble()<0,"unknown loader work remains indeterminate, never a made-up percent"))return;
            if(!check(loading->property("actualTitle").toString()==QString::fromUtf8("Чтение ресурсов"),"loading presentation uses genuine owner stage"))return;
            item->setProperty("snapshotJson",QString::fromUtf8(R"({"loadProgress":{"active":true,"generation":"test1","stage":"Чтение ресурсов","done":3,"total":10}})"));
            if(!check(std::abs(loading->property("progress").toDouble()-.3)<.0001,"measured work counters produce actual progress"))return;
            item->setProperty("snapshotJson",QString::fromUtf8(R"({"loadProgress":{"active":true,"generation":"map1","target":"MEADOW","stage":"Сборка геометрии","done":0,"total":0}})"));
            {
                auto rows=loading->property("rows").value<QJSValue>();
                if(!check(rows.property("length").toInt()==6&&rows.property(0).property("state").toString()=="done"
                    &&rows.property(2).property("state").toString()=="active"&&rows.property(5).property("state").toString()=="pending",
                    "map load shows the real engine stages in order"))return;
                if(!check(loading->property("heading").toString()==QString::fromUtf8("Карта · Meadow"),"map load names the map being opened"))return;
            }
            item->setProperty("snapshotJson",QString::fromUtf8(R"({"loadProgress":{"active":true,"generation":"map1","target":"MEADOW","stage":"Ошибка непредвиденная","done":0,"total":0}})"));
            if(!check(loading->property("rows").value<QJSValue>().property("length").toInt()==1,"unknown stage keeps the single actual-status row"))return;
            item->setProperty("telemetryJson",QString(R"({"loading":{"active":true,"generation":"map1","target":"MEADOW"}})"));
            item->setProperty("snapshotJson",QString::fromUtf8(R"({"loadProgress":{"active":false,"generation":"map1","stage":"Готово","done":10,"total":10}})"));
            if(!check(!item->property("loadingRequested").toBool(),"real completion releases loading without a decorative hold timer"))return;
            window.resize(800,360);item->setSize(window.size());
            item->setProperty("hostResumeSerial",2);
            if(!check(!item->property("loadingRequested").toBool(),"return and landscape cannot restore completed load from stale telemetry"))return;
            {QEventLoop settle;QTimer::singleShot(240,&settle,&QEventLoop::quit);settle.exec();}
            if(!check(!loading->property("visible").toBool()&&!item->property("modalBlocked").toBool(),
                "completed load cover releases actual input surface after rotation"))return;
            window.resize(360,800);item->setSize(window.size());
            item->setProperty("snapshotJson",QString::fromUtf8(R"({"sceneReady":true,"worldSchema":[
                {"id":"env.time","group":"Orrery","type":"number","label":"Время суток","min":0,"max":23.99,"step":0.01},
                {"id":"sky.cloud_coverage","group":"Orrery","type":"number","label":"Покрытие","min":0,"max":1,"step":0.01},
                {"id":"sky.cloud_density","group":"Orrery","type":"number","label":"Плотность","min":0,"max":1,"step":0.01},
                {"id":"sky.orrery_cloud_dome","group":"Orrery","type":"bool","label":"Caelion"}],
                "worldValues":{"env.time":11.73,"sky.cloud_coverage":0.42,"sky.cloud_density":0.67,"sky.orrery_cloud_dome":true}})"));
            item->setProperty("sceneDock",QString("world"));
            {QEventLoop settle;QTimer::singleShot(250,&settle,&QEventLoop::quit);settle.exec();}
            auto* world=item->findChild<QObject*>("world.properties");
            if(!check(world&&world->property("schema").value<QJSValue>().property("length").toInt()==4
                &&std::abs(world->property("values").value<QJSValue>().property("env.time").toNumber()-11.73)<.0001,
                "Orrery exposes editable fractional time and independent cloud settings"))return;
            item->setProperty("sceneDock",QString(""));
            item->setProperty("snapshotJson",QString("{}"));
            item->setProperty("telemetryJson",QString("{}"));
            if(loadingOnly){std::cout<<"LOADING_AND_ORRERY_UI PASS\nEDITOR_SHELL_CHECKS="<<checks<<" PASS\n";app.exit(0);return;}
            if(!check(item->property("snapshot").value<QJSValue>().property("revision").isUndefined(),"empty snapshot"))return;
            if(!check(item->property("worldGroups").value<QJSValue>().property("length").toInt()==6,"world sections fall back to the legacy six before a snapshot"))return;
            item->setProperty("snapshotJson",QString::fromUtf8(R"({"worldSchema":[{"id":"wind.speed","group":"Ветер"},{"id":"render.fxaa","group":"Рендер"},{"id":"weather.rain","group":"Погода"}]})"));
            {
                auto groups=item->property("worldGroups").value<QJSValue>();
                if(!check(groups.property("length").toInt()==3&&groups.property(0).toString()==QString::fromUtf8("Рендер")
                    &&groups.property(1).toString()==QString::fromUtf8("Ветер"),"world sections come from the engine schema, known order first"))return;
            }
            item->setProperty("snapshotJson",QString(R"({"sceneReady":true,"ownerEpoch":"fixture:1","revision":"4","documentId":"doc","selectedId":"entity","selectedName":"Cube","objects":[{"id":"entity","name":"Cube"}],"properties":[],"values":{},"assets":[{"id":"asset","name":"Test","type":"GLB"}]})"));
        }else if(stage==1){
            if(!check(item->property("lastViewport").value<QJSValue>().property("active").toBool(),"late scene readiness enables camera input without panel toggle"))return;
            {
                // Sky/weather editor frame: same rows the Activity registers (FilamentGlbPreviewActivity
                // ensureQtEditorSettings), values here are a host fixture, not engine readback.
                // Loading frame (map stage rows) after the readiness check; fade is 180 ms.
                const QString savedLoadSnapshot=item->property("snapshotJson").toString();
                item->setProperty("snapshotJson",QString::fromUtf8(R"({"loadProgress":{"active":true,"generation":"map2","target":"MEADOW","stage":"Сборка геометрии","done":0,"total":0}})"));
                {QEventLoop settle;QTimer::singleShot(400,&settle,&QEventLoop::quit);settle.exec();}
                window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/loading_map_stages.png");
                item->setProperty("snapshotJson",savedLoadSnapshot);
                {QEventLoop settle;QTimer::singleShot(300,&settle,&QEventLoop::quit);settle.exec();}
                const QString savedSnapshot=item->property("snapshotJson").toString(),savedDock=item->property("sceneDock").toString();
                item->setProperty("snapshotJson",QString::fromUtf8(R"J({"sceneReady":true,"worldSchema":[
                  {"id":"weather.smart","label":"Умная погода","group":"Погода","type":"bool","min":0,"max":1,"step":1,"unit":""},
                  {"id":"weather.rain","label":"Дождь","group":"Погода","type":"number","min":0,"max":1,"step":0.01,"unit":""},
                  {"id":"weather.snow","label":"Снег","group":"Погода","type":"number","min":0,"max":1,"step":0.01,"unit":""},
                  {"id":"weather.dust","label":"Пыль","group":"Погода","type":"number","min":0,"max":1,"step":0.01,"unit":""},
                  {"id":"weather.fog","label":"Туман","group":"Погода","type":"number","min":0,"max":1,"step":0.01,"unit":""},
                  {"id":"weather.lightning","label":"Гроза (потенциал)","group":"Погода","type":"number","min":0,"max":1,"step":0.01,"unit":""},
                  {"id":"weather.wetness","label":"Влажность поверхностей","group":"Погода","type":"number","min":0,"max":1,"step":0.01,"unit":""},
                  {"id":"surface.puddles","label":"Лужи (вручную)","group":"Погода","type":"number","min":0,"max":1,"step":0.01,"unit":""},
                  {"id":"wind.speed","label":"Скорость ветра","group":"Ветер","type":"number","min":0,"max":1,"step":0.01,"unit":""},
                  {"id":"env.time_speed","label":"Скорость времени","group":"Небо","type":"number","min":0,"max":8,"step":0.05,"unit":"×"},
                  {"id":"sky.sun_disk","label":"Размер солнца","group":"Солнце и Луна","type":"number","min":0.25,"max":2,"step":0.01,"unit":"×"},
                  {"id":"weather.cloud_coverage","label":"Покрытие облаками","group":"Облака","type":"number","min":0,"max":1,"step":0.01,"unit":""}],
                  "worldValues":{"weather.smart":false,"weather.rain":0.65,"weather.snow":0,"weather.dust":0.05,"weather.fog":0.3,"weather.lightning":0.4,"weather.wetness":0.7,"surface.puddles":0.5,"wind.speed":0.35,"env.time_speed":1,"sky.sun_disk":1,"weather.cloud_coverage":0.8}})J"));
                item->setProperty("worldGroup",QString::fromUtf8("Погода"));item->setProperty("sceneDock",QString("world"));
                {QEventLoop settle;QTimer::singleShot(300,&settle,&QEventLoop::quit);settle.exec();}
                window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/world_weather_editor.png");
                item->setProperty("sceneDock",savedDock);item->setProperty("worldGroup",QString::fromUtf8("Рендер"));
                item->setProperty("snapshotJson",savedSnapshot);
            }
            if(!check(item->property("snapshot").value<QJSValue>().property("revision").toString()=="4","snapshot admitted"))return;
            item->setProperty("snapshotJson",QString("not-json"));
            if(!check(item->property("snapshot").value<QJSValue>().property("revision").toString()=="4","malformed keeps previous"))return;
            item->setProperty("snapshotJson",QString("[]"));
            if(!check(item->property("snapshot").value<QJSValue>().property("revision").toString()=="4","array snapshot cannot replace an admitted owner DTO"))return;
        }else if(stage<=7){
            item->setProperty("page",pages[stage-2]);
            if(!check(item->property("page").toString()==pages[stage-2],"page selection"))return;
        }else if(stage==8){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/graph_portrait.png");
            window.resize(800,360);item->setSize(window.size());
            if(!check(item->width()==800 && item->height()==360,"landscape bounds"))return;
            if(!check(preferences.setStyle("element","editor.shell","radius",6),"same style owner"))return;
        }else if(stage==9){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/graph_landscape.png");
            if(!check(item->property("snapshot").value<QJSValue>().property("selectedId").toString()=="entity","rotation retains selection"))return;
            item->setProperty("page","scene");
        }else if(stage==10){
            // Offscreen Qt has no Android vsync/foreground animation driver.
            // Polish the actual layout and invoke the production publisher explicitly.
            window.grabWindow();QMetaObject::invokeMethod(item,"publishViewport");
            auto rect=item->property("lastViewport").value<QJSValue>();
            std::cerr<<"VIEWPORT_LANDSCAPE="<<QJsonDocument(QJsonObject::fromVariantMap(rect.toVariant().toMap())).toJson(QJsonDocument::Compact).constData()<<" wide="<<item->property("wide").toBool()<<" scale="<<item->property("uiScale").toDouble()<<'\n';
            if(!check(rect.property("active").toBool()&&rect.property("x").toNumber()>0&&rect.property("width").toNumber()>.9&&rect.property("inputX").toNumber()>rect.property("x").toNumber(),"stable landscape surface reserves input for navigation and tools"))return;
            auto image=window.grabWindow();
            image.save(QString::fromLocal8Bit(argv[2])+"/scene_landscape.png");
            const int x=int((rect.property("x").toNumber()+rect.property("width").toNumber()/2)*window.width());
            const int y=int((rect.property("y").toNumber()+rect.property("height").toNumber()/2)*window.height());
            if(!check(image.pixelColor(x,y).alpha()==0,"viewport is transparent not fake scene")||
               !check(image.pixelColor(20,20).alpha()==255,"toolbar is opaque"))return;
            window.resize(1080,2400);item->setSize(window.size());item->setProperty("androidDensity",3.0);
        }else if(stage==11){
            window.grabWindow();QMetaObject::invokeMethod(item,"publishViewport");
            if(!check(item->property("uiScale").toDouble()==3.0,"physical pixel Android host density normalized once"))return;
            auto rect=item->property("lastViewport").value<QJSValue>();
            if(!check(rect.property("x").toNumber()==0&&rect.property("width").toNumber()==1&&rect.property("y").toNumber()>0.1,"portrait viewport normalized under density"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/scene_portrait_density3.png");
            item->setProperty("sceneDock","properties");
            if(!check(!item->property("lastViewport").value<QJSValue>().property("active").toBool(),"opening dock immediately closes stale camera input aperture"))return;
        }else if(stage==12){
            window.grabWindow();QMetaObject::invokeMethod(item,"publishViewport");
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/scene_properties_portrait.png");
            auto rect=item->property("lastViewport").value<QJSValue>();
            if(!check(rect.property("height").toNumber()>0.7&&rect.property("inputHeight").toNumber()<rect.property("height").toNumber(),"property dock clips camera input without resizing native surface"))return;
            item->setProperty("backSerial",1);
            if(!check(item->property("sceneDock").toString().isEmpty()&&item->property("page").toString()=="scene","Back closes dock not editor"))return;
            item->setProperty("page","settings");item->setProperty("settingsReturn","scene");item->setProperty("backSerial",2);
            if(!check(item->property("page").toString()=="scene","Back returns to Qt scene"))return;
            QMetaObject::invokeMethod(item,"openAssets");
            if(!check(item->property("page").toString()=="scene"&&item->property("sceneDock").toString()=="assets","resources open under live scene not replacing document"))return;
        }else if(stage==13){
            window.grabWindow();QMetaObject::invokeMethod(item,"publishViewport");
            auto rect=item->property("lastViewport").value<QJSValue>();
            if(!check(rect.property("active").toBool()&&rect.property("height").toNumber()>0.7&&rect.property("inputHeight").toNumber()<rect.property("height").toNumber(),"asset dock reserves input without moving camera projection"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/scene_assets_portrait.png");
            item->setProperty("page","graph");
        }else if(stage==14){
            auto graph=item->findChild<QObject*>("graphView");
            if(!check(graph&&graph->findChild<QObject*>("graphPinch"),"actual graph has two-touch pinch handler"))return;
            graph->setProperty("zoom",1.25);graph->setProperty("panX",-37.0);graph->setProperty("panY",42.0);
            QVariantMap output{{"id","n2:exec.next"},{"output",true}};
            QVariantMap input{{"id","n1:exec.in"},{"output",false}};
            if(!check(QMetaObject::invokeMethod(graph,"choosePin",Q_ARG(QVariant,output)),"tap output dispatched")||
               !check(graph->property("pendingPin").toString()=="n2:exec.next","tap output armed")||
               !check(QMetaObject::invokeMethod(graph,"choosePin",Q_ARG(QVariant,input)),"tap input dispatched")||
               !check(gameGraph.snapshot()["draft"].toMap()["active"].toBool()&&graph->property("pendingPin").toString().isEmpty(),"tap connection opens draft and uses typed owner"))return;
            if(!check(gameGraph.action("draft.cancel"),"test connection cancelled safely"))return;
            window.resize(1200,2400);item->setSize(window.size());
        }else if(stage==15){
            auto graph=item->findChild<QObject*>("graphView");
            if(!check(graph->property("zoom").toDouble()==1.25&&graph->property("panX").toDouble()==-37.0,"resize does not reset graph camera"))return;
            QVariant point;
            if(!check(QMetaObject::invokeMethod(graph,"pinPoint",Q_RETURN_ARG(QVariant,point),Q_ARG(QVariant,QString("n1:exec.in"))),"drop target resolves exact current layout"))return;
            auto p=point.value<QJSValue>();
            graph->setProperty("pendingPin","n2:exec.next");graph->setProperty("wireDragging",true);
            const double x=p.property("x").toNumber()*1.25-37.0,y=p.property("y").toNumber()*1.25+42.0;
            if(!check(QMetaObject::invokeMethod(graph,"finishWire",Q_ARG(QVariant,x),Q_ARG(QVariant,y)),"drag drop dispatched")||
               !check(gameGraph.snapshot()["draft"].toMap()["active"].toBool()&&!graph->property("wireDragging").toBool()&&graph->property("pendingPin").toString().isEmpty(),"drag drop uses same typed connection owner"))return;
            gameGraph.action("draft.cancel");
            auto dialog=item->findChild<QObject*>("eventDialog");
            if(!check(dialog&&dialog->property("scale").toDouble()==3.0,"dialog inherits explicit Android presentation scale"))return;
            QMetaObject::invokeMethod(dialog,"open");
            auto create=item->findChild<QObject*>("eventCreate");
            if(!check(create&&!create->property("enabled").toBool(),"empty event cannot be submitted"))return;
        }else if(stage==16){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/event_dialog_density3.png");
            auto dialog=item->findChild<QObject*>("eventDialog");QMetaObject::invokeMethod(dialog,"close");
            item->setProperty("workspaceFocus",true);
            item->setProperty("backSerial",3);
            if(!check(!item->property("workspaceFocus").toBool(),"Back restores panels without old UI"))return;
            item->setProperty("androidDensity",1.0);window.resize(360,800);item->setSize(window.size());item->setProperty("page","graph");
            gameGraph.selectFunction("begin");gameGraph.move("n2",40,40);gameGraph.move("n3",40,260);
            gameGraph.unlink("n2:value","n3:arg.0");
        }else if(stage==17){
            auto graph=item->findChild<QObject*>("graphView");
            graph->setProperty("initialized",true); // Freeze this test camera, not the entry-centering timer.
            graph->setProperty("zoom",1.0);graph->setProperty("panX",24.0);graph->setProperty("panY",24.0);
            graph->setProperty("pendingPin",QString());
            auto surface=graph->findChild<QQuickItem*>("graphSurface");
            if(!check(surface,"real input surface available"))return;
            auto pinPosition=[&](const QString& id){QVariant point;QMetaObject::invokeMethod(graph,"pinPoint",Q_RETURN_ARG(QVariant,point),Q_ARG(QVariant,id));auto p=point.value<QJSValue>();return surface->mapToScene(QPointF(p.property("x").toNumber()+24,p.property("y").toNumber()+24));};
            auto send=[&](QEvent::Type type,QPointF p){auto button=type==QEvent::MouseMove?Qt::NoButton:Qt::LeftButton;auto buttons=type==QEvent::MouseButtonRelease?Qt::NoButton:Qt::LeftButton;QMouseEvent event(type,p,p,button,buttons,Qt::NoModifier);QCoreApplication::sendEvent(&window,&event);QCoreApplication::processEvents();};
            auto linked=[&](){for(const auto& value:gameGraph.snapshot()["links"].toList()){auto l=value.toMap();if(l["from"]=="n2:value"&&l["to"]=="n3:arg.0")return true;}return false;};
            auto input=pinPosition("n3:arg.0"),output=pinPosition("n2:value");input.rx()-=10;
            send(QEvent::MouseButtonPress,input);send(QEvent::MouseButtonRelease,input);
            if(!check(graph->property("pendingPin").toString()=="n3:arg.0","actual tap outside node hits visible input circle"))return;
            send(QEvent::MouseButtonPress,output);send(QEvent::MouseButtonRelease,output);
            if(!linked())std::cerr<<"POINTER_LINK_DIAGNOSTIC="<<QJsonDocument(QJsonObject{{"pending",graph->property("pendingPin").toString()},{"reason",gameGraph.reason()},{"links",QJsonArray::fromVariantList(gameGraph.snapshot()["links"].toList())},{"zoom",graph->property("zoom").toDouble()},{"panX",graph->property("panX").toDouble()},{"panY",graph->property("panY").toDouble()}}).toJson(QJsonDocument::Compact).constData()<<'\n';
            if(!check(graph->property("pendingPin").toString().isEmpty()&&linked(),"input-first tap creates native link"))return;
            gameGraph.unlink("n2:value","n3:arg.0");
            send(QEvent::MouseButtonPress,input);send(QEvent::MouseMove,output);send(QEvent::MouseButtonRelease,output);
            if(!linked()){auto area=graph->findChild<QObject*>("graphBlankArea");std::cerr<<"DRAG_LINK_DIAGNOSTIC="<<QJsonDocument(QJsonObject{{"pending",graph->property("pendingPin").toString()},{"reason",gameGraph.reason()},{"moved",area->property("moved").toBool()},{"held",area->property("held").toBool()},{"cancelled",area->property("cancelled").toBool()},{"pressedPin",area->property("pressedPin").value<QJSValue>().toVariant().toMap().value("id").toString()},{"wire",graph->property("wireDragging").toBool()}}).toJson(QJsonDocument::Compact).constData()<<'\n';}
            if(!check(graph->property("pendingPin").toString().isEmpty()&&!graph->property("wireDragging").toBool()&&linked(),"input-to-output pointer drag creates native link"))return;
            auto blank=surface->mapToScene(QPointF(330,590));
            graph->setProperty("selectedNode","n2");send(QEvent::MouseButtonPress,blank);send(QEvent::MouseButtonRelease,blank);
            if(!check(graph->property("selectedNode").toString().isEmpty(),"actual blank tap deselects without moving document"))return;
            item->setProperty("graphDock","structure");
        }else if(stage==18){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/blueprint_structure.png");
            item->setProperty("graphDock",QString());item->setProperty("page","settings");
        }else if(stage==19){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/settings.png");
            auto row=visibleItem(item,"row:accent");
            if(!check(row&&QMetaObject::invokeMethod(row,"openColor"),"swatch opens shared workspace picker"))return;
            auto color=item->findChild<QObject*>("editorColor");
            if(!check(color&&!color->property("alphaAllowed").toBool(),"UI accent picker explicitly excludes alpha"))return;
        }else if(stage==20){
            auto image=window.grabWindow();image.save(QString::fromLocal8Bit(argv[2])+"/color_picker.png");
            auto color=item->findChild<QObject*>("editorColor");
            auto wheel=color->findChild<QQuickItem*>("colorWheel");
            if(!check(wheel,"picker has actual painted color wheel"))return;
            const double r=std::min(wheel->width(),wheel->height())/2;
            auto redPoint=wheel->mapToScene(QPointF(r*1.7,r));auto red=image.pixelColor(qRound(redPoint.x()),qRound(redPoint.y()));
            if(!(red.red()>red.green()+80&&red.red()>red.blue()+80)){
                // Canvas paints on a later frame than the popup opens; allow one bounded frame wait,
                // the pixel must still come from the real painted wheel.
                QEventLoop settle;QTimer::singleShot(300,&settle,&QEventLoop::quit);settle.exec();
                image=window.grabWindow();image.save(QString::fromLocal8Bit(argv[2])+"/color_picker.png");
                red=image.pixelColor(qRound(redPoint.x()),qRound(redPoint.y()));
            }
            if(!check(red.red()>red.green()+80&&red.red()>red.blue()+80,"wheel produces real hue pixels, not empty Canvas"))return;
            auto apply=color->findChild<QObject*>("color.apply");
            color->setProperty("draft",QColor("#acd5c2"));QMetaObject::invokeMethod(apply,"clicked");
            if(!check(preferences.values()["accent"]=="#acd5c2","color Apply uses shared preference validation and owner"))return;
            item->setProperty("advanced",true);
        }else if(stage==21){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/settings_advanced.png");
            item->setProperty("page","graph");item->setProperty("graphDock","structure");
            auto dialog=item->findChild<QObject*>("variableDialog");QMetaObject::invokeMethod(dialog,"editVariable",Q_ARG(QVariant,QVariant()));
        }else if(stage==22){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/variable_dialog.png");
            auto name=visibleItem(window.contentItem(),"variable.name"),initial=visibleItem(window.contentItem(),"variable.initial"),submit=visibleItem(window.contentItem(),"variable.save");
            if(!check(name&&initial&&submit,"real variable form fields are visible"))return;
            if(!check(submit->width()>60,"reused button text retains intrinsic width while hidden then shown"))return;
            const auto frame=window.grabWindow();const auto origin=submit->mapToScene(QPointF(0,0));int captionPixels=0;
            for(int y=qRound(origin.y())+3;y<qRound(origin.y()+submit->height())-3;y++)for(int x=qRound(origin.x())+3;x<qRound(origin.x()+submit->width())-3;x++)if(frame.rect().contains(x,y)&&frame.pixelColor(x,y).red()>140&&frame.pixelColor(x,y).green()>140)++captionPixels;
            if(!check(captionPixels>20,"save button caption is physically painted, not merely a text property"))return;
            name->setProperty("text","energy");initial->setProperty("text","2.5");QMetaObject::invokeMethod(submit,"clicked");
            auto members=gameGraph.snapshot()["variables"].toList();
            if(!check(members.back().toMap()["name"]=="energy"&&members.back().toMap()["initial"].toDouble()==2.5,"QML form creates actual native variable"))return;
            item->setProperty("page","scene");item->setProperty("sceneDock","assets");item->setProperty("requestedAssetId","asset");
            auto snapshot=item->property("snapshot").value<QJSValue>().toVariant().toMap();
            snapshot["inspectedAsset"]=QVariantMap{{"id","asset"},{"name","Material"},{"type","MATERIAL"},{"source","test/material"},{"bytes","1234"},{"dependencies",QVariantList{"texture"}}};
            item->setProperty("snapshotJson",QString::fromUtf8(QJsonDocument(QJsonObject::fromVariantMap(snapshot)).toJson()));
        }else if(stage==23){
            auto details=item->findChild<QObject*>("assetDetails");
            if(!check(details&&details->property("visible").toBool(),"registry detail opens from matching owner snapshot"))return;
            QMetaObject::invokeMethod(item,"publishViewport");
            if(!check(!item->property("lastViewport").value<QJSValue>().property("active").toBool(),"asset modal blocks native scene camera"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/asset_details.png");
            QMetaObject::invokeMethod(details,"close");item->setProperty("filesMode",true);item->setProperty("showFolderTree",true);
        }else if(stage==24){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/folder_tree.png");
            if(!check(visibleItem(item,"editor.folderTree"),"portrait folder tree is reachable"))return;
            item->setProperty("page","graph");item->setProperty("graphDock",QString());
            auto graph=item->findChild<QObject*>("graphView");QMetaObject::invokeMethod(graph,"showPaletteAt",Q_ARG(QVariant,160),Q_ARG(QVariant,180),Q_ARG(QVariant,false));
        }else if(stage==25){
            auto search=visibleItem(window.contentItem(),"graphPaletteSearch");
            if(!check(search,"categorized node palette opens real search field"))return;
            search->setProperty("text",QString::fromUtf8("умн"));
        }else if(stage==26){
            auto palette=item->findChild<QObject*>("graphPalette");auto search=visibleItem(window.contentItem(),"graphPaletteSearch");
            if(!check(palette->property("rows").value<QJSValue>().property("length").toInt()==1,"Russian node search finds one Multiply"))return;
            search->setProperty("text","mul");
            if(!check(palette->property("rows").value<QJSValue>().property("length").toInt()==1,"English alias search finds same Multiply"))return;
            search->setProperty("text","float");
            const auto floatRows=palette->property("rows").value<QJSValue>();int constants=0;QSet<QString> expectedActions,foundActions;
            for(const auto& variable:documents.active()->snapshot()["variables"].toList()){auto v=variable.toMap();if(v["type"]=="float")for(const auto& kind:{"Read","Write"})expectedActions.insert(QString(kind)+":"+v["name"].toString());}
            for(int i=0;i<floatRows.property("length").toInt();++i){const auto row=floatRows.property(i);if(row.property("kind").toString()=="Number")++constants;else foundActions.insert(row.property("kind").toString()+":"+row.property("target").toString());}
            if(!check(constants==1&&foundActions==expectedActions&&floatRows.property("length").toInt()==1+expectedActions.size(),"Float alias finds Number and both actions for every actual Float variable"))return;
            search->setProperty("text",QString());
        }else if(stage==27){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/node_palette.png");
            auto palette=item->findChild<QObject*>("graphPalette");QMetaObject::invokeMethod(palette,"close");
            item->setProperty("page","settings");item->setProperty("advanced",true);
        }else if(stage==28){
            auto row=visibleItem(item,"row:text");
            if(!check(row&&QMetaObject::invokeMethod(row,"openColor"),"text color opens the same shared color sheet"))return;
            auto color=item->findChild<QObject*>("editorColor");color->setProperty("draft",QColor("black"));
            auto apply=color->findChild<QObject*>("color.apply");QMetaObject::invokeMethod(apply,"clicked");
            if(!check(color->property("visible").toBool()&&!color->property("feedback").toString().isEmpty()&&preferences.values()["text"]!="#000000","native contrast rejection stays inline and preserves readable theme"))return;
            QMetaObject::invokeMethod(color,"controlHs",Q_ARG(QVariant,.6),Q_ARG(QVariant,.8));
            QMetaObject::invokeMethod(color,"controlValue",Q_ARG(QVariant,0.0));
            QMetaObject::invokeMethod(color,"controlHs",Q_ARG(QVariant,.7),Q_ARG(QVariant,.9));
            QMetaObject::invokeMethod(color,"controlValue",Q_ARG(QVariant,.8));
            const auto hsv=color->property("draft").value<QColor>();
            if(!check(std::abs(hsv.hsvHueF()-.7)<.01&&std::abs(hsv.hsvSaturationF()-.9)<.01,"hue and saturation survive a zero-value black intermediate"))return;
            QMetaObject::invokeMethod(color,"close");item->setProperty("advanced",false);
        }else if(stage==29){
            auto grip=visibleItem(item,"preference:number-drag:fontSize");
            if(!check(grip,"numeric scrub grip is visible in compact inline row"))return;
            auto* numeric=grip->parentItem()->parentItem();
            auto minBefore=numeric->property("minimum"),maxBefore=numeric->property("maximum"),stepBefore=numeric->property("step");
            numeric->setProperty("minimum",-1000000.);numeric->setProperty("maximum",1000000.);numeric->setProperty("step",.01);numeric->setProperty("originValue",0.);numeric->setProperty("displacement",90.);
            auto broad=numeric->property("speed").toDouble();
            if(!check(broad>0&&broad<=1,"broad numeric validation bounds do not cause huge scrub jumps"))return;
            numeric->setProperty("minimum",0.);numeric->setProperty("maximum",1.);numeric->setProperty("step",.001);
            auto narrow=numeric->property("speed").toDouble();numeric->setProperty("sensitivity",.25);
            if(!check(narrow>0&&narrow<broad&&std::abs(numeric->property("speed").toDouble()-narrow*.25)<1e-8,"range and explicit sensitivity scale actual shared numeric control"))return;
            numeric->setProperty("displacement",-90.);
            if(!check(numeric->property("speed").toDouble()<0,"left gesture decreases without vertical direction"))return;
            numeric->setProperty("minimum",minBefore);numeric->setProperty("maximum",maxBefore);numeric->setProperty("step",stepBefore);numeric->setProperty("sensitivity",1.);numeric->setProperty("displacement",0.);
            auto p=grip->mapToScene(QPointF(grip->width()/2,grip->height()/2));
            QMouseEvent press(QEvent::MouseButtonPress,p,p,Qt::LeftButton,Qt::LeftButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&press);
            p.rx()+=80;QMouseEvent move(QEvent::MouseMove,p,p,Qt::NoButton,Qt::LeftButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&move);
            rateScrubHold.start();
        }else if(stage==30){
            // The offscreen Qt animation clock is not synchronized with this QTimer.
            // Keep the actual pointer held until an owner edit arrives, with a hard
            // 500ms bound; do not demand the first 40ms QML tick before an 80ms test tick.
            if(preferences.values()["fontSize"].toInt()<=13&&rateScrubHold.elapsed()<500)return;
            auto grip=visibleItem(item,"preference:number-drag:fontSize");auto p=grip->mapToScene(QPointF(grip->width()/2+80,grip->height()/2));
            QMouseEvent release(QEvent::MouseButtonRelease,p,p,Qt::LeftButton,Qt::NoButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&release);
            if(!check(preferences.values()["fontSize"].toInt()>13,"held rate-scrub changes actual preference through existing owner"))return;
            preferences.setValue("fontSize",13);
            auto menu=item->findChild<QObject*>("editor.menu");QMetaObject::invokeMethod(menu,"actionTriggered",Q_ARG(QString,QString("licenses")));
        }else if(stage==31){
            auto license=item->findChild<QObject*>("licenseDialog");
            if(!check(license&&license->property("visible").toBool()&&license->property("document").toString().contains("MIT License"),"licenses are readable in actual UI, not only bundled metadata"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/licenses.png");QMetaObject::invokeMethod(license,"close");
            item->setProperty("page","graph");item->setProperty("graphDock","structure");
            if(!check(gameGraph.addEvent("Loop",false),"function created with existing native member owner"))return;
            QMetaObject::invokeMethod(item,"openFunction",Q_ARG(QVariant,QString("Loop")));
        }else if(stage==32){
            if(!check(item->property("openFunctions").value<QJSValue>().toVariant().toList().contains("Loop"),"function opens as document-local tab"))return;
            auto grip=item->findChild<QQuickItem*>("editor.dockGrip");
            if(!check(grip&&grip->height()>=48,"dock header has finger-sized input without inflating visible handle"))return;
            auto p=grip->mapToScene(QPointF(grip->width()/2,24));
            QMouseEvent press(QEvent::MouseButtonPress,p,p,Qt::LeftButton,Qt::LeftButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&press);
            p.ry()-=60;QMouseEvent move(QEvent::MouseMove,p,p,Qt::NoButton,Qt::LeftButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&move);
            if(!check(item->property("dockDragging").toBool(),"dock header captures actual drag gesture"))return;
            QMouseEvent release(QEvent::MouseButtonRelease,p,p,Qt::LeftButton,Qt::NoButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&release);
            if(!check(!item->property("dockDragging").toBool(),"dock releases captured gesture"))return;
            auto graph=item->findChild<QQuickItem*>("graphView");graph->setProperty("zoom",1.3);graph->setProperty("panX",37.0);graph->setProperty("panY",19.0);
            QMetaObject::invokeMethod(item,"checkpointSession");
            if(!check(editorSession.flush()&&editorSession.state().value("page")=="graph","UI session checkpoint has actual active graph"))return;
        }else if(stage==33){
            item->setParentItem(nullptr);delete item;item=nullptr;
            QQmlComponent component(&engine,QUrl::fromLocalFile(QString::fromLocal8Bit(argv[1])));
            item=qobject_cast<QQuickItem*>(component.create());
            if(!check(item,"same engine recreates QML presentation without replacing native owners"))return;
            item->setParent(&engine);item->setParentItem(window.contentItem());item->setSize(window.size());
        }else if(stage==34){
            auto graph=item->findChild<QQuickItem*>("graphView");
            if(!check(item->property("page").toString()=="graph"&&item->property("graphDock").toString()=="structure","graph and panel survive QML view destruction")||
               !check(gameGraph.snapshot().value("activeFunction")=="Loop"&&item->property("openFunctions").value<QJSValue>().toVariant().toList().contains("Loop"),"function tabs and native active member survive presentation recreation")||
               !check(graph&&std::abs(graph->property("zoom").toDouble()-1.3)<.001&&graph->property("panX").toDouble()==37,"graph camera survives presentation recreation"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/session_restored.png");
            auto wires=item->findChild<QQuickItem*>("graph.wires");
            if(wires)std::cerr<<"RESTORED_CANVAS available="<<wires->property("available").toBool()<<" size="<<wires->width()<<"x"<<wires->height()<<'\n';
            QMetaObject::invokeMethod(wires,"requestPaint");
        }else if(stage==35){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/session_repaint.png");
            QVariant opened;QMetaObject::invokeMethod(item,"openGraphFile",Q_RETURN_ARG(QVariant,opened),Q_ARG(QVariant,QString::fromUtf8("Щит.json")),Q_ARG(QVariant,true));
            if(!check(opened.toBool()&&documents.activeRef()==QString::fromUtf8("Щит.json"),"QML opens second file through native workspace"))return;
        }else if(stage==36){
            if(!check(item->property("graphOwner").value<QObject*>()==documents.active(),"graph presenter follows actual selected document owner")||
               !check(documents.active()->setVariable("damage","damage","float","26",true,true),"modify selected second document without changing first"))return;
            QMetaObject::invokeMethod(item,"requestCloseDocument",Q_ARG(QVariant,QString::fromUtf8("Щит.json")));
        }else if(stage==37){
            auto dialog=item->findChild<QObject*>("editor.documentClose");
            if(!check(dialog&&dialog->property("visible").toBool()&&documents.active()->dirty(),"QML dirty close opens real save-discard-cancel dialog"))return;
            QMetaObject::invokeMethod(dialog,"close");
            QVariantMap model{{"kind","graph"},{"ref","Blueprint.json"}};
            QMetaObject::invokeMethod(item,"selectDocument",Q_ARG(QVariant,model));
        }else if(stage==38){
            auto graph=item->findChild<QQuickItem*>("graphView");
            if(!check(documents.active()==&gameGraph&&gameGraph.snapshot().value("activeFunction")=="Loop","switch back restores native file and active function")||
               !check(std::abs(graph->property("zoom").toDouble()-1.3)<.001&&graph->property("panX").toDouble()==37,"document-local camera remains separate across files"))return;
            if(!check(item->property("openFunctions").value<QJSValue>().toVariant().toList().contains("Loop"),"document switch restores its open function tabs"))return;
            QMetaObject::invokeMethod(item,"checkpointSession");
            auto views=editorSession.state().value("documentViews").toMap();
            if(!check(views.value("Blueprint.json").toMap().value("cameras").toMap().size()>0,"current function camera is retained in native session")||
               !check(editorSession.flush(),"function camera session durable flush"))return;
        }else if(stage==39){
            // Close through the real QML adapter; then reintroduce the default file
            // WITHOUT a QML view to model the cold native-workspace default entry.
            const auto rows=documents.documents();
            for(const auto& value:rows){item->setProperty("closeDocumentRef",value.toMap().value("ref"));QMetaObject::invokeMethod(item,"finishCloseDocument",Q_ARG(QVariant,QString("discard")));}
            if(!check(documents.documents().isEmpty()&&item->property("page").toString()=="scene","last document close returns to scene without phantom tab"))return;
            QMetaObject::invokeMethod(item,"checkpointSession");
            if(!check(editorSession.flush()&&editorSession.state().value("openDocuments").toList().isEmpty(),"closed-all document state is explicitly checkpointed"))return;
            item->setParentItem(nullptr);delete item;item=nullptr;
            if(!check(documents.openFile("Blueprint.json"),"cold workspace may begin with compatibility default file"))return;
        }else if(stage==40){
            QQmlComponent component(&engine,QUrl::fromLocalFile(QString::fromLocal8Bit(argv[1])));
            item=qobject_cast<QQuickItem*>(component.create());
            if(!check(item,"recreate after last document closed"))return;
            item->setParent(&engine);item->setParentItem(window.contentItem());item->setSize(window.size());
            if(!check(documents.documents().isEmpty()&&item->property("page").toString()=="scene","empty saved document list does not reopen default Blueprint"))return;
            item->setProperty("snapshotJson",QString(R"({"sceneReady":true,"editableScene":false,"undoCount":1,"redoCount":1})"));
        }else if(stage==41){
            window.grabWindow();QMetaObject::invokeMethod(item,"publishViewport");
            auto save=item->findChild<QObject*>("editor.save"),undo=item->findChild<QObject*>("editor.undo"),redo=item->findChild<QObject*>("editor.redo");
            if(!check(item->property("lastViewport").value<QJSValue>().property("active").toBool(),"resident camera works without authoring controller")||
               !check(save&&!save->property("enabled").toBool()&&undo&&!undo->property("enabled").toBool()&&redo&&!redo->property("enabled").toBool(),"camera readiness cannot enable scene authoring actions"))return;
            QVariant accepted;QMetaObject::invokeMethod(item,"saveDocument",Q_RETURN_ARG(QVariant,accepted));
            if(!check(!accepted.toBool(),"menu save also refuses a scene without authoring owner"))return;
            item->setProperty("snapshotJson",QString(R"({"sceneReady":true,"editableScene":true})"));
            if(!check(save->property("enabled").toBool(),"authoring owner independently enables scene save"))return;
            QVariant opened;QMetaObject::invokeMethod(item,"openGraphFile",Q_RETURN_ARG(QVariant,opened),Q_ARG(QVariant,QString("Blueprint.json")),Q_ARG(QVariant,true));
            if(!check(opened.toBool(),"reopen a document for typed function form"))return;
            auto dialog=item->findChild<QObject*>("eventDialog");
            QMetaObject::invokeMethod(dialog,"createMember",Q_ARG(QVariant,true));
            item->findChild<QObject*>("function.name")->setProperty("text","TypedFromUi");
            dialog->setProperty("inputTypes",QVariantList{"float"});dialog->setProperty("resultType","float");
        }else if(stage==42){
            window.grabWindow();auto row=visibleItem(window.contentItem(),"row:function.input.0");
            if(!check(row&&row->property("value").toString()=="float","typed argument row renders from same property component"))return;
            QMetaObject::invokeMethod(row,"apply",Q_ARG(QVariant,QString("int")));
            auto dialog=item->findChild<QObject*>("eventDialog");dialog->setProperty("resultType","int");
            QMetaObject::invokeMethod(item->findChild<QObject*>("eventCreate"),"clicked");
        }else if(stage==43){
            if(!check(documents.active()->snapshot()["activeFunction"]=="TypedFromUi"&&documents.active()->snapshot()["functionInputs"].toList()==QVariantList{"int"}&&documents.active()->snapshot()["functionOutput"]=="int","QML function form creates actual typed native signature"))return;
            QVariant created;QMetaObject::invokeMethod(item,"createGraphDocument",Q_RETURN_ARG(QVariant,created),Q_ARG(QVariant,QString("UiSpin")),Q_ARG(QVariant,true));
            if(!check(created.toBool()&&documents.active()->preparePreviewInstance(),"QML example action prepares existing native authoring and instance owners"))return;
            QMetaObject::invokeMethod(item->findChild<QObject*>("editor.objectPreview"),"open");
        }else if(stage==44){
            window.grabWindow();auto field=visibleItem(window.contentItem(),"preview.parameter:speed");
            if(!check(field&&field->property("text").toString()=="90","preview instance form shows actual private but editable parameter"))return;
            field->setProperty("text","180");QMetaObject::invokeMethod(visibleItem(window.contentItem(),"preview.apply:speed"),"clicked");
        }else if(stage==45){
            auto properties=documents.active()->previewProperties();
            if(!check(properties.size()==1&&properties[0].toMap()["overridden"].toBool()&&properties[0].toMap()["value"].toDouble()==180.,"QML instance editor configures native instance rather than document default"))return;
            QMetaObject::invokeMethod(item->findChild<QObject*>("editor.objectPreview"),"close");
            if(!check(documents.create("GestureBatch")&&documents.active()->addNode("Number",260,300),"prepare real document for E1 QML gestures"))return;
            item->setProperty("graphDock","");item->setProperty("page","graph");
        }else if(stage==46){
            auto graph=item->findChild<QObject*>("graphView");auto surface=graph->findChild<QQuickItem*>("graphSurface");
            graph->setProperty("zoom",.5);graph->setProperty("panX",0.);graph->setProperty("panY",0.);graph->setProperty("pendingPin","n2:value");graph->setProperty("wireDragging",true);
            QMetaObject::invokeMethod(graph,"finishWire",Q_ARG(QVariant,surface->width()-25),Q_ARG(QVariant,surface->height()-70));
            if(!check(graph->property("paletteOpen").toBool()&&graph->property("paletteAnchor")=="n2:value","wire release in empty canvas opens native filtered palette"))return;
        }else if(stage==47){
            window.grabWindow();auto write=visibleItem(window.contentItem(),"graphPalette:Write:value");
            if(!check(write&&!visibleItem(window.contentItem(),"graphPalette:Boolean"),"palette exposes compatible consumer and excludes incompatible value"))return;
            QMetaObject::invokeMethod(write,"clicked");
        }else if(stage==48){
            auto doc=documents.active();auto graph=item->findChild<QObject*>("graphView");
            if(!check(doc->snapshot()["nodes"].toList().size()==4&&doc->snapshot()["links"].toList().contains(QVariantMap{{"from","n2:value"},{"to","n3:arg.0"}}),"palette choice created actual native node and typed link")||
               !check(doc->action("undo")&&doc->snapshot()["nodes"].toList().size()==3,"QML auto-create operation undone once"))return;
            graph->setProperty("selectedNodes",QStringList{"n1","n2"});graph->setProperty("selectedNode","n2");
            auto area=graph->findChild<QQuickItem*>("graphBlankArea");
            const double zoom=graph->property("zoom").toDouble();const auto node=doc->snapshot()["nodes"].toList()[2].toMap();
            QPointF p=area->mapToScene(QPointF((node["x"].toDouble()+30)*zoom+graph->property("panX").toDouble(),(node["y"].toDouble()+10)*zoom+graph->property("panY").toDouble()));
            QMouseEvent press(QEvent::MouseButtonPress,p,p,Qt::LeftButton,Qt::LeftButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&press);
            p+=QPointF(120,120);QMouseEvent move(QEvent::MouseMove,p,p,Qt::NoButton,Qt::LeftButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&move);
            if(!check(graph->property("nodeDragging").toBool()&&visibleItem(window.contentItem(),"graphTrash"),"group pointer drag shows trash target"))return;
            QMetaObject::invokeMethod(area,"cancelGesture");
            QMouseEvent release(QEvent::MouseButtonRelease,p,p,Qt::LeftButton,Qt::NoButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&release);
            if(!check(doc->snapshot()["nodes"].toList().size()==3&&doc->snapshot()["nodes"].toList()[2].toMap()["x"]==260&&!graph->property("nodeDragging").toBool(),"cancelled group drag does not mutate native positions or delete"))return;
        }else if(stage==49){
            auto graph=item->findChild<QObject*>("graphView");
            const double z=graph->property("zoom").toDouble();QVariant link;
            QMetaObject::invokeMethod(graph,"wireAt",Q_RETURN_ARG(QVariant,link),Q_ARG(QVariant,272.5*z+graph->property("panX").toDouble()),Q_ARG(QVariant,132*z+graph->property("panY").toDouble()));
            const auto from=link.metaType().id()==qMetaTypeId<QJSValue>()?link.value<QJSValue>().property("from").toString():link.toMap()["from"].toString();
            if(from!="n0:exec.0")std::cerr<<"WIRE_HIT type="<<link.metaType().name()<<" from="<<from.toStdString()<<" zoom="<<z<<" pan="<<graph->property("panX").toDouble()<<","<<graph->property("panY").toDouble()<<'\n';
            if(!check(from=="n0:exec.0","wire hit-selection uses the same geometry as drawing"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/graph_e1_batch.png");
            auto doc=documents.active();if(!check(doc->addNode("Vector",500,300),"vector literal created for actual QML inspector"))return;
            QMetaObject::invokeMethod(graph->findChild<QObject*>("graphNodeInspector"),"showNode",Q_ARG(QVariant,doc->snapshot()["nodes"].toList().back().toMap()["id"]));
        }else if(stage==50){
            window.grabWindow();const auto id=documents.active()->snapshot()["nodes"].toList().back().toMap()["id"].toString();auto row=visibleItem(window.contentItem(),"row:"+id+":literal");
            if(!check(row&&row->property("kind")=="vector3","native Vector literal uses shared three-axis editor"))return;
            QMetaObject::invokeMethod(row,"apply",Q_ARG(QVariant,QVariant::fromValue(engine.evaluate("[3,4,5]"))));
        }else if(stage==51){
            const auto node=documents.active()->snapshot()["nodes"].toList().back().toMap();
            if(!check(node["property_values"].toMap()[node["id"].toString()+":literal"].toList()==QVariantList{3.,4.,5.},"QML vector edits cross adapter into actual native literal"))return;
            auto graph=item->findChild<QObject*>("graphView");QMetaObject::invokeMethod(graph->findChild<QObject*>("graphNodeInspector"),"close");
            auto doc=documents.active();if(!check(doc->addEvent("UiFunction",false,{"float"},"float")&&doc->selectFunction("begin")&&doc->addNode("Call",600,100,"UiFunction"),"prepare actual caller for function details UI journey"))return;
            QMetaObject::invokeMethod(item,"openFunction",Q_ARG(QVariant,QString("UiFunction")));QMetaObject::invokeMethod(item,"openFunction",Q_ARG(QVariant,QString("begin")));
            QMetaObject::invokeMethod(item->findChild<QObject*>("eventDialog"),"editDetails",Q_ARG(QVariant,QString("UiFunction")));
        }else if(stage==52){
            window.grabWindow();auto row=visibleItem(window.contentItem(),"row:function.input.0");
            if(!check(row&&row->property("value")=="float","existing function details show actual native signature"))return;
            QMetaObject::invokeMethod(row,"apply",Q_ARG(QVariant,QString("int")));
            auto add=visibleItem(window.contentItem(),"function.addInput");if(!check(add,"existing signature supports adding an argument"))return;QMetaObject::invokeMethod(add,"clicked");
        }else if(stage==53){
            window.grabWindow();auto input=visibleItem(window.contentItem(),"row:function.input.1"),output=visibleItem(window.contentItem(),"row:function.result"),access=visibleItem(window.contentItem(),"row:function.public");
            if(!check(input&&output&&access,"function argument result and access share real property controls"))return;
            QMetaObject::invokeMethod(input,"apply",Q_ARG(QVariant,QString("bool")));QMetaObject::invokeMethod(output,"apply",Q_ARG(QVariant,QString("vector")));QMetaObject::invokeMethod(access,"apply",Q_ARG(QVariant,true));
            item->findChild<QObject*>("function.name")->setProperty("text","UiRenamed");QMetaObject::invokeMethod(item->findChild<QObject*>("eventCreate"),"clicked");
        }else if(stage==54){
            const auto details=documents.active()->functionDetails("UiRenamed");
            if(!check(details["inputs"].toList()==QVariantList{"int","bool"}&&details["output"]=="vector"&&details["public"]==true&&documents.active()->functionDetails("UiFunction").isEmpty(),"function details form commits signature access and rename through native owner"))return;
            const auto tabs=item->property("openFunctions").value<QJSValue>().toVariant().toList();
            if(!check(tabs.contains("UiRenamed")&&!tabs.contains("UiFunction"),"renaming inactive function keeps its open tab via stable identity"))return;
            QMetaObject::invokeMethod(item->findChild<QObject*>("graph.references"),"showUses",Q_ARG(QVariant,QString("function")),Q_ARG(QVariant,QString("UiRenamed")));
        }else if(stage==55){
            window.grabWindow();auto refs=documents.active()->references("function","UiRenamed");if(!check(refs.size()==1,"references dialog receives actual renamed caller"))return;
            const auto ref=refs[0].toMap();auto button=visibleItem(window.contentItem(),"graph.reference:"+ref["graphId"].toString()+":"+ref["nodeId"].toString());
            if(!check(button,"actual reference jump button rendered"))return;QMetaObject::invokeMethod(button,"clicked");
        }else if(stage==56){
            const auto ref=documents.active()->references("function","UiRenamed")[0].toMap();auto graph=item->findChild<QObject*>("graphView");
            if(!check(documents.active()->snapshot()["activeFunction"]==ref["function"]&&graph->property("selectedNode")==ref["nodeId"]&&!item->findChild<QObject*>("graph.references")->property("visible").toBool(),"reference button jumps to actual native caller and closes modal"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/graph_function_details.png");
            for(const auto& row:documents.documents())if(row.toMap()["ref"]!=documents.activeRef())documents.closeDocument(row.toMap()["ref"].toString(),"discard");
            projectSnapshot({});
            QMetaObject::invokeMethod(item,"menuAction",Q_ARG(QVariant,QString("newProject")));
        }else if(stage==57){
            auto dialog=item->findChild<QObject*>("editor.createProject"),name=item->findChild<QObject*>("project.name"),button=item->findChild<QObject*>("project.create");
            if(!check(dialog&&dialog->property("visible").toBool()&&name&&button,"real project create dialog available"))return;
            name->setProperty("text",QString::fromUtf8("Проект UI"));QMetaObject::invokeMethod(button,"clicked");
            if(!check(projects.phase()=="capture"&&!dialog->property("visible").toBool()&&projectCommands.back()["op"]=="project.scene.capture","UI create invokes native asynchronous scene capture"))return;
            if(!check(projectCapture()&&projects.phase()=="ack","retained snapshot property publishes through actual native coordinator"))return;
        }else if(stage==58){
            projectAck();
            if(!check(projects.reason()=="PROJECT_SAVED"&&!documents.active()->dirty(),"matched Android reply through QML clears actual graph owner"))return;
            if(!check(documents.active()->addNode("Number",930,90),"edit project-bound graph"))return;
            auto button=visibleItem(window.contentItem(),"editor.save");
            if(!check(button,"shared Save toolbar is visible in graph context"))return;QMetaObject::invokeMethod(button,"clicked");
            if(!check(projects.phase()=="capture"&&documents.active()->dirty(),"graph toolbar routes enclosing project save not standalone bypass"))return;
        }else if(stage==59){
            if(!check(projectCapture()&&projects.phase()=="ack","graph toolbar save reaches next project publication"))return;
        }else if(stage==60){
            projectAck();
            if(!check(projects.reason()=="PROJECT_SAVED"&&!documents.active()->dirty()&&UiProjectStore(dir.filePath("projects")).read(projects.key()).manifest.revision==2,"actual QML project save roundtrip increments exactly once"))return;
            bool listed=false;for(const auto& entry:projects.property("projects").toList())listed=listed||entry.toMap()["key"]==projects.key();
            if(!check(listed&&projects.property("listReason")=="PROJECT_LIST_READY","registered QML project model contains real published project"))return;
            QVariantMap listedRow;for(const auto& entry:projects.projects())if(entry.toMap()["key"]==projects.key())listedRow=entry.toMap();
            const auto saved=UiProjectStore(dir.filePath("projects")).read(projects.key());qint64 payloadBytes=0;
            for(const auto& resource:saved.manifest.resources)payloadBytes+=qint64(resource.bytes);
            if(!check(listedRow["modifiedMs"].toLongLong()>0&&listedRow["checkpointBytes"].toLongLong()==payloadBytes
                &&projects.checkpointBytes()==UiProjectStore(dir.filePath("projects")).listProjects().checkpointBytes
                &&projects.projectCount()==UiProjectStore(dir.filePath("projects")).listProjects().total,"launcher metadata uses real checkpoint time/count/bytes without asset reads"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/project_saved_host.png");
            if(!check(documents.active()->addNode("Number",1040,160),"dirty graph before actual Home Open"))return;
            QMetaObject::invokeMethod(item,"menuAction",Q_ARG(QVariant,QString("projects")));
        }else if(stage==61){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/project_home_host.png");
            auto* button=visibleItem(window.contentItem(),"project.open:"+projects.key());
            if(!check(button&&button->property("enabled").toBool(),"published project has real Home Open action"))return;
            QMetaObject::invokeMethod(button,"clicked");
            if(!check(item->findChild<QObject*>("editor.projectSwitch")->property("visible").toBool()&&!projects.busy(),"Home Open requests save discard cancel before replacing dirty graph"))return;
        }else if(stage==62){
            auto* discard=visibleItem(window.contentItem(),"project.discardAndOpen");
            if(!check(discard,"actual discard and Open button"))return;QMetaObject::invokeMethod(discard,"clicked");
            if(!check(projects.phase()=="open.apply"&&projectCommands.back()["op"]=="project.scene.open.apply"
                &&item->findChild<QObject*>("project.wait")->property("visible").toBool(),"QML Home starts native Open and blocks conflicting input"))return;
            uiOpenToken=UiProjectStore::newKey();const auto request=projectCommands.back();
            projectSnapshot({{"phase","OPEN_APPLIED"},{"requestId",request["requestId"].toString()},{"projectKey",request["projectKey"].toString()},
                {"ownerEpoch","fixture:project"},{"token",uiOpenToken},{"manifestSha256",request["manifestSha256"].toString()}});
        }else if(stage==63){
            if(!check(projects.phase()=="open.confirm"&&documents.openRetained()&&folders.root()==documents.root(),"QML reply switches graph and resource scope with old cohort retained"))return;
            const auto request=projectCommands.back();projectSnapshot({{"phase","OPEN_CONFIRMED"},{"requestId",request["requestId"].toString()},
                {"projectKey",request["projectKey"].toString()},{"ownerEpoch","fixture:project"},{"token",uiOpenToken},{"manifestSha256",request["manifestSha256"].toString()}});
        }else if(stage==64){
            if(!check(projects.reason()=="PROJECT_OPENED"&&!projects.busy()&&!documents.openRetained()
                &&!documents.active()->dirty()&&item->property("page")=="scene"&&folders.root()==documents.root(),"actual Home Open completes source graph browser UI chain with explicit scene transport fixture"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/project_opened_host.png");
            uiSourceId=documents.active()->prepareDocument().documentId();
            QMetaObject::invokeMethod(item,"requestCloseDocument",Q_ARG(QVariant,documents.activeRef()));
            if(!check(!documents.active()&&documents.documents().isEmpty()&&item->property("page")=="scene","closing last real graph leaves scene not a stale compatibility Blueprint"))return;
            item->setProperty("sceneDock","assets");item->setProperty("projectResources",true);item->setProperty("filesMode",false);
            // The real project browser now includes its standard directories.
            // Use the same search state as a user instead of assuming every
            // saved card is instantiated in the first virtualized grid page.
            item->setProperty("query",documents.resources()[0].toMap()["name"]);
            if(item->property("showFolderTree").toBool())QMetaObject::invokeMethod(visibleItem(window.contentItem(),"resources.folderTreeToggle"),"clicked");
        }else if(stage==65){
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/project_catalogue_host.png");
            const auto rows=documents.resources();if(!check(rows.size()==1&&!rows[0].toMap()["open"].toBool(),"project catalogue lists saved source after all tabs closed"))return;
            auto* card=visibleItem(window.contentItem(),"project.source:"+rows[0].toMap()["ref"].toString());
            if(!check(card,"actual saved-source card rendered"))return;
            const auto point=card->mapToScene(QPointF(card->width()/2,card->height()/2));
            QMouseEvent press(QEvent::MouseButtonPress,point,point,Qt::LeftButton,Qt::LeftButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&press);
            QMouseEvent release(QEvent::MouseButtonRelease,point,point,Qt::LeftButton,Qt::NoButton,Qt::NoModifier);QCoreApplication::sendEvent(&window,&release);
        }else if(stage==66){
            if(!check(documents.active()&&documents.active()->prepareDocument().documentId()==uiSourceId&&!documents.active()->dirty()
                &&item->property("page")=="graph","click reopens exact closed native source not a new default graph"))return;
            UiProjectStore projectStore(dir.filePath("projects"));const auto existing=projectStore.read(projects.key());
            auto sceneOnly=existing.manifest;uiSceneOnlyKey=UiProjectStore::newKey();sceneOnly.projectId="project:"+uiSceneOnlyKey.toStdString();
            sceneOnly.displayName="Only Scene";sceneOnly.commitId=UiProjectStore::newKey().toStdString();sceneOnly.revision=1;
            const auto scene=std::find_if(existing.payloads.begin(),existing.payloads.end(),[](const auto& p){return p.descriptor.role=="scene";});
            auto committed=projectStore.commit(uiSceneOnlyKey,sceneOnly,{*scene},{},[]{return true;},[](const QString&){return true;});
            if(!check(committed.published,"scene-only UI test checkpoint actually published"))return;uiSceneOnlyHash=committed.manifestHash;
            QMetaObject::invokeMethod(item,"menuAction",Q_ARG(QVariant,QString("projects")));
        }else if(stage==67){
            auto* button=visibleItem(window.contentItem(),"project.open:"+uiSceneOnlyKey);
            if(!check(button&&button->property("enabled").toBool(),"Home exposes valid scene-only checkpoint"))return;QMetaObject::invokeMethod(button,"clicked");
            if(!check(projects.phase()=="open.apply","scene-only UI uses same Open protocol"))return;
            uiOpenToken=UiProjectStore::newKey();const auto request=projectCommands.back();projectSnapshot({{"phase","OPEN_APPLIED"},{"requestId",request["requestId"].toString()},
                {"projectKey",uiSceneOnlyKey},{"ownerEpoch","fixture:project"},{"token",uiOpenToken},{"manifestSha256",uiSceneOnlyHash}});
        }else if(stage==68){
            if(!check(projects.phase()=="open.confirm"&&!documents.active()&&documents.documents().isEmpty(),"scene-only QML tolerates null graph owner during confirmation"))return;
            const auto request=projectCommands.back();projectSnapshot({{"phase","OPEN_CONFIRMED"},{"requestId",request["requestId"].toString()},
                {"projectKey",uiSceneOnlyKey},{"ownerEpoch","fixture:project"},{"token",uiOpenToken},{"manifestSha256",uiSceneOnlyHash}});
        }else if(stage==69){
            if(!check(projects.reason()=="PROJECT_OPENED"&&projects.key()==uiSceneOnlyKey&&!documents.active()&&documents.resources().isEmpty()
                &&item->property("page")=="scene","scene-only Home Open completes without a fabricated graph or unsafe UI binding"))return;
            QVariant created;QMetaObject::invokeMethod(item,"createGraphDocument",Q_RETURN_ARG(QVariant,created),Q_ARG(QVariant,QString("AfterSceneOnlyUI")),Q_ARG(QVariant,false));
            if(!check(created.toBool()&&documents.active()&&item->property("page")=="graph","user can author new Blueprint after opening scene-only project"))return;
        }else if(stage==70){
            if(!check(!documents.active()->action("save")&&documents.active()->reason()=="GAME_UI_PROJECT_SAVE_REQUIRED","new source in scene-only project cannot bypass native enclosing Save"))return;
            if(!check(documents.closeDocument(documents.activeRef(),"discard"),"close fixture graph before cold UI journey"))return;
            item->setProperty("page","scene");coldSnapshot({},false);
            QMetaObject::invokeMethod(item,"menuAction",Q_ARG(QVariant,QString("projects")));
        }else if(stage==71){
            auto* create=visibleItem(window.contentItem(),"project.newFromHome");
            if(!check(create&&create->property("enabled").toBool()&&!item->property("sceneEditable").toBool(),"actual cold Home permits Create without loading Laboratory owner"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/project_cold_home_host.png");
            QMetaObject::invokeMethod(item,"navigateBack");
            if(!check(item->findChild<QObject*>("editor.projectHome")->property("visible").toBool(),"Back does not reveal a fictitious current world before project selection"))return;
            QMetaObject::invokeMethod(create,"clicked");
        }else if(stage==72){
            auto* name=visibleItem(window.contentItem(),"project.name");auto* create=visibleItem(window.contentItem(),"project.create");
            if(!check(name&&create,"cold Create opens actual native project name form"))return;name->setProperty("text","Cold Empty UI");
            auto* sceneKind=visibleItem(window.contentItem(),"projectKind1");
            if(!check(sceneKind&&!sceneKind->isEnabled(),"cold create cannot promise unavailable resident-scene capture"))return;
            QMetaObject::invokeMethod(create,"clicked");
            if(!check(projects.phase()=="open.apply"&&projectCommands.back()["sceneProfile"]=="empty","actual QML Create publishes native empty checkpoint and requests renderer admission"))return;
            coldSceneId=projectCommands.back()["targetDocumentId"].toString();uiOpenToken=UiProjectStore::newKey();
        }else if(stage==73){
            auto reply=QJsonObject::fromVariantMap(projectCommands.back());reply["phase"]="OPEN_APPLIED";reply["token"]=uiOpenToken;
            coldSnapshot(reply,true);
        }else if(stage==74){
            if(!check(projects.phase()=="open.confirm"&&!documents.active()&&documents.documents().isEmpty(),"empty native checkpoint changes real Qt scopes with zero graph handles"))return;
            auto reply=QJsonObject::fromVariantMap(projectCommands.back());reply["phase"]="OPEN_CONFIRMED";reply["token"]=uiOpenToken;coldSnapshot(reply,true);
        }else if(stage==75){
            if(!check(projects.reason()=="PROJECT_OPENED"&&projects.title()=="Cold Empty UI"&&!documents.active()&&!item->property("sceneEditable").toBool(),"cold Create confirms genuinely empty scene not a renamed Laboratory"))return;
            auto* save=visibleItem(window.contentItem(),"editor.save");if(!check(save&&save->property("enabled").toBool(),"empty project Save does not require Laboratory fixture editor"))return;
            QMetaObject::invokeMethod(save,"clicked");
            if(!check(projects.reason()=="PROJECT_SAVED","actual QML Save uses native empty scene owner with real project publication"))return;
            auto* settingsButton=visibleItem(window.contentItem(),"editor.projectSettings");
            if(!check(settingsButton,"active project has direct settings access"))return;
            QMetaObject::invokeMethod(settingsButton,"clicked");
        }else if(stage==76){
            if(item->findChild<QObject*>("editor.loadingScreen")->property("opacity").toDouble()>0)return;
            auto* settingsName=visibleItem(window.contentItem(),"project.settings.name");
            auto* settingsSave=visibleItem(window.contentItem(),"project.settings.save");
            if(!check(settingsName&&settingsSave&&item->property("modalBlocked").toBool(),"actual settings bind name/main map and block scene gestures"))return;
            window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/project_settings_host.png");
            settingsName->setProperty("text","My main map project");QMetaObject::invokeMethod(settingsSave,"clicked");
            if(!check(projects.title()=="My main map project"&&projects.reason()=="PROJECT_SAVED","settings save real native metadata and bound main map"))return;
        }else if(stage==77){
            if(!check(!item->findChild<QObject*>("editor.projectSettingsDialog")->property("visible").toBool(),"settings close only after successful project save"))return;
        }else if(stage>=78){
            if(popupCase==0&&!popupAwait){
                window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/project_empty_opened_host.png");
                if(!check(item->property("sceneTitle")==QString::fromUtf8("Пустая сцена"),"empty scene tab and header share the owner identity instead of stale Meadow"))return;
            }
            if(popupCase>=popupNames.size()*popupSizes.size()){
                if(resourcesPreviewStep==0){
                    for(const auto& key:popupNames)if(auto* popup=item->findChild<QObject*>(key))QMetaObject::invokeMethod(popup,"close");
                    folders.createFolder("Empty");folders.createFolder("Materials");folders.createFolder("Textures");
                    QImage preview(96,64,QImage::Format_ARGB32);preview.fill(QColor("#367581"));preview.save(folders.root()+"/Textures/Preview.png");
                    folders.setFolderColor("Materials","#775991");folders.setFolderColor("Textures","#3b6c9d");folders.refresh();
                    window.resize(1080,2352);item->setSize(window.size());item->setProperty("androidDensity",3.0);
                    item->setProperty("page","scene");item->setProperty("sceneDock","assets");item->setProperty("panelFraction",.88);
                    item->setProperty("projectResources",false);item->setProperty("filesMode",true);
                    item->setProperty("showFolderTree",false);
                    ++resourcesPreviewStep;return;
                }
                if(resourcesPreviewStep==1){
                    window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/resource_browser_host.png");
                    auto* tile=visibleItem(window.contentItem(),"resource.files:Materials");
                    if(!check(tile&&tile->property("folder").toBool()&&tile->property("folderColor").value<QColor>()==QColor("#775991"),"real folder resource tile uses stored insert color"))return;
                    auto* options=visibleItem(window.contentItem(),"resource.files:Materials:options");
                    if(!check(options&&QMetaObject::invokeMethod(options,"clicked"),"folder options dispatch actual resource context menu"))return;
                    ++resourcesPreviewStep;return;
                }
                if(resourcesPreviewStep==2){
                    auto* rename=visibleItem(window.contentItem(),"resource.actions:rename");
                    if(!check(rename&&rename->property("enabled").toBool(),"folder context exposes applicable rename operation"))return;
                    if(!check(QMetaObject::invokeMethod(rename,"triggered"),"actual context-menu item dispatches rename"))return;
                    ++resourcesPreviewStep;return;
                }
                if(resourcesPreviewStep==3){
                    if(!check(item->findChild<QObject*>("folderEditor")->property("visible").toBool(),"menu closes before folder editor opens"))return;
                    auto* name=item->findChild<QObject*>("folderName");name->setProperty("text","SurfaceMaterials");
                    auto* save=item->findChild<QObject*>("folderSave");QMetaObject::invokeMethod(save,"clicked");
                    if(!check(QFileInfo::exists(folders.root()+"/SurfaceMaterials")&&!QFileInfo::exists(folders.root()+"/Materials"),"resource context reuses actual rename owner"))return;
                    // A queued context from another scope must not mutate the current folder.
                    item->setProperty("resourceContext",QVariantMap{{"scope","stale"},{"origin","files"},{"row",QVariantMap{{"path","SurfaceMaterials"}}}});
                    QMetaObject::invokeMethod(item,"resourceAction",Q_ARG(QVariant,QString("trash")));
                    if(!check(QFileInfo::exists(folders.root()+"/SurfaceMaterials"),"stale resource context cannot trash new scope"))return;
                    ++resourcesPreviewStep;return;
                }
                if(resourcesPreviewStep>=4&&resourcesPreviewStep<=6){
                    const auto style=QStringList{"framed","faceted","layered"}[resourcesPreviewStep-4];
                    preferences.setValue("folderStyle",style);
                    auto* tile=visibleItem(window.contentItem(),"resource.files:SurfaceMaterials");
                    if(!check(tile&&tile->property("folderStyle")==style,"resource tile follows same persisted folder-style owner"))return;
                    window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/resource_browser_"+style+"_host.png");
                    ++resourcesPreviewStep;return;
                }
                std::cout<<"EDITOR_SHELL_CHECKS="<<checks<<" PASS\n";app.exit(0);return;
            }
            const int profile=popupCase/popupNames.size();const auto name=popupNames[popupCase%popupNames.size()];
            auto* dialog=item->findChild<QObject*>(name);
            if(!check(dialog,"shared popup is present in real EditorShell"))return;
            if(!popupAwait){
                for(const auto& key:popupNames)if(auto* popup=item->findChild<QObject*>(key))QMetaObject::invokeMethod(popup,"close");
                item->setProperty("androidDensity",profile==2||profile==3?3.0:1.0);
                window.resize(popupSizes[profile]);item->setSize(window.size());
                QMetaObject::invokeMethod(dialog,"open");
                if(name=="editor.createProject"&&profile==4)if(auto* field=visibleItem(window.contentItem(),"project.name"))field->forceActiveFocus();
                popupAwait=true;return;
            }
            auto contained=[&](const char* property){
                auto* part=qvariant_cast<QQuickItem*>(dialog->property(property));if(!part||!part->isVisible())return true;
                const auto rect=part->mapRectToScene(part->boundingRect());
                if(rect.isEmpty())return true;
                const bool ok=rect.left()>=-1&&rect.top()>=-1&&rect.right()<=window.width()+1&&rect.bottom()<=window.height()+1;
                if(!ok)std::cerr<<"POPUP_OVERFLOW="<<name.toStdString()<<" profile="<<profile<<" part="<<property<<" rect="<<rect.x()<<","<<rect.y()<<","<<rect.width()<<","<<rect.height()<<'\n';
                return ok;
            };
            if(!check(dialog->property("visible").toBool()&&contained("background")&&contained("contentItem")&&contained("header")&&contained("footer"),"shared popup chrome and content fit density/orientation/constrained-height profile"))return;
            if(name=="editor.createProject"&&profile==4){auto* field=visibleItem(window.contentItem(),"project.name");
                const auto rect=field?field->mapRectToScene(field->boundingRect()):QRectF();
                if(!check(field&&field->height()>=48&&rect.top()>=48&&rect.bottom()<=window.height()-68,"keyboard-height form reveals full input above footer without shrinking touch target"))return;}
            if(name=="editor.projectHome"||name=="editor.createProject")window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/p0_"+name+"_profile"+QString::number(profile)+".png");
            QMetaObject::invokeMethod(dialog,"close");popupAwait=false;++popupCase;return;
        }
        ++stage;
    });
    // The full suite includes 80 popup layouts and screenshot captures. Its slower
    // host budget must not relax the focused run or any individual assertion.
    timer.start(80);
    QTimer::singleShot(loadingOnly ? 45000 : 120000, &app, [&] {
        std::cerr << "SHELL_WATCHDOG stage=" << stage
                  << " popup=" << popupCase << "/" << popupNames.size() * popupSizes.size()
                  << " resources_step=" << resourcesPreviewStep << '\n';
        QCoreApplication::exit(5);
    });
    return app.exec();
}
