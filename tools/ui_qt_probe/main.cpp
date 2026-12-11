// Isolated Qt feasibility probe. This model does NOT own any engine property.
#include <QGuiApplication>
#include <QQuickView>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQuickItem>
#include <QFontDatabase>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QSaveFile>
#include <QFile>
#include <QDir>
#include <QTemporaryDir>
#include <QColor>
#include <QRegularExpression>
#include <QFileInfo>
#include <QTest>
#include <QElapsedTimer>
#include <cmath>
#include <cstdio>
#include <algorithm>
#include "UiPreferences.h"
#include "ProbeFixture.h"
#include "UiWorkspace.h"
#include "UiFileBrowser.h"
#include "UiAssetBridge.h"
#include "UiIconProvider.h"
#include "UiGraphBridge.h"


// Repeater delegates belong to the visual tree, not necessarily QObject ownership.
static QQuickItem *findVisual(QQuickItem *item,const QString &name) {
    if(item->objectName()==name) return item;
    for(auto *child:item->childItems()) if(auto *found=findVisual(child,name)) return found;
    return nullptr;
}

static void countSvg(QQuickItem *item,int &total,int &notReady) {
    if(item->objectName().startsWith("icon:")) {
        ++total;
        if(item->property("status").toInt()!=1) ++notReady;
    }
    for(auto *child:item->childItems()) countSvg(child,total,notReady);
}

int main(int argc,char **argv) {
    QGuiApplication app(argc,argv);
    app.setApplicationName("SOLUM UI Probe");
    const auto args=app.arguments();
    if(args.size()<3) { fprintf(stderr,"Usage: solum-ui-probe QML_FILE OUTPUT_DIR [--suite]\n");return 2; }
    QFontDatabase::addApplicationFont("/system/fonts/SourceSansPro-SemiBold.ttf");
    const int fontId=QFontDatabase::addApplicationFont("/system/fonts/SourceSansPro-Regular.ttf");
    if(fontId>=0) app.setFont(QFont(QFontDatabase::applicationFontFamilies(fontId).first(),11));
    const QString out=QFileInfo(args[2]).absoluteFilePath();QDir().mkpath(out);
    const QString prefPath=out+(args.contains("--suite") ? "/test_preferences.json" : "/ui_preferences.json");
    UiPreferences preferences(prefPath);
    const QString layoutPath=out+(args.contains("--suite") ? "/test_workspace_layout.json" : "/workspace_layout.json");
    UiWorkspace workspace(layoutPath);
    if(!args.contains("--suite")&&QFile::exists(layoutPath)) workspace.load();
    if(!args.contains("--suite")&&QFile::exists(prefPath)) preferences.load();
    const QString resourceRoot=QFileInfo(args[1]).absolutePath();
    ProbeModel model(resourceRoot);
    UiFileBrowser files(resourceRoot+"/assets");
    QTemporaryDir suiteUserFiles(out+"/folder-files-XXXXXX");
    if(!suiteUserFiles.isValid())return 6;
    const QString userFilesRoot=args.contains("--suite")?suiteUserFiles.path():out+"/user_files";
    if(!QDir().mkpath(userFilesRoot))return 6;
    UiFileBrowser userFiles(userFilesRoot,nullptr,args.contains("--suite")?suiteUserFiles.path()+".json":out+"/folder_metadata.json");
    QTemporaryDir suiteMetadataDir(out+"/suite-metadata-XXXXXX");
    if(!suiteMetadataDir.isValid())return 6;
    const QString graphProject=args.contains("--suite")?suiteMetadataDir.path()+"/graph":out+"/graph";
    if(!QDir().mkpath(graphProject))return 6;
    UiGraphBridge graphBridge(resourceRoot+"/graph_worker.py",graphProject,
        QDir(resourceRoot).absoluteFilePath("../../_work/vfx_core111_java_profiles_02"),out+"/graph_transport_receipt.json");
    UiAssetBridge assetBridge(QDir(resourceRoot).absoluteFilePath("../../_work/ui_qt_probe/asset_bridge"),
        "/data/data/com.termux/files/home/android-sdk/platforms/android-36/android.jar",
        args.contains("--suite")?suiteMetadataDir.path()+"/asset_projects":out+"/asset_projects",resourceRoot+"/assets",out+"/asset_bridge_last_receipt.json",
        args.contains("--suite")?suiteMetadataDir.path()+"/collections.json":QString());
    QQuickView view;
    auto *icons=new UiIconProvider(resourceRoot+"/assets/icons/original/folder-fill.svg");
    view.engine()->addImageProvider("solum-icons",icons);
    view.engine()->rootContext()->setContextProperty("probe",&model);
    view.engine()->rootContext()->setContextProperty("uiPrefs",&preferences);
    view.engine()->rootContext()->setContextProperty("workspace",&workspace);
    view.engine()->rootContext()->setContextProperty("fileBrowserSource",&files);
    view.engine()->rootContext()->setContextProperty("folderBrowserSource",&userFiles);
    view.engine()->rootContext()->setContextProperty("assetBridgeOwner",&assetBridge);
    view.engine()->rootContext()->setContextProperty("graphBridgeOwner",&graphBridge);
    view.setResizeMode(QQuickView::SizeRootObjectToView);
    QStringList qmlWarnings;
    QObject::connect(view.engine(),&QQmlEngine::warnings,[&](const QList<QQmlError> &errors){
        for(const auto &e:errors) qmlWarnings << e.toString();
    });
    view.setSource(QUrl::fromLocalFile(QFileInfo(args[1]).absoluteFilePath()));
    if(view.status()!=QQuickView::Ready) return 3;
    view.resize(480,1040);view.show();
    auto *root=view.rootObject();
    QJsonArray checks,captures;
    auto check=[&](const char *name,bool pass) {
        checks.append(QJsonObject{{"name",name},{"pass",pass}});
        printf("%s %s\n",pass?"PASS":"FAIL",name);fflush(stdout);
    };
    auto capture=[&](const QString &name,int w,int h,int panel) {
        workspace.selectPanel(panel);view.resize(w,h);QTest::qWait(120);
        QElapsedTimer timer;timer.start();
        const QImage image=view.grabWindow();
        bool ok=!image.isNull()&&image.width()==w&&image.height()==h&&image.save(out+"/"+name+".png");
        captures.append(QJsonObject{{"name",name},{"width",image.width()},{"height",image.height()},
            {"capture_ms",double(timer.elapsed())},{"saved",ok}});
        check(qPrintable("capture_"+name),ok);
    };
    QTest::qWait(150);
    if(args.contains("--suite")) {
        const auto prefDefault=preferences.values();
        check("preferences_live_radius",preferences.setValue("radius",16.0)&&preferences.values()["radius"].toDouble()==16);
        auto beforeBad=preferences.values();
        check("preferences_invalid_no_mutation",!preferences.setValue("radius",99.0)&&!preferences.setValue("radius",QString("4"))&&preferences.values()==beforeBad);
        check("preferences_contrast_guard",!preferences.setValue("text",QString("#111f28"))&&preferences.values()==beforeBad);
        check("preferences_bool_exact",!preferences.setValue("reducedMotion",1)&&preferences.setValue("reducedMotion",true));
        check("preferences_atomic_save",preferences.save());
        UiPreferences restoredPrefs(prefPath);
        check("preferences_restore",restoredPrefs.load()&&restoredPrefs.values()==preferences.values());
        preferences.reset();check("preferences_reset",preferences.values()==prefDefault);
        check("descriptor_types",model.propertySchema().size()==7&&model.propertySchema()[4].toMap()["valueType"]=="FLOAT3");
        check("property_number_strict",!model.writeProperty("probe.scalar",QString("1"))&&!model.writeProperty("probe.scalar",NAN)&&model.writeProperty("probe.scalar",0.8));
        check("property_boolean_strict",!model.writeProperty("probe.enabled",1)&&model.writeProperty("probe.enabled",false)&&!model.readProperty("probe.enabled").toBool());
        check("property_enum",model.writeProperty("probe.space",QString("world"))&&!model.writeProperty("probe.space",QString("invalid"))&&model.readProperty("probe.space")=="world");
        check("property_vector",model.writeProperty("probe.offset",QVariantList{1.0,2.0,3.0}));
        auto oldVector=model.readProperty("probe.offset");
        check("property_vector_atomic",!model.writeProperty("probe.offset",QVariantList{4.0,NAN,6.0})&&model.readProperty("probe.offset")==oldVector);
        check("property_asset",model.writeProperty("probe.asset",QString("preview.icon"))&&!model.writeProperty("probe.asset",QString("../secret"))&&model.readProperty("probe.asset")=="preview.icon");
        auto beforeReadonly=model.revision();
        check("property_read_only",!model.writeProperty("probe.identity",QString("changed"))&&model.revision()==beforeReadonly);
        check("property_unknown",!model.writeProperty("missing",0.0));
        model.setIntensity(1.25);check("C++_property_set",model.intensity()==1.25);
        const auto rev=model.revision();model.setIntensity(NAN);model.setIntensity(3);
        check("invalid_value_no_mutation",model.intensity()==1.25&&model.revision()==rev);
        model.setNumeric(true);model.setNumeric(false);
        check("presentation_preserves_value",model.intensity()==1.25);
        check("hex_valid",model.setHex("#63D4D0")&&model.color().red()==99);
        model.setAlpha(0.5);model.setHex("#90B7FF");
        check("hex_preserves_alpha",std::abs(model.color().alphaF()-0.5)<0.001);
        check("hex_invalid_rejected",!model.setHex("#GGFF00")&&model.color().name()=="#90b7ff");
        const auto channelBefore=model.color();
        check("rgb_channel_edit",model.setRgbChannel(0,32)&&model.color().red()==32&&model.color().green()==channelBefore.green()&&model.color().alpha()==channelBefore.alpha());
        const auto channelColor=model.color();
        check("rgb_bad_channel_no_mutation",!model.setRgbChannel(3,10)&&!model.setRgbChannel(0,256)&&model.color()==channelColor);
        model.setAlpha(1);model.setHex("#63D4D0");model.setIntensity(0.8);
        check("curve_boundary",model.moveKey(1,0.35,0.8)&&std::abs(model.sample(0.35)-0.8)<0.0001);
        model.moveKey(1,0.99,2);
        check("curve_order_and_range",model.keys()[1].toMap()["t"].toDouble()<0.72&&model.keys()[1].toMap()["v"].toDouble()==1);
        model.moveKey(1,0.35,0.8);
        check("save_atomic",model.save(out+"/probe_workspace.json"));
        ProbeModel restored(resourceRoot);
        check("restore_roundtrip",restored.load(out+"/probe_workspace.json")&&restored.keys()==model.keys()&&restored.intensity()==model.intensity()&&restored.color()==model.color()&&restored.readProperty("probe.offset")==oldVector&&restored.readProperty("probe.asset")==model.readProperty("probe.asset")&&restored.readProperty("probe.enabled")==model.readProperty("probe.enabled")&&restored.readProperty("probe.space")==model.readProperty("probe.space"));
        QSaveFile corrupt(out+"/invalid_workspace.json");
        bool corruptSaved=corrupt.open(QIODevice::WriteOnly);
        if(corruptSaved) { corrupt.write("{\"schema\":1,\"intensity\":999}");corruptSaved=corrupt.commit(); }
        check("bad_restore_no_mutation",corruptSaved&&!restored.load(out+"/invalid_workspace.json")&&restored.intensity()==model.intensity()&&restored.keys()==model.keys());
        UiPreferences wrongPrefs(out+"/invalid_workspace.json");
        check("preferences_reject_wrong_document",!wrongPrefs.load()&&wrongPrefs.values()==prefDefault);
        auto clickItem=[&](const char *name,double fx,double fy) {
            auto *item=findVisual(view.contentItem(),QString::fromUtf8(name));
            if(!item||!item->isVisible()) return false;
            QTest::mouseClick(&view,Qt::LeftButton,Qt::NoModifier,item->mapToScene(QPointF(item->width()*fx,item->height()*fy)).toPoint());
            QTest::qWait(60);return true;
        };
        workspace.selectPanel(0);QTest::qWait(80);
        const bool sliderClicked=clickItem("intensitySlider",0.7,0.5);
        check("qml_slider_changes_C++",sliderClicked&&model.intensity()>1.0&&model.intensity()<1.8);
        model.setIntensity(0.8);
        bool plus=clickItem("main:number-plus:probe.scalar",0.5,0.5);
        check("number_step_plus",plus&&std::abs(model.intensity()-0.81)<0.0001);
        bool minus=clickItem("main:number-minus:probe.scalar",0.5,0.5);
        check("number_step_minus",minus&&std::abs(model.intensity()-0.8)<0.0001);
        bool manualFocus=clickItem("number-field:probe.scalar",0.5,0.5);
        QTest::keyClick(&view,Qt::Key_A,Qt::ControlModifier);QTest::keyClick(&view,Qt::Key_9);QTest::keyClick(&view,Qt::Key_Return);QTest::qWait(60);
        check("number_typed_reject_visible",manualFocus&&model.intensity()==0.8&&!root->property("scalarError").toString().isEmpty());
        clickItem("main:number-plus:probe.scalar",0.5,0.5);clickItem("main:number-minus:probe.scalar",0.5,0.5);
        auto dragNumber=[&](int dx,int ms,bool cancel) {
            auto *grip=findVisual(root,"main:number-drag:probe.scalar");
            if(!grip) return false;
            QPoint origin=grip->mapToScene(QPointF(grip->width()/2,grip->height()/2)).toPoint();
            QTest::mousePress(&view,Qt::LeftButton,Qt::NoModifier,origin);QTest::qWait(20);
            QTest::mouseMove(&view,origin+QPoint(dx,0),20);QTest::qWait(ms);
            if(cancel) QTest::keyClick(&view,Qt::Key_Escape);
            QTest::mouseRelease(&view,Qt::LeftButton,Qt::NoModifier,origin+QPoint(dx,0));QTest::qWait(20);
            return true;
        };
        bool nearDrag=dragNumber(40,250,false);double nearDelta=model.intensity()-0.8;
        model.setIntensity(0.8);
        bool farDrag=dragNumber(90,250,false);double farDelta=model.intensity()-0.8;
        check("number_drag_accelerates",nearDrag&&farDrag&&nearDelta>0&&farDelta>nearDelta*2);
        double released=model.intensity();QTest::qWait(120);
        check("number_drag_release_stops",model.intensity()==released);
        model.setIntensity(0.8);bool leftDrag=dragNumber(-90,200,false);
        check("number_drag_left_decreases",leftDrag&&model.intensity()<0.8);
        model.setIntensity(1.99);dragNumber(120,200,false);
        check("number_drag_upper_bound",model.intensity()==2);
        model.setIntensity(0.8);bool canceled=dragNumber(90,200,true);
        check("number_drag_escape_restores",canceled&&model.intensity()==0.8);
        workspace.selectPanel(1);QTest::qWait(80);
        const bool pickerClicked=clickItem("colorPicker",0.4,0.4);
        check("qml_color_changes_C++",pickerClicked&&model.color().name()!="#63d4d0");
        model.setHex("#63D4D0");
        workspace.selectPanel(2);QTest::qWait(80);
        auto *key=findVisual(root,"curveKey1");
        if(key) {
            QPoint start=key->mapToScene(QPointF(24,24)).toPoint();
            QTest::mousePress(&view,Qt::LeftButton,Qt::NoModifier,start);
            QTest::qWait(20);
            QTest::mouseMove(&view,start+QPoint(10,16),20);
            QTest::qWait(30);
            QTest::mouseRelease(&view,Qt::LeftButton,Qt::NoModifier,start+QPoint(10,16));
            QTest::qWait(60);
        }
        const auto *curve=findVisual(root,"curveEditor");
        printf("CURVE_INPUT key_found=%d visible=%d presses=%d moves=%d value=%.4f\n",key!=nullptr,key&&key->isVisible(),curve?curve->property("dragPresses").toInt():-1,curve?curve->property("dragMoves").toInt():-1,model.keys()[1].toMap()["v"].toDouble());
        check("qml_curve_drag_changes_C++",key&&model.keys()[1].toMap()["v"].toDouble()<0.8);
        model.moveKey(1,0.35,0.8);
        const auto beforeKeys=model.keys();
        capture("01_portrait_properties",480,1040,0);
        capture("02_landscape_properties",960,540,0);
        check("resize_preserves_state",model.keys()==beforeKeys&&model.intensity()==0.8);
        capture("03_portrait_color",480,1040,1);
        const auto beforeAlpha=model.color();
        bool alphaClicked=clickItem("alphaSlider",0.25,0.5);
        check("alpha_gradient_input",alphaClicked&&model.color().alphaF()>0.05&&model.color().alphaF()<0.5&&model.color().red()==beforeAlpha.red());
        capture("10_transparency_preview",480,1040,1);
        model.setAlpha(1);
        capture("04_portrait_curves",480,1040,2);
        // Mouse event injection exercises actual QML hit testing. Not physical touch proof.
        workspace.selectPanel(0);view.resize(480,1040);QTest::qWait(100);
        auto *settingsButton=findVisual(root,"settingsButton");
        if(settingsButton) {
            const QPoint center=settingsButton->mapToScene(QPointF(settingsButton->width()/2,settingsButton->height()/2)).toPoint();
            QTest::mouseClick(&view,Qt::LeftButton,Qt::NoModifier,center);QTest::qWait(80);
        }
        check("qml_settings_button_event",settingsButton&&root->property("panel").toInt()==3);
        check("settings_preserve_scene_value",model.intensity()==0.8&&model.keys()==beforeKeys);
        bool radiusClicked=clickItem("preference:radius",0.7,0.5);
        check("qml_preferences_live",radiusClicked&&preferences.values()["radius"].toDouble()!=9);
        bool savedByUi=clickItem("preferencesSave",0.5,0.5);
        UiPreferences uiSavedPrefs(prefPath);
        check("qml_preferences_save",savedByUi&&uiSavedPrefs.load()&&uiSavedPrefs.values()==preferences.values());
        bool resetByUi=clickItem("preferencesReset",0.5,0.5);
        check("qml_preferences_reset",resetByUi&&preferences.values()==prefDefault);
        capture("05_settings",480,1040,3);
        workspace.selectPanel(0);QTest::qWait(80);
        auto *numeric=findVisual(root,"numericToggle");
        if(numeric) QTest::mouseClick(&view,Qt::LeftButton,Qt::NoModifier,numeric->mapToScene(QPointF(numeric->width()/2,numeric->height()/2)).toPoint());
        QTest::qWait(80);check("qml_presentation_event",numeric&&model.numeric()&&model.intensity()==0.8);
        capture("06_portrait_numeric",480,1040,0);
        model.setNumeric(false);
        capture("07_narrow_properties",360,800,0);
        capture("08_landscape_curves",960,540,2);
        root->setProperty("advancedStyle",true);
        preferences.setValue("fontWeight",600.0);preferences.setValue("borderWidth",2.0);preferences.setValue("radius",16.0);
        capture("09_advanced_settings",480,1040,3);
        capture("11_custom_style",480,1040,0);
        preferences.reset();
        check("style_does_not_mutate_scene",model.intensity()==0.8&&model.color()==QColor("#63d4d0")&&model.keys()==beforeKeys);
        workspace.selectPanel(4);view.resize(480,1040);QTest::qWait(120);
        auto reveal=[&](const char *id) {
            QMetaObject::invokeMethod(root,"revealProperty",Q_ARG(QVariant,QString::fromLatin1(id)));
            QTest::qWait(100);
        };
        reveal("probe.scalar");
        auto beforePresentation=model.revision();
        bool changedPresentation=clickItem("presentation:probe.scalar",0.5,0.5);
        check("property_presentation_no_mutation",changedPresentation&&model.revision()==beforePresentation&&model.intensity()==0.8);
        clickItem("presentation:probe.scalar",0.5,0.5);
        capture("12_property_catalog",480,1040,4);
        reveal("probe.enabled");
        bool switched=clickItem("property:probe.enabled:switch",0.2,0.5);
        check("property_switch_event",switched&&model.readProperty("probe.enabled").toBool());
        auto beforeCheck=model.revision();
        bool checkPresentation=clickItem("presentation:probe.enabled",0.5,0.5);
        check("property_check_presentation_no_mutation",checkPresentation&&model.revision()==beforeCheck);
        bool checked=clickItem("property:probe.enabled:check",0.2,0.5);
        check("property_checkbox_event",checked&&!model.readProperty("probe.enabled").toBool());
        reveal("probe.space");
        bool enumOpened=clickItem("property:probe.space:choice",0.5,0.5);
        QTest::keyClick(&view,Qt::Key_Home);QTest::keyClick(&view,Qt::Key_Return);QTest::qWait(60);
        check("property_enum_event",enumOpened&&model.readProperty("probe.space")=="local");
        reveal("probe.offset");
        bool vectorFocused=clickItem("property:probe.offset:axis0",0.5,0.5);
        QTest::keyClick(&view,Qt::Key_A,Qt::ControlModifier);QTest::keyClick(&view,Qt::Key_5);QTest::keyClick(&view,Qt::Key_Return);QTest::qWait(60);
        const auto uiVector=model.readProperty("probe.offset").toList();
        check("property_vector_event",vectorFocused&&uiVector[0].toDouble()==5&&uiVector[1].toDouble()==2&&uiVector[2].toDouble()==3);
        capture("13_vector_asset_controls",480,1040,4);
        reveal("probe.asset");
        bool assetOpened=clickItem("property:probe.asset:choice",0.5,0.5);
        QTest::keyClick(&view,Qt::Key_Home);QTest::keyClick(&view,Qt::Key_Return);QTest::qWait(60);
        check("property_asset_event",assetOpened&&model.readProperty("probe.asset")=="preview.reference");
        reveal("probe.identity");
        auto readonlyRevision=model.revision();
        bool readonlyFocused=clickItem("property:probe.identity:field",0.5,0.5);
        QTest::keyClick(&view,Qt::Key_A,Qt::ControlModifier);QTest::keyClick(&view,Qt::Key_9);QTest::keyClick(&view,Qt::Key_Return);QTest::qWait(40);
        check("property_readonly_field",readonlyFocused&&model.revision()==readonlyRevision&&model.readProperty("probe.identity")=="ui-probe-fixture");
        capture("14_readonly_control",480,1040,4);
        capture("15_catalog_landscape",960,540,4);
        UiWorkspace layoutFixture(out+"/layout_roundtrip.json");
        layoutFixture.configure(960,540);
        check("workspace_side_dock",layoutFixture.setValue("dock","right")&&layoutFixture.effectiveDock()=="right");
        const auto layoutBefore=layoutFixture.values();
        check("workspace_invalid_no_mutation",!layoutFixture.setValue("dock","unknown")&&!layoutFixture.setValue("width",-1)&&layoutFixture.values()==layoutBefore);
        layoutFixture.configure(480,1040);
        check("workspace_orientation_profile",layoutFixture.orientation()=="portrait"&&layoutFixture.effectiveDock()=="bottom");
        check("workspace_narrow_fallback",layoutFixture.setValue("dock","left")&&layoutFixture.effectiveDock()=="bottom"&&layoutFixture.values()["dock"]=="left");
        check("workspace_overlay_side",layoutFixture.setValue("pinned",false)&&layoutFixture.effectiveDock()=="left");
        layoutFixture.selectPanel(2);layoutFixture.storeScroll(2,137);layoutFixture.moveTab(0,2);
        check("workspace_atomic_save",layoutFixture.save());
        UiWorkspace layoutRestored(out+"/layout_roundtrip.json");
        layoutRestored.configure(480,1040);
        check("workspace_restore_context",layoutRestored.load()&&layoutRestored.activePanel()==2&&layoutRestored.scrollFor(2)==137&&layoutRestored.tabs()==layoutFixture.tabs()&&layoutRestored.effectiveDock()=="left");
        layoutRestored.configure(960,540);
        check("workspace_restore_landscape",layoutRestored.effectiveDock()=="right");
        layoutRestored.resetLayout();
        check("workspace_reset_preserves_context",layoutRestored.activePanel()==2&&layoutRestored.scrollFor(2)==137);
        auto layoutStable=layoutRestored.values();
        QSaveFile brokenLayout(out+"/layout_roundtrip.json");
        const QByteArray brokenBytes("{\"schema\":1,\"owner\":\"SOLUM_UI_WORKSPACE\",\"profiles\":{},\"scroll\":{},\"activePanel\":0}");
        const bool brokenWritten=brokenLayout.open(QIODevice::WriteOnly)&&brokenLayout.write(brokenBytes)==brokenBytes.size()&&brokenLayout.commit();
        check("workspace_bad_load_atomic",brokenWritten&&!layoutRestored.load()&&layoutRestored.values()==layoutStable&&layoutRestored.activePanel()==2&&layoutRestored.scrollFor(2)==137);
        auto tabsStable=layoutRestored.tabs();
        check("workspace_bad_tab_no_mutation",!layoutRestored.moveTab(-1,0)&&!layoutRestored.moveTab(0,4)&&layoutRestored.tabs()==tabsStable);
        auto sceneRevisionBeforeLayout=model.revision();
        check("workspace_collapse_button",clickItem("collapsePanel",0.5,0.5)&&workspace.collapsed());
        capture("16_collapsed_workspace",960,540,4);
        check("workspace_expand_button",clickItem("collapsePanel",0.5,0.5)&&!workspace.collapsed());
        check("workspace_layout_no_scene_mutation",model.revision()==sceneRevisionBeforeLayout);
        auto dragItem=[&](const char *name,QPoint destination) {
            auto *item=findVisual(root,name);
            if(!item||!item->isVisible())return false;
            const QPoint origin=item->mapToScene(QPointF(item->width()/2,item->height()/2)).toPoint();
            QTest::mousePress(&view,Qt::LeftButton,Qt::NoModifier,origin);
            QTest::mouseMove(&view,destination,80);
            QTest::mouseRelease(&view,Qt::LeftButton,Qt::NoModifier,destination);
            QTest::qWait(100);return true;
        };
        workspace.resetLayout();workspace.selectPanel(0);QTest::qWait(100);
        check("workspace_header_drag_right",dragItem("panelTitleGrab",QPoint(860,160))&&workspace.effectiveDock()=="right");
        capture("17_right_dock",960,540,0);
        const int beforeResize=workspace.panelWidth();
        auto *resizeHandle=findVisual(root,"panelResizeGrip");
        const QPoint resizeOrigin=resizeHandle->mapToScene(QPointF(24,24)).toPoint();
        check("workspace_resize_drag",dragItem("panelResizeGrip",resizeOrigin-QPoint(72,0))&&workspace.panelWidth()==beforeResize+72);
        check("workspace_header_drag_bottom",dragItem("panelTitleGrab",QPoint(480,300))&&workspace.effectiveDock()=="bottom");
        capture("18_bottom_dock",960,540,0);
        view.resize(480,1040);QTest::qWait(100);
        check("workspace_options_event",clickItem("windowOptions",0.5,0.5)&&clickItem("panelMenu:panel.more",0.5,0.5)&&root->property("windowOptions").toBool());
        check("workspace_close_event",clickItem("closePanel",0.5,0.5)&&!workspace.open());
        check("workspace_reopen_event",clickItem("reopenPanel",0.5,0.5)&&workspace.open());
        check("workspace_save_event",clickItem("workspaceSave",0.5,0.5)&&workspace.message()==QString::fromUtf8("Раскладка сохранена"));
        workspace.setValue("pinned",false);
        check("workspace_load_event",clickItem("workspaceLoad",0.5,0.5)&&workspace.pinned());
        capture("19_workspace_controls",480,1040,0);
        check("workspace_options_close",clickItem("windowOptions",0.5,0.5)&&clickItem("panelMenu:panel.more",0.5,0.5)&&!root->property("windowOptions").toBool());
        view.resize(360,800);workspace.selectPanel(1);workspace.setValue("height",320);QTest::qWait(100);
        // Wait for actual layout/restore ticks, not a fixed sleep racing an offscreen frame.
        auto settleLayout=[&] {
            QElapsedTimer elapsed;elapsed.start();int stable=0;
            while(elapsed.elapsed()<1500&&stable<3) {
                view.grabWindow();QTest::qWait(30);
                stable=root->property("scrollRestorePending").toBool()?0:stable+1;
            }
            return stable>=3;
        };
        const bool scrollReady=settleLayout();
        auto *scrollView=findVisual(root,"propertyScroll");
        auto *flick=scrollView->property("contentItem").value<QObject*>();
        const double scrollTarget=std::min(70.0,std::max(0.0,(flick->property("contentHeight").toDouble()-flick->property("height").toDouble())/2));
        flick->setProperty("contentY",scrollTarget);QTest::qWait(50);
        check("workspace_tab_event",clickItem("workspaceTab:0",0.5,0.5)&&workspace.activePanel()==0);
        const bool tabReturned=clickItem("workspaceTab:1",0.5,0.5)&&settleLayout();
        printf("WORKSPACE_SCROLL expected=%.2f stored=%.2f actual=%.2f ready=%d pending=%d\n",scrollTarget,workspace.scrollFor(1),flick->property("contentY").toDouble(),scrollReady,root->property("scrollRestorePending").toBool());
        check("workspace_tab_return_scroll",scrollReady&&scrollTarget>1&&tabReturned&&workspace.activePanel()==1&&std::abs(flick->property("contentY").toDouble()-scrollTarget)<1);
        workspace.setValue("pinned",false);workspace.setValue("dock","right");
        capture("20_overlay_panel",480,1040,0);
        view.resize(960,540);const bool landscapeReady=settleLayout();
        printf("ORIENTATION expected=landscape/bottom/pinned actual=%s/%s/%d ready=%d\n",qPrintable(workspace.orientation()),qPrintable(workspace.effectiveDock()),workspace.pinned(),landscapeReady);
        check("workspace_live_orientation_restore",landscapeReady&&workspace.orientation()=="landscape"&&workspace.effectiveDock()=="bottom"&&workspace.pinned());
        view.resize(480,1040);const bool portraitReady=settleLayout();
        printf("ORIENTATION expected=portrait/right/unpinned actual=%s/%s/%d ready=%d\n",qPrintable(workspace.orientation()),qPrintable(workspace.effectiveDock()),workspace.pinned(),portraitReady);
        check("workspace_live_portrait_restore",portraitReady&&workspace.orientation()=="portrait"&&workspace.effectiveDock()=="right"&&!workspace.pinned());
        check("workspace_all_gestures_no_scene_mutation",model.revision()==sceneRevisionBeforeLayout);
        QTemporaryDir fileFixture(out+"/file-browser-XXXXXX");
        if(!fileFixture.isValid())return 6;
        QDir(fileFixture.path()).mkdir("folder");
        QImage sampleImage(8,8,QImage::Format_RGB32);sampleImage.fill(Qt::cyan);
        const bool imageWritten=sampleImage.save(fileFixture.path()+"/sample.png");
        UiFileBrowser fileTest(fileFixture.path());
        check("files_real_listing",imageWritten&&fileTest.rows().size()==2&&fileTest.rows()[0].toMap()["directory"].toBool());
        check("files_search_case",fileTest.setQuery("SAMPLE")&&fileTest.rows().size()==1&&fileTest.rows()[0].toMap()["name"]=="sample.png");
        fileTest.setQuery("");
        check("files_folder_navigation",fileTest.navigate("folder")&&fileTest.folder()=="folder"&&fileTest.rows().isEmpty()&&fileTest.up()&&fileTest.folder().isEmpty());
        const auto beforeUnsafe=fileTest.rows();
        check("files_escape_rejected",!fileTest.navigate("..")&&!fileTest.navigate("/etc")&&fileTest.rows()==beforeUnsafe&&fileTest.folder().isEmpty());
        check("files_filter_empty",fileTest.setFilter("models")&&fileTest.rows().size()==1&&fileTest.rows()[0].toMap()["directory"].toBool());
        check("files_bad_filter_no_mutation",!fileTest.setFilter("other")&&fileTest.filter()=="models");
        fileTest.setFilter("images");
        check("files_source_preview",fileTest.activate("sample.png")&&!fileTest.selected()["previewUrl"].toString().isEmpty()&&fileTest.selected()["status"]=="SOURCE_IMAGE_PREVIEW");
        check("files_missing_rejected",!fileTest.activate("missing.png")&&fileTest.selected()["name"]=="sample.png");
        QFile::remove(fileFixture.path()+"/sample.png");fileTest.refresh();
        check("files_deleted_selection_cleared",fileTest.selected().isEmpty());
        workspace.resetLayout();workspace.selectPanel(0);view.resize(480,1040);QTest::qWait(100);
        check("files_nav_event",clickItem("assetsButton",0.5,0.5)&&workspace.activePanel()==5);
        capture("21_files_root",480,1040,5);
        check("files_open_folder_event",clickItem("fileRow:icons",0.5,0.5)&&files.folder()=="icons");
        capture("22_files_folder",480,1040,5);
        check("files_up_event",clickItem("filesUp",0.5,0.5)&&files.folder().isEmpty());
        bool searchFocused=clickItem("filesSearch",0.5,0.5);
        for(const auto ch:QString("notfound"))QTest::keyClick(&view,static_cast<Qt::Key>(ch.toUpper().unicode()));QTest::qWait(80);
        check("files_search_ui",searchFocused&&files.query()=="notfound"&&files.rows().isEmpty());
        capture("23_files_empty",480,1040,5);
        files.setQuery("");QTest::qWait(60);
        check("files_filter_ui",clickItem("filesFilter:images",0.5,0.5)&&files.filter()=="images");
        check("files_sort_ui",clickItem("filesSort",0.5,0.5)&&files.sort()=="size");
        capture("24_files_landscape",960,540,5);
        auto waitBridge=[&] {
            QElapsedTimer elapsed;elapsed.start();
            while(assetBridge.busy()&&elapsed.elapsed()<17000)QTest::qWait(20);
            return !assetBridge.busy();
        };
        check("asset_bridge_available",assetBridge.available());
        check("asset_bridge_real_query",assetBridge.refresh()&&waitBridge()&&assetBridge.reason()=="QUERY_COMPLETE");
        view.resize(480,1040);files.activate("icons/original/palette.svg");QTest::qWait(100);
        check("asset_import_button_event",clickItem("filesImport",0.5,0.5)&&waitBridge()&&!assetBridge.items().isEmpty()&&!assetBridge.jobs().isEmpty()&&assetBridge.jobs().last().toMap()["state"]=="DONE");
        bool queuedFirst=assetBridge.enqueueImport("icons/original/palette.svg");
        bool queuedSecond=assetBridge.enqueueImport("icons/original/palette.svg");
        const int queuedId=assetBridge.jobs().isEmpty()?-1:assetBridge.jobs().last().toMap()["id"].toInt();
        check("asset_cancel_queued_only",queuedFirst&&queuedSecond&&assetBridge.cancelQueued(queuedId)&&waitBridge()&&assetBridge.jobs().last().toMap()["state"]=="CANCELLED"&&assetBridge.items().size()==1);
        check("asset_bad_project_no_mutation",!assetBridge.openProject("../outside")&&assetBridge.project()=="preview"&&assetBridge.items().size()==1);
        auto importedAssetId=assetBridge.items().isEmpty()?QString():assetBridge.items()[0].toMap()["assetId"].toString();
        check("asset_bridge_real_rename",assetBridge.renameAsset(importedAssetId,QString::fromUtf8("Палитра UI"))&&waitBridge()&&!assetBridge.items().isEmpty()&&assetBridge.items()[0].toMap()["name"]==QString::fromUtf8("Палитра UI"));
        capture("25_import_receipt",480,1040,5);
        check("asset_registry_tab_event",clickItem("registryMode",0.5,0.5)&&waitBridge()&&assetBridge.reason()=="QUERY_COMPLETE");
        capture("26_registered_assets",480,1040,5);
        QTemporaryDir collectionFixture(out+"/collections-proof-XXXXXX");
        if(!collectionFixture.isValid())return 6;
        UiAssetCollections groupTest(collectionFixture.path()+"/groups.json");
        const QString groupId=groupTest.create(QString::fromUtf8("Искры"));
        check("collections_create_stable_id",!groupId.isEmpty()&&groupTest.active()==groupId);
        check("collections_reference_not_payload",groupTest.addReference("asset:proof")&&groupTest.addReference("asset:proof")&&groupTest.members()==QStringList{"asset:proof"});
        check("collections_bad_reference_rejected",!groupTest.addReference("../invalid")&&groupTest.members()==QStringList{"asset:proof"});
        UiAssetCollections restoredGroups(collectionFixture.path()+"/groups.json");
        check("collections_roundtrip",restoredGroups.select(groupId)&&restoredGroups.members()==QStringList{"asset:proof"});
        restoredGroups.setProject("other");
        const bool isolated=restoredGroups.collections().isEmpty();restoredGroups.setProject("preview");
        check("collections_project_isolation",isolated&&restoredGroups.select(groupId)&&restoredGroups.members()==QStringList{"asset:proof"});
        check("collections_remove_reference_only",restoredGroups.removeReference("asset:proof")&&restoredGroups.members().isEmpty());
        check("collections_rename_keeps_id",restoredGroups.renameCollection(groupId,QString::fromUtf8("Новые ресурсы"))&&restoredGroups.active()==groupId&&restoredGroups.collections()[0].toMap()["name"]==QString::fromUtf8("Новые ресурсы"));
        const auto extraCollection=restoredGroups.create("Extra");
        check("collections_rename_duplicate_rejected",!restoredGroups.renameCollection(extraCollection,QString::fromUtf8("Новые ресурсы")));
        check("collections_delete_refs_not_payload",restoredGroups.deleteCollection(extraCollection)&&restoredGroups.collections().size()==1&&restoredGroups.active().isEmpty());
        restoredGroups.select(groupId);
        const auto beforeCorruptGroups=restoredGroups.collections();
        QSaveFile badGroups(collectionFixture.path()+"/groups.json");const QByteArray corruptGroups("{bad json");
        const bool badGroupsWritten=badGroups.open(QIODevice::WriteOnly)&&badGroups.write(corruptGroups)==corruptGroups.size()&&badGroups.commit();
        check("collections_corrupt_no_mutation",badGroupsWritten&&!restoredGroups.load()&&restoredGroups.collections()==beforeCorruptGroups);
        check("collections_corrupt_blocks_overwrite",restoredGroups.create("Blocked").isEmpty());
        check("registry_query_no_match",assetBridge.setQuery("not_present")&&waitBridge()&&assetBridge.items().isEmpty()&&assetBridge.totalItems()==1);
        assetBridge.clearFilters();waitBridge();
        bool staleSnapshotSeen=false;
        assetBridge.setQuery("not_present");assetBridge.refresh();
        assetBridge.setQuery(QString::fromUtf8("Палитра"));
        const auto staleConnection=QObject::connect(&assetBridge,&UiAssetBridge::changed,[&]{if(assetBridge.query()==QString::fromUtf8("Палитра")&&assetBridge.reason()=="QUERY_COMPLETE"&&assetBridge.items().isEmpty())staleSnapshotSeen=true;});
        const bool rapidQueryReady=waitBridge();QObject::disconnect(staleConnection);
        check("registry_latest_query_wins",rapidQueryReady&&!staleSnapshotSeen&&assetBridge.items().size()==1);
        assetBridge.clearFilters();waitBridge();
        const bool registrySearchFocused=clickItem("registrySearch",0.5,0.5);
        for(const auto ch:QString("missing"))QTest::keyClick(&view,static_cast<Qt::Key>(ch.toUpper().unicode()));
        check("registry_search_ui",registrySearchFocused&&waitBridge()&&assetBridge.query()=="missing"&&assetBridge.items().isEmpty());
        capture("27_registry_query_empty",480,1040,5);
        check("registry_clear_ui",clickItem("registryClear",0.5,0.5)&&waitBridge()&&assetBridge.items().size()==1&&assetBridge.query().isEmpty());
        check("registry_type_filter_ui",clickItem("registryType:TEXTURE",0.5,0.5)&&waitBridge()&&assetBridge.items().isEmpty()&&assetBridge.totalItems()==1);
        clickItem("registryClear",0.5,0.5);waitBridge();
        check("registry_select_details_ui",clickItem(qPrintable("registryRow:"+importedAssetId),0.5,0.5)&&assetBridge.selectedItem()["assetId"]==importedAssetId&&assetBridge.selectedItem()["license"]=="UNAVAILABLE");
        capture("28_asset_details",480,1040,5);
        clickItem("registryDetailsBack",0.5,0.5);
        const bool groupsOpened=clickItem("collectionToggle",0.5,0.5);
        auto *newGroupName=findVisual(root,"collectionName");if(newGroupName)newGroupName->setProperty("text",QString::fromUtf8("Мои ресурсы"));
        check("collection_create_ui",groupsOpened&&clickItem("collectionCreate",0.5,0.5)&&waitBridge()&&!assetBridge.collections().active().isEmpty()&&assetBridge.items().isEmpty()&&assetBridge.totalItems()==1);
        check("collection_add_selected_ui",clickItem("collectionAdd",0.5,0.5)&&waitBridge()&&assetBridge.items().size()==1);
        check("collection_remove_not_delete_ui",clickItem("collectionRemove",0.5,0.5)&&waitBridge()&&assetBridge.items().isEmpty()&&assetBridge.totalItems()==1);
        clickItem("collectionAdd",0.5,0.5);waitBridge();clickItem("collectionToggle",0.5,0.5);
        capture("29_asset_collection",480,1040,5);
        check("registry_hash_filter_requires_opt_in",!assetBridge.setValidationFilter("DERIVED_HASH_MISMATCH")&&assetBridge.validationFilter().isEmpty()&&!assetBridge.verifyHashes());
        check("registry_hash_verification_opt_in",assetBridge.setVerifyHashes(true)&&waitBridge()&&assetBridge.hashesVerified()&&assetBridge.items().size()==1);
        check("registry_bad_type_no_mutation",!assetBridge.setTypeFilter("NOT_A_TYPE")&&assetBridge.typeFilter().isEmpty());
        check("registry_advanced_ui",clickItem("registryAdvanced",0.5,0.5));
        capture("30_registry_advanced",480,1040,5);
        capture("31_registry_advanced_landscape",960,540,5);
        QTemporaryDir editFixture(out+"/folder-edit-XXXXXX");
        if(!editFixture.isValid())return 6;
        UiFileBrowser editFolders(editFixture.path(),nullptr,editFixture.path()+".json");
        check("folder_readonly_denies_write",!fileTest.createFolder("Protected")&&!QFileInfo::exists(fileFixture.path()+"/Protected"));
        check("folder_create_real",editFolders.createFolder("Materials")&&QFileInfo(editFixture.path()+"/Materials").isDir());
        check("folder_reject_traversal",!editFolders.createFolder("../outside")&&!editFolders.createFolder(".hidden")&&!editFolders.createFolder("bad/name"));
        check("folder_color_real",editFolders.setFolderColor("Materials","#AD91E8")&&editFolders.rows()[0].toMap()["folderColor"]=="#ad91e8");
        auto colorBefore=editFolders.rows();
        check("folder_bad_color_atomic",!editFolders.setFolderColor("Materials","nonsense")&&editFolders.rows()==colorBefore);
        editFolders.navigate("Materials");editFolders.createFolder("Maps");editFolders.setFolderColor("Materials/Maps","#7baff5");editFolders.up();
        check("folder_rename_preserves_tree",editFolders.updateFolder("Materials","Surfaces","#e7b66b")&&QFileInfo(editFixture.path()+"/Surfaces/Maps").isDir()&&!QFileInfo::exists(editFixture.path()+"/Materials"));
        editFolders.navigate("Surfaces");
        check("folder_rename_moves_child_color",editFolders.rows()[0].toMap()["folderColor"]=="#7baff5");editFolders.up();
        check("folder_duplicate_rejected",!editFolders.createFolder("Surfaces"));
        check("folder_delete_to_trash",editFolders.trashFolder("Surfaces")&&editFolders.canRestore()&&editFolders.rows().isEmpty());
        UiFileBrowser restoredFolders(editFixture.path(),nullptr,editFixture.path()+".json");
        check("folder_trash_survives_restart",restoredFolders.canRestore()&&restoredFolders.restoreLastFolder()&&QFileInfo(editFixture.path()+"/Surfaces/Maps").isDir()&&restoredFolders.rows()[0].toMap()["folderColor"]=="#e7b66b");
        check("folder_private_trash_hidden",!restoredFolders.navigate(".solum-trash")&&restoredFolders.folder().isEmpty());
        check("folder_root_delete_denied",!restoredFolders.trashFolder(""));
        restoredFolders.trashFolder("Surfaces");restoredFolders.createFolder("Surfaces");
        check("folder_restore_conflict_no_overwrite",!restoredFolders.restoreLastFolder()&&restoredFolders.canRestore()&&QFileInfo(editFixture.path()+"/Surfaces").isDir());
        check("folder_symlink_not_mutable",QFile::link(fileFixture.path(),editFixture.path()+"/link")&&!restoredFolders.trashFolder("link")&&!restoredFolders.renameFolder("link","renamed"));
        const auto stable=restoredFolders.rows();
        QSaveFile brokenFolderMetadata(editFixture.path()+".json");const QByteArray badFolderBytes("{broken");
        const bool corrupted=brokenFolderMetadata.open(QIODevice::WriteOnly)&&brokenFolderMetadata.write(badFolderBytes)==badFolderBytes.size()&&brokenFolderMetadata.commit();
        UiFileBrowser blockedFolders(editFixture.path(),nullptr,editFixture.path()+".json");
        check("folder_corrupt_metadata_blocks_mutation",corrupted&&!blockedFolders.createFolder("MustNotExist")&&!QFileInfo::exists(editFixture.path()+"/MustNotExist"));
        workspace.resetLayout();view.resize(480,1040);workspace.selectPanel(5);QTest::qWait(100);
        check("folder_workspace_tab_ui",clickItem("foldersMode",0.5,0.5));
        check("folder_create_dialog_ui",clickItem("folderCreate",0.5,0.5));
        auto *folderName=findVisual(view.contentItem(),"folderName");if(folderName)folderName->setProperty("text",QString::fromUtf8("Материалы"));
        check("folder_create_click_real",clickItem("folderSave",0.5,0.5)&&userFiles.rows().size()==1&&QFileInfo(userFilesRoot+QString::fromUtf8("/Материалы")).isDir());
        auto holdFolder=[&](const QString &path){
            auto *item=findVisual(view.contentItem(),"fileRow:"+path);if(!item||!item->isVisible())return false;
            const QPoint pos=item->mapToScene(QPointF(item->width()/2,item->height()/2)).toPoint();
            QTest::mousePress(&view,Qt::LeftButton,Qt::NoModifier,pos);QTest::qWait(620);
            QTest::mouseRelease(&view,Qt::LeftButton,Qt::NoModifier,pos);QTest::qWait(80);
            auto *option=findVisual(view.contentItem(),"folderMenu:folder.rename");return option&&option->isVisible();
        };
        check("folder_long_press_menu_no_navigation",holdFolder(QString::fromUtf8("Материалы"))&&userFiles.folder().isEmpty());
        capture("36_folder_context_menu",480,1040,5);
        const bool folderEdit=clickItem("folderMenu:folder.rename",0.5,0.5);
        check("folder_color_click_ui",folderEdit&&clickItem("folderColor:#ad91e8",0.5,0.5));
        capture("32_folder_settings",480,1040,5);
        folderName=findVisual(view.contentItem(),"folderName");if(folderName)folderName->setProperty("text",QString::fromUtf8("Поверхности"));
        check("folder_update_click_real",clickItem("folderSave",0.5,0.5)&&userFiles.rows().size()==1&&userFiles.rows()[0].toMap()["name"]==QString::fromUtf8("Поверхности")&&userFiles.rows()[0].toMap()["folderColor"]=="#ad91e8");
        userFiles.createFolder(QString::fromUtf8("Текстуры"));userFiles.setFolderColor(QString::fromUtf8("Текстуры"),"#7baff5");
        userFiles.createFolder(QString::fromUtf8("Модели"));userFiles.setFolderColor(QString::fromUtf8("Модели"),"#e7b66b");
        userFiles.createFolder(QString::fromUtf8("Сцены"));userFiles.setFolderColor(QString::fromUtf8("Сцены"),"#91bc91");
        QSize tintedSize;const auto tinted=icons->requestImage("folder/ad91e8",&tintedSize,QSize(96,96));
        int tintedPixels=0;for(int y=0;y<tinted.height();++y)for(int x=0;x<tinted.width();++x){const auto color=tinted.pixelColor(x,y);if(color.alpha()>240&&std::abs(color.red()-173)<=1&&std::abs(color.green()-145)<=1&&std::abs(color.blue()-232)<=1)++tintedPixels;}
        check("folder_svg_actual_fill_color",tintedSize==QSize(96,96)&&tintedPixels>2000&&icons->requestImage("folder/../../bad",nullptr,{}).isNull());
        auto *grid=findVisual(root,"filesList");auto *tile0=findVisual(root,QString::fromUtf8("fileRow:Модели"));auto *tile1=findVisual(root,QString::fromUtf8("fileRow:Поверхности"));auto *tile3=findVisual(root,QString::fromUtf8("fileRow:Текстуры"));
        check("folder_grid_wraps_horizontally",grid&&grid->property("columns").toInt()>=3&&tile0&&tile1&&tile3&&tile1->mapToScene({}).x()>tile0->mapToScene({}).x()&&std::abs(tile1->mapToScene({}).y()-tile0->mapToScene({}).y())<1&&tile3->mapToScene({}).y()>tile0->mapToScene({}).y());
        capture("33_colored_folders",480,1040,5);
        const auto previousClipboard=QGuiApplication::clipboard()->text();
        check("folder_copy_path_menu",holdFolder(QString::fromUtf8("Поверхности"))&&clickItem("folderMenu:folder.copyPath",0.5,0.5)&&QGuiApplication::clipboard()->text()==QFileInfo(userFilesRoot+QString::fromUtf8("/Поверхности")).canonicalFilePath());
        QGuiApplication::clipboard()->setText(previousClipboard);
        const bool openedForDelete=holdFolder(QString::fromUtf8("Модели"));
        check("folder_delete_needs_confirmation",openedForDelete&&clickItem("folderMenu:folder.trash",0.5,0.5)&&userFiles.rows().size()==4);
        capture("34_folder_delete_confirmation",480,1040,5);
        check("folder_delete_cancel_no_mutation",clickItem("folderKeep",0.5,0.5)&&userFiles.rows().size()==4);
        holdFolder(QString::fromUtf8("Модели"));clickItem("folderMenu:folder.trash",0.5,0.5);
        check("folder_delete_confirm_real",clickItem("folderTrashAccept",0.5,0.5)&&userFiles.rows().size()==3&&userFiles.canRestore());
        check("folder_restore_click_real",clickItem("folderRestore",0.5,0.5)&&userFiles.rows().size()==4&&!userFiles.canRestore());
        capture("35_folders_landscape",960,540,5);
        view.resize(480,1040);QTest::qWait(100);clickItem("registryMode",0.5,0.5);waitBridge();
        clickItem("registryAdvanced",0.5,0.5);
        clickItem("collectionToggle",0.5,0.5);
        clickItem("collectionRenameName",0.5,0.5);
        auto *renameCollection=findVisual(root,"collectionRenameName");if(renameCollection)renameCollection->setProperty("text",QString::fromUtf8("Ресурсы проекта"));
        const auto idBeforeRename=assetBridge.collections().active();
        check("collection_rename_ui_stable_id",clickItem("collectionRename",0.5,0.5)&&assetBridge.collections().active()==idBeforeRename&&assetBridge.collections().collections()[0].toMap()["name"]==QString::fromUtf8("Ресурсы проекта"));
        check("collection_delete_confirm_ui",clickItem("collectionDelete",0.5,0.5)&&assetBridge.collections().collections().size()==1);
        check("collection_delete_cancel_ui",clickItem("collectionDeleteCancel",0.5,0.5)&&assetBridge.collections().collections().size()==1);
        clickItem("collectionDelete",0.5,0.5);
        check("collection_delete_keeps_registry_asset",clickItem("collectionDeleteAccept",0.5,0.5)&&waitBridge()&&assetBridge.collections().collections().isEmpty()&&assetBridge.totalItems()==1);
        // R2 shell exercises the actual shared menu, never direct fake UI state.
        workspace.resetLayout();view.resize(960,540);workspace.selectPanel(5);QTest::qWait(100);
        const auto shellRevision=model.revision();
        check("panel_gear_right",clickItem("windowOptions",0.5,0.5)&&clickItem("panelMenu:panel.right",0.5,0.5)&&workspace.effectiveDock()=="right");
        check("panel_gear_unpin",clickItem("windowOptions",0.5,0.5)&&clickItem("panelMenu:panel.pin",0.5,0.5)&&!workspace.pinned());
        check("panel_gear_left",clickItem("windowOptions",0.5,0.5)&&clickItem("panelMenu:panel.left",0.5,0.5)&&workspace.effectiveDock()=="left");
        check("panel_gear_bottom",clickItem("windowOptions",0.5,0.5)&&clickItem("panelMenu:panel.bottom",0.5,0.5)&&workspace.effectiveDock()=="bottom");
        check("panel_gear_collapse",clickItem("windowOptions",0.5,0.5)&&clickItem("panelMenu:panel.collapse",0.5,0.5)&&workspace.collapsed());
        check("panel_gear_expand",clickItem("collapsePanel",0.5,0.5)&&!workspace.collapsed());
        check("panel_gear_hide",clickItem("windowOptions",0.5,0.5)&&clickItem("panelMenu:panel.hide",0.5,0.5)&&!workspace.open());
        capture("37_hidden_panel",960,540,5);
        check("panel_gear_reopen",clickItem("reopenPanel",0.5,0.5)&&workspace.open());
        check("panel_gear_reset",clickItem("windowOptions",0.5,0.5)&&clickItem("panelMenu:panel.reset",0.5,0.5)&&workspace.pinned()&&workspace.effectiveDock()=="left");
        const bool gearClicked=clickItem("windowOptions",0.5,0.5);
        auto *gearEntry=findVisual(view.contentItem(),"panelMenu:panel.hide");
        check("panel_gear_popup",gearClicked&&root->property("panelMenuOpen").toBool()&&gearEntry&&gearEntry->isVisible());
        capture("38_panel_gear",960,540,5);
        QTest::keyClick(&view,Qt::Key_Escape);QTest::qWait(80);
        auto *gearMenu=findVisual(view.contentItem(),"panelMenu:panel.hide");
        // Qt detaches closed popup items from the window visual tree.
        check("panel_gear_escape",!root->property("panelMenuOpen").toBool()&&(!gearMenu||!gearMenu->isVisible()));
        view.resize(480,1040);QTest::qWait(100);
        const auto beforeFocusLayout=workspace.values();const int beforeFocusPanel=workspace.activePanel();
        const auto beforeFocusSelected=userFiles.selected();const auto beforeFocusAsset=assetBridge.selectedAssetId();
        check("focus_enter",clickItem("focusEnter",0.5,0.5)&&root->property("focusMode").toBool());
        auto *viewportItem=findVisual(root,"viewportFrame");auto *inspectorItem=findVisual(root,"inspectorFrame");
        check("focus_full_viewport",viewportItem&&viewportItem->width()==480&&viewportItem->height()==1040&&viewportItem->x()==0&&viewportItem->y()==0&&inspectorItem&&!inspectorItem->isVisible());
        capture("39_focus_portrait",480,1040,5);
        check("focus_no_layout_or_selection_mutation",workspace.values()==beforeFocusLayout&&workspace.activePanel()==beforeFocusPanel&&userFiles.selected()==beforeFocusSelected&&assetBridge.selectedAssetId()==beforeFocusAsset&&model.revision()==shellRevision);
        check("focus_visible_restore",clickItem("focusRestore",0.5,0.5)&&!root->property("focusMode").toBool()&&inspectorItem->isVisible()&&workspace.values()==beforeFocusLayout);
        clickItem("focusEnter",0.5,0.5);QTest::keyClick(&view,Qt::Key_Escape);QTest::qWait(80);
        check("focus_escape_restore",!root->property("focusMode").toBool());
        clickItem("focusEnter",0.5,0.5);view.resize(960,540);QTest::qWait(120);
        check("focus_rotation_preserves_mode_and_context",root->property("focusMode").toBool()&&viewportItem->width()==960&&viewportItem->height()==540&&workspace.activePanel()==beforeFocusPanel);
        check("focus_restore_after_rotation",clickItem("focusRestore",0.5,0.5)&&!root->property("focusMode").toBool()&&workspace.effectiveDock()=="left"&&inspectorItem->isVisible());
        workspace.setValue("open",false);clickItem("focusEnter",0.5,0.5);clickItem("focusRestore",0.5,0.5);
        check("focus_preserves_hidden_panel",!workspace.open());
        workspace.setValue("open",true);workspace.setValue("collapsed",true);clickItem("focusEnter",0.5,0.5);clickItem("focusRestore",0.5,0.5);
        check("focus_preserves_collapsed_panel",workspace.collapsed());
        workspace.setValue("collapsed",false);
        check("shell_actions_no_scene_mutation",model.revision()==shellRevision);
        // U06 canonical type categories and bounded real texture preview.
        assetBridge.clearFilters();waitBridge();
        check("registry_categories_from_owner",assetBridge.folders().size()==8&&assetBridge.folders()[0].toMap()["type"]=="MODEL"&&assetBridge.folders()[0].toMap()["folder"]=="/Model");
        const auto beforeBadFolder=assetBridge.folderFilter();
        check("registry_category_unknown_atomic",!assetBridge.setFolderFilter("../../escape")&&assetBridge.folderFilter()==beforeBadFolder);
        check("registry_category_before_limit",assetBridge.setFolderFilter("/Material")&&waitBridge()&&assetBridge.items().isEmpty()&&assetBridge.totalItems()==1);
        assetBridge.clearFilters();waitBridge();
        check("registry_clear_category",assetBridge.folderFilter()=="/All"&&assetBridge.items().size()==1);
        check("registry_real_texture_import",assetBridge.enqueueImport("scene-reference.jpg")&&waitBridge()&&assetBridge.totalItems()==2);
        QString textureId;QString previewUrl;
        for(const auto &item:assetBridge.items())if(item.toMap()["type"]=="TEXTURE") {textureId=item.toMap()["assetId"].toString();previewUrl=item.toMap()["previewUrl"].toString();}
        check("registry_bounded_managed_texture_preview",!textureId.isEmpty()&&QFileInfo(QUrl(previewUrl).toLocalFile()).isFile()&&QUrl(previewUrl).toLocalFile().contains("/assets/by-id/"));
        bool otherHasNoPreview=false;for(const auto &item:assetBridge.items())if(item.toMap()["type"]=="OTHER")otherHasNoPreview=item.toMap()["previewUrl"].toString().isEmpty();
        check("registry_no_svg_or_fake_material_preview",otherHasNoPreview);
        view.resize(480,1040);workspace.selectPanel(5);QTest::qWait(100);workspace.setValue("height",730);QTest::qWait(100);
        auto *registryPanel=findVisual(root,"registryPanel");
        if(registryPanel&&registryPanel->property("collectionTools").toBool())clickItem("collectionToggle",0.5,0.5);
        auto *registryGrid=findVisual(root,"registryList");
        const double fullGridWidth=registryGrid?registryGrid->width():0;
        check("registry_category_tree_open",clickItem("registryTreeToggle",0.5,0.5)&&registryGrid&&registryGrid->width()<fullGridWidth);
        check("registry_category_tree_query",clickItem("registryFolder:/Texture",0.5,0.5)&&waitBridge()&&assetBridge.folderFilter()=="/Texture"&&assetBridge.items().size()==1&&assetBridge.items()[0].toMap()["assetId"]==textureId);
        capture("40_registry_categories",480,1040,5);
        check("registry_category_root_collapse",clickItem("registryRootExpand",0.5,0.5));
        auto *category=findVisual(root,"registryFolder:/Texture");
        check("registry_category_children_hidden",category&&!category->isVisible());
        check("registry_category_root_reopen",clickItem("registryRootExpand",0.5,0.5)&&category&&category->isVisible());
        const auto selectedBeforeHide=assetBridge.selectedAssetId();
        check("registry_category_hide_reclaims_space",clickItem("registryTreeHide",0.5,0.5)&&registryGrid->width()==fullGridWidth&&assetBridge.folderFilter()=="/Texture"&&assetBridge.selectedAssetId()==selectedBeforeHide);
        auto *textureBadge=findVisual(root,"registryBadge:"+textureId);
        check("registry_correct_type_badge",textureBadge&&textureBadge->property("text")=="T");
        auto *texturePreview=findVisual(root,"registryPreview:"+textureId);
        QElapsedTimer previewWait;previewWait.start();
        while(texturePreview&&texturePreview->property("status").toInt()==2&&previewWait.elapsed()<1500)QTest::qWait(20);
        check("registry_real_texture_decoded",texturePreview&&texturePreview->property("status").toInt()==1);
        capture("41_registry_texture_grid",480,1040,5);
        check("registry_grid_select_details",clickItem(qPrintable("registryRow:"+textureId),0.5,0.5)&&assetBridge.selectedAssetId()==textureId&&registryPanel->property("details").toBool());
        check("registry_details_return_context",clickItem("registryDetailsBack",0.5,0.5)&&assetBridge.folderFilter()=="/Texture"&&assetBridge.selectedAssetId()==textureId);
        check("registry_category_ui_no_scene_mutation",model.revision()==shellRevision);
        const auto jobsBeforeDialog=assetBridge.jobs();
        auto *filesBrowser=findVisual(root,"filesBrowser");
        check("jobs_dialog_open",clickItem("jobsOpen",0.5,0.5)&&filesBrowser&&filesBrowser->property("jobsOpen").toBool());
        auto *jobsList=findVisual(view.contentItem(),"jobsList");
        check("jobs_dialog_actual_history",jobsList&&jobsList->property("count").toInt()==jobsBeforeDialog.size());
        capture("42_asset_jobs",480,1040,5);
        QTest::keyClick(&view,Qt::Key_Escape);QTest::qWait(80);
        check("jobs_dialog_escape_preserves_history",filesBrowser&&!filesBrowser->property("jobsOpen").toBool()&&assetBridge.jobs()==jobsBeforeDialog);
        check("jobs_dialog_refresh_owner",clickItem("jobsOpen",0.5,0.5)&&clickItem("jobsRefresh",0.5,0.5)&&waitBridge()&&assetBridge.reason()=="QUERY_COMPLETE"&&assetBridge.folderFilter()=="/Texture"&&assetBridge.selectedAssetId()==textureId);
        check("jobs_dialog_close",clickItem("jobsClose",0.5,0.5)&&filesBrowser&&!filesBrowser->property("jobsOpen").toBool());
        check("jobs_dialog_no_scene_or_job_mutation",model.revision()==shellRevision&&assetBridge.jobs()==jobsBeforeDialog);
        view.resize(1280,800);QTest::qWait(120);
        auto waitGraph=[&]{QElapsedTimer elapsed;elapsed.start();while(graphBridge.busy()&&elapsed.elapsed()<95000)QTest::qWait(20);QTest::qWait(100);return !graphBridge.busy();};
        check("graph_open_existing_owner",clickItem("graphOpen",.5,.5)&&waitGraph()&&graphBridge.reason()=="OWNER_ACCEPTED"&&graphBridge.snapshot()["nodes"].toList().size()==7&&root->property("graphMode").toBool());
        auto *graphView=findVisual(root,"graphView");
        const QString graphInitialHash=graphBridge.snapshot()["compiled_sha256"].toString();
        int numberBranches=0;for(const auto &link:graphBridge.snapshot()["links"].toList())if(link.toMap()["from"]=="amount.out")++numberBranches;
        check("graph_canonical_fanout",numberBranches==2&&!graphInitialHash.isEmpty());
        auto *filledPin=findVisual(root,"graphPinDot:amount.out"),*freePin=findVisual(root,"graphPinDot:offset.y");
        check("graph_connected_filled_free_hollow",filledPin&&freePin&&filledPin->property("color").value<QColor>()==QColor("#83c57c")&&freePin->property("color").value<QColor>()!=filledPin->property("color").value<QColor>());
        const bool numberEdited=clickItem("graph:number-plus:graph.value",.5,.5)&&waitGraph();
        double graphNumber=0;for(const auto &node:graphBridge.snapshot()["nodes"].toList())if(node.toMap()["id"]=="amount")graphNumber=node.toMap()["params"].toMap()["value"].toDouble();
        check("graph_numeric_UI_changes_compiled_effect",numberEdited&&graphBridge.reason()=="OWNER_ACCEPTED"&&std::abs(graphNumber-.8)<.00001&&graphBridge.snapshot()["compiled_sha256"].toString()!=graphInitialHash);
        const QString graphChangedHash=graphBridge.snapshot()["compiled_sha256"].toString();
        const auto graphRev=graphBridge.snapshot()["state"].toMap()["revision"].toInt();
        check("graph_type_reject_via_pins",clickItem("graphPin:amount.out",.5,.5)&&clickItem("graphPin:output.effect",.5,.5)&&waitGraph()&&graphBridge.reason()=="GRAPH_TYPE_OR_UNIT_MISMATCH"&&graphBridge.snapshot()["state"].toMap()["revision"].toInt()==graphRev&&graphBridge.snapshot()["compiled_sha256"]==graphChangedHash);
        auto *sizeHeader=findVisual(root,"graphNode:size");
        const QPoint sizeOrigin=sizeHeader?sizeHeader->mapToScene(QPointF(sizeHeader->width()/2,sizeHeader->height()/2)).toPoint():QPoint();
        check("graph_drag_existing_layout_transaction",sizeHeader&&dragItem("graphNode:size",sizeOrigin+QPoint(32,16))&&waitGraph()&&graphBridge.reason()=="OWNER_ACCEPTED"&&graphBridge.snapshot()["state"].toMap()["revision"].toInt()>graphRev&&graphBridge.snapshot()["compiled_sha256"]==graphChangedHash);
        check("graph_undo_owner_preserves_execution",clickItem("graphUndo",.5,.5)&&waitGraph()&&graphBridge.reason()=="OWNER_ACCEPTED"&&graphBridge.snapshot()["compiled_sha256"]==graphChangedHash);
        check("graph_save_actual_source",clickItem("graphSave",.5,.5)&&waitGraph()&&QFileInfo(graphProject+"/qt.vfxgraph").isFile()&&graphBridge.reason()=="OWNER_ACCEPTED");
        check("graph_disconnect_keeps_valid_owner_graph",graphBridge.unlink("offset.out","output.layers")&&waitGraph()&&graphBridge.reason()=="GRAPH_UNCONNECTED_NODE"&&graphBridge.snapshot()["compiled_sha256"]==graphChangedHash);
        check("graph_valid_link_via_pins",clickItem("graphPin:offsetValue.out",.5,.5)&&clickItem("graphPin:offset.x",.5,.5)&&waitGraph()&&graphBridge.reason()=="OWNER_ACCEPTED"&&graphBridge.snapshot()["compiled_sha256"]!=graphChangedHash);
        check("graph_link_undo_restores_execution",graphBridge.action("undo")&&waitGraph()&&graphBridge.snapshot()["compiled_sha256"]==graphChangedHash);
        const auto graphStableRevision=graphBridge.snapshot()["state"].toMap()["revision"];
        const double zoomBefore=graphView?graphView->property("zoom").toDouble():0;
        check("graph_zoom_UI",clickItem("graphZoomIn",.5,.5)&&graphView&&graphView->property("zoom").toDouble()>zoomBefore&&graphBridge.snapshot()["state"].toMap()["revision"]==graphStableRevision);
        clickItem("graphFit",.5,.5);
        capture("43_graph_wide",1280,800,5);
        view.resize(480,1040);QTest::qWait(120);
        if(graphView)graphView->setProperty("selectedNode","amount");
        check("graph_frame_selected_UI",clickItem("graphFrameSelected",.5,.5)&&graphView&&graphView->property("zoom").toDouble()==1);
        capture("44_graph_portrait",480,1040,5);
        check("graph_focus_UI",clickItem("focusEnter",.5,.5)&&root->property("focusMode").toBool());
        capture("45_graph_focus",480,1040,5);
        check("graph_focus_restore_context",clickItem("focusRestore",.5,.5)&&root->property("graphMode").toBool()&&graphBridge.snapshot()["state"].toMap()["revision"]==graphStableRevision);
        check("graph_no_second_scene_or_fake_preview",model.revision()==shellRevision&&graphBridge.snapshot()["render_status"]=="NOT_CONNECTED_TO_FILAMENT");
        check("graph_return_assets",clickItem("assetsButton",.5,.5)&&!root->property("graphMode").toBool()&&workspace.activePanel()==5);
        view.resize(1280,800);QTest::qWait(100);clickItem("graphOpen",.5,.5);waitGraph();
        const auto acceptedBeforeDraft=graphBridge.snapshot()["compiled_sha256"];
        const auto acceptedRevision=graphBridge.snapshot()["state"].toMap()["revision"];
        check("graph_draft_begin_UI",clickItem("graphEdit",.5,.5)&&waitGraph()&&graphBridge.snapshot()["draft"].toMap()["active"].toBool());
        const int draftBeforeGesture=graphBridge.snapshot()["draft"].toMap()["revision"].toInt();
        auto *numberGrip=findVisual(root,"graph:number-drag:graph.value");
        if(numberGrip){const QPoint p=numberGrip->mapToScene(QPointF(numberGrip->width()/2,numberGrip->height()/2)).toPoint();QTest::mousePress(&view,Qt::LeftButton,Qt::NoModifier,p);QTest::mouseMove(&view,p+QPoint(45,0),20);QTest::qWait(200);}
        check("graph_numeric_drag_staged_not_sent",numberGrip&&graphView->property("numberGesture").toBool()&&graphView->property("stagedNumber").toDouble()>.8&&!findVisual(root,"graphDiscard")->isEnabled()&&!graphBridge.busy()&&graphBridge.snapshot()["draft"].toMap()["revision"].toInt()==draftBeforeGesture);
        if(numberGrip){const QPoint p=numberGrip->mapToScene(QPointF(numberGrip->width()/2,numberGrip->height()/2)).toPoint();QTest::mouseRelease(&view,Qt::LeftButton,Qt::NoModifier,p+QPoint(45,0));}
        check("graph_numeric_drag_one_final_draft_commit",waitGraph()&&!graphView->property("numberGesture").toBool()&&graphBridge.snapshot()["draft"].toMap()["revision"].toInt()==draftBeforeGesture+1&&graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft);
        check("graph_free_disconnect_is_draft_only",graphBridge.unlink("offset.out","output.layers")&&waitGraph()&&graphBridge.reason()=="DRAFT_UPDATED_NOT_APPLIED"&&graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft&&graphBridge.snapshot()["state"].toMap()["revision"]==acceptedRevision);
        check("graph_invalid_apply_keeps_draft_and_effect",clickItem("graphApply",.5,.5)&&waitGraph()&&graphBridge.reason()=="GRAPH_UNCONNECTED_NODE"&&graphBridge.snapshot()["draft"].toMap()["active"].toBool()&&graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft);
        capture("46_graph_invalid_draft",1280,800,5);
        check("graph_cancel_restores_accepted_UI",clickItem("graphDiscard",.5,.5)&&waitGraph()&&!graphBridge.snapshot()["draft"].toMap()["active"].toBool()&&graphBridge.snapshot()["nodes"].toList().size()==7&&graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft);
        check("graph_palette_add_real_draft_node",clickItem("graphEdit",.5,.5)&&waitGraph()&&clickItem("graphAdd",.5,.5)&&clickItem("graphPalette:Number",.5,.5)&&waitGraph()&&graphBridge.snapshot()["nodes"].toList().size()==8&&graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft);
        check("graph_new_node_selected",graphView->property("selectedNode")=="draft1");
        check("graph_palette_unit_choice",clickItem("graphUnitChoice",.5,.5)&&clickItem("graphUnit:metres",.5,.5)&&waitGraph()&&graphBridge.reason()=="DRAFT_UPDATED_NOT_APPLIED");
        clickItem("graphFit",.5,.5);
        check("graph_connect_new_node_in_draft",clickItem("graphPin:draft1.out",.5,.5)&&clickItem("graphPin:offset.x",.5,.5)&&waitGraph()&&graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft);
        capture("47_graph_new_node_draft",1280,800,5);
        check("graph_apply_new_node_changes_execution",clickItem("graphApply",.5,.5)&&waitGraph()&&graphBridge.reason()=="OWNER_ACCEPTED"&&!graphBridge.snapshot()["draft"].toMap()["active"].toBool()&&graphBridge.snapshot()["compiled_sha256"]!=acceptedBeforeDraft);
        capture("48_graph_applied_new_node",1280,800,5);
        check("graph_new_node_undo_existing_owner",graphBridge.action("undo")&&waitGraph()&&graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft&&graphBridge.snapshot()["nodes"].toList().size()==7);
        check("graph_draft_delete_and_cancel",clickItem("graphEdit",.5,.5)&&waitGraph()&&graphBridge.removeNode("amount")&&waitGraph()&&graphBridge.snapshot()["nodes"].toList().size()==6&&clickItem("graphDiscard",.5,.5)&&waitGraph()&&graphBridge.snapshot()["nodes"].toList().size()==7);
        clickItem("graphFit",.5,.5);
        auto *graphSurface=findVisual(root,"graphSurface");
        const double holdX=24,holdY=24;
        const double holdPanX=graphView->property("panX").toDouble(),holdPanY=graphView->property("panY").toDouble();
        const double insertionX=graphView?(holdX-graphView->property("panX").toDouble())/graphView->property("zoom").toDouble():0;
        const double insertionY=graphView?(holdY-graphView->property("panY").toDouble())/graphView->property("zoom").toDouble():0;
        if(graphSurface){const QPoint p=graphSurface->mapToScene(QPointF(holdX,holdY)).toPoint();QTest::mousePress(&view,Qt::LeftButton,Qt::NoModifier,p);QTest::qWait(620);QTest::mouseRelease(&view,Qt::LeftButton,Qt::NoModifier,p);waitGraph();QTest::qWait(100);}
        check("graph_blank_hold_opens_search_and_draft",graphSurface&&graphView->property("paletteOpen").toBool()&&graphBridge.snapshot()["draft"].toMap()["active"].toBool());
        clickItem("graphPaletteSearch",.5,.5);for(const auto ch:QString("num"))QTest::keyClick(&view,static_cast<Qt::Key>(ch.toUpper().unicode()));QTest::qWait(80);
        auto *paletteList=findVisual(view.contentItem(),"graphPaletteList");
        check("graph_palette_search_alias",paletteList&&paletteList->property("count").toInt()==1);
        capture("49_graph_hold_search",1280,800,5);
        check("graph_hold_search_create",clickItem("graphPalette:Number",.5,.5)&&waitGraph()&&graphBridge.snapshot()["nodes"].toList().size()==8);
        bool atHold=false;for(const auto &node:graphBridge.snapshot()["nodes"].toList())if(node.toMap()["id"]=="draft1")atHold=std::abs(node.toMap()["x"].toDouble()-insertionX)<.001&&std::abs(node.toMap()["y"].toDouble()-insertionY)<.001;
        check("graph_new_node_at_world_hold_point",atHold&&std::abs(graphView->property("panX").toDouble()-holdPanX)<.001&&std::abs(graphView->property("panY").toDouble()-holdPanY)<.001&&graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft);
        check("graph_hold_cancel_keeps_execution",clickItem("graphDiscard",.5,.5)&&waitGraph()&&graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft);
        check("graph_property_draft_setup",graphBridge.action("draft.begin")&&waitGraph()&&graphBridge.addNode("Color")&&waitGraph());
        graphView->setProperty("selectedNode","draft1");QTest::qWait(80);
        check("graph_color_inspector_UI",clickItem("graphProperties",.5,.5));
        auto *redField=findVisual(view.contentItem(),"property:draft1:rgba.0:field");
        bool redEdited=clickItem("property:draft1:rgba.0:field",.5,.5);
        if(redField)redField->setProperty("text","0.25");QTest::keyClick(&view,Qt::Key_Return);waitGraph();
        double actualRed=-1;for(const auto &node:graphBridge.snapshot()["nodes"].toList())if(node.toMap()["id"]=="draft1")actualRed=node.toMap()["params"].toMap()["rgba"].toList()[0].toDouble();
        check("graph_color_field_changes_draft_only",redEdited&&std::abs(actualRed-.25)<.00001&&graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft);
        check("graph_color_range_reject_atomic",graphBridge.setNodeProperty("draft1","rgba.0",2.0)&&waitGraph()&&graphBridge.reason()=="GRAPH_PROPERTY_RANGE");
        capture("50_graph_color_parameters",1280,800,5);
        clickItem("graphInspectorClose",.5,.5);graphBridge.action("draft.cancel");waitGraph();
        check("graph_curve_inspector_setup",graphBridge.action("draft.begin")&&waitGraph()&&graphBridge.addNode("Curve")&&waitGraph());
        graphView->setProperty("selectedNode","draft1");QTest::qWait(80);clickItem("graphProperties",.5,.5);
        check("graph_curve_add_key_UI",clickItem("curveKeyAdd",.5,.5)&&waitGraph()&&graphBridge.reason()=="DRAFT_UPDATED_NOT_APPLIED");
        int keyCount=0;for(const auto &node:graphBridge.snapshot()["nodes"].toList())if(node.toMap()["id"]=="draft1")keyCount=node.toMap()["params"].toMap()["x"].toList().size();
        check("graph_curve_three_keys",keyCount==3);
        check("graph_curve_select_key_UI",clickItem("curveKeyNext",.5,.5));
        capture("51_graph_curve_parameters",1280,800,5);
        check("graph_curve_remove_middle_UI",clickItem("curveKeyRemove",.5,.5)&&waitGraph()&&graphBridge.reason()=="DRAFT_UPDATED_NOT_APPLIED");
        check("graph_curve_endpoint_protected",graphBridge.setNodeProperty("draft1","x.0",.1)&&waitGraph()&&graphBridge.reason()=="CURVE_ENDPOINT_TIME_READONLY");
        clickItem("graphInspectorClose",.5,.5);graphBridge.action("draft.cancel");waitGraph();
        check("graph_property_cancel_keeps_execution",graphBridge.snapshot()["compiled_sha256"]==acceptedBeforeDraft);
        // Common Editor shell. Actions route to existing owners, never UI history.
        check("shell_document_scene_switch",clickItem("documentScene",.5,.5)&&!root->property("graphMode").toBool());
        const auto shellBefore=graphBridge.snapshot();
        check("shell_edit_menu_open",clickItem("editorMenu:edit",.5,.5));
        auto *unavailableUndo=findVisual(view.contentItem(),"editorCommand:edit.undo");
        check("shell_undo_without_document_disabled",unavailableUndo&&!unavailableUndo->isEnabled());
        capture("52_editor_common_menus",1280,800,5);
        QTest::keyClick(&view,Qt::Key_Escape);QTest::qWait(50);
        check("shell_menu_no_document_mutation",graphBridge.snapshot()==shellBefore);
        check("shell_document_graph_return",clickItem("documentGraph",.5,.5)&&root->property("graphMode").toBool());
        check("shell_prepare_owner_change",graphBridge.number("amount",.91)&&waitGraph());
        const auto changedShellHash=graphBridge.snapshot()["compiled_sha256"];
        check("shell_common_undo_existing_owner",clickItem("editorMenu:edit",.5,.5)&&clickItem("editorCommand:edit.undo",.5,.5)&&waitGraph()&&graphBridge.snapshot()["compiled_sha256"]!=changedShellHash);
        check("shell_common_redo_existing_owner",clickItem("editorMenu:edit",.5,.5)&&clickItem("editorCommand:edit.redo",.5,.5)&&waitGraph()&&graphBridge.snapshot()["compiled_sha256"]==changedShellHash);
        check("shell_common_save_existing_owner",clickItem("editorMenu:file",.5,.5)&&clickItem("editorCommand:file.save",.5,.5)&&waitGraph()&&graphBridge.reason()=="OWNER_ACCEPTED");
        check("shell_close_draft_setup",graphBridge.action("draft.begin")&&waitGraph());
        auto preservedDraft=graphBridge.snapshot();
        check("shell_close_tab_retains_owner_draft",clickItem("documentGraphClose",.5,.5)&&!root->property("graphDocumentOpen").toBool()&&graphBridge.snapshot()==preservedDraft);
        check("shell_reopen_tab_from_window",clickItem("editorMenu:window",.5,.5)&&clickItem("editorCommand:window.graph",.5,.5)&&root->property("graphMode").toBool()&&root->property("graphDocumentOpen").toBool()&&graphBridge.snapshot()==preservedDraft);
        check("shell_file_menu_open",clickItem("editorMenu:file",.5,.5));
        auto *saveDraft=findVisual(view.contentItem(),"editorCommand:file.save");
        auto *newProject=findVisual(view.contentItem(),"editorCommand:file.new");
        check("shell_draft_save_and_unbound_project_disabled",saveDraft&&!saveDraft->isEnabled()&&newProject&&!newProject->isEnabled());
        capture("53_editor_file_availability",1280,800,5);
        QTest::keyClick(&view,Qt::Key_Escape);QTest::qWait(50);
        graphBridge.action("draft.cancel");waitGraph();
        check("shell_window_assets",clickItem("editorMenu:window",.5,.5)&&clickItem("editorCommand:window.assets",.5,.5)&&workspace.activePanel()==5&&!root->property("graphMode").toBool());
        view.resize(480,1040);QTest::qWait(150);
        check("shell_phone_menu_categories",clickItem("editorMenu",.5,.5)&&clickItem("editorCategories:edit",.5,.5));
        capture("54_editor_phone_menu",480,1040,5);
        QTest::keyClick(&view,Qt::Key_Escape);QTest::qWait(50);
        check("shell_phone_menu_close",clickItem("editorMenu",.5,.5));
        QTest::keyClick(&view,Qt::Key_Escape);QTest::qWait(50);
        view.resize(1280,800);QTest::qWait(150);
        check("shell_window_focus",clickItem("editorMenu:view",.5,.5)&&clickItem("editorCommand:view.focus",.5,.5)&&root->property("focusMode").toBool());
        check("shell_focus_restore",clickItem("focusRestore",.5,.5)&&!root->property("focusMode").toBool());
        int svgCount=0,svgNotReady=0;
        countSvg(root,svgCount,svgNotReady);
        check("svg_pack_loaded",svgCount>=12&&svgNotReady==0);
        check("viewport_has_no_fake_render",!findVisual(root,"referenceIllustration")&&findVisual(root,"emptyViewportNotice"));
        check("qml_no_warnings",qmlWarnings.isEmpty());
        QJsonArray warnings;for(const auto &s:qmlWarnings) warnings.append(s);
        int failed=0;for(const auto &c:checks) if(!c.toObject()["pass"].toBool()) ++failed;
        QJsonObject receipt{{"owner","SOLUM_UI_QT_PROBE"},{"mode","PROBE"},{"qt",qVersion()},
            {"backend","offscreen/software"},{"production_connected",false},{"android_lifecycle","UNAVAILABLE"},
            {"ui_revision","V15_COMMON_EDITOR_SHELL"},{"viewport_source","EMPTY_NOT_CONNECTED_TO_FILAMENT"},
            {"property_schema",QJsonArray::fromVariantList(model.propertySchema())},
            {"number_drag_near_delta",nearDelta},{"number_drag_far_delta",farDelta},
            {"font_family",app.font().family()},
            {"svg_icons",svgCount},{"svg_not_ready",svgNotReady},
            {"filament_interop","UNAVAILABLE"},{"device_performance","UNAVAILABLE"},
            {"checks",checks},{"failed",failed},{"captures",captures},{"qml_warnings",warnings}};
        QSaveFile f(out+"/receipt.json");if(!f.open(QIODevice::WriteOnly)) return 5;
        f.write(QJsonDocument(receipt).toJson());if(!f.commit()) return 5;
        return failed?4:0;
    }
    return app.exec();
}
