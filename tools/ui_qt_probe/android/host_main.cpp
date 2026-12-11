#include <QGuiApplication>
#include <QDir>
#include <QStandardPaths>
#include <QQmlEngine>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QDebug>
#include <QFontDatabase>
#include "UiPreferences.h"
#include "UiFileBrowser.h"
#include "UiGameplayDocument.h"
#include "UiEditorSession.h"
#include "UiGameplayWorkspace.h"
#include "UiProjectSession.h"
#ifdef Q_OS_ANDROID
#include <QtCore/qcoreapplication_platform.h>
#include <QJniObject>
#endif

// QtQuickView supplies the QML view. Do not create another QQmlApplicationEngine/window.
// No Filament Engine, scene, simulation, authoring VM or JNI-per-node loop here.
int main(int argc, char** argv) {
    qInfo("SOLUM_QT_NATIVE_STAGE MAIN_ENTER");
    QQuickStyle::setStyle("Basic");
    // Embedded editor panels surround the existing Filament SurfaceView.
    // Request alpha before Qt creates its window; no second scene/renderer.
    QQuickWindow::setDefaultAlphaBuffer(true);
    QGuiApplication app(argc, argv);
    qInfo("SOLUM_QT_NATIVE_STAGE APPLICATION_CONSTRUCTED");
    const int fontId=QFontDatabase::addApplicationFont(":/qt/qml/Solum/EditorProbe/assets/fonts/Onest.ttf");
    const auto fontFamilies=QFontDatabase::applicationFontFamilies(fontId);
    if(fontId>=0&&!fontFamilies.isEmpty()){
        QFont uiFont=app.font();uiFont.setFamily(fontFamilies.front());app.setFont(uiFont);
    }else qWarning("OWNER=QT_UI_FONT REASON_CODE=BUNDLED_FONT_UNAVAILABLE INPUT_STATE=QRC_ONEST EXPECTED=ONEST ACTUAL=LOAD_REJECTED ACTION_TAKEN=KEEP_SYSTEM_FONT");
    const int launcherFont=QFontDatabase::addApplicationFont(":/qt/qml/Solum/EditorProbe/assets/fonts/Exo2.ttf");
    if(launcherFont<0)qWarning("OWNER=QT_LAUNCHER_FONT REASON_CODE=BUNDLED_FONT_UNAVAILABLE INPUT_STATE=QRC_EXO2 EXPECTED=EXO2 ACTUAL=LOAD_REJECTED ACTION_TAKEN=KEEP_ONEST_FALLBACK");
    QObject::connect(&app,&QGuiApplication::applicationStateChanged,&app,[](Qt::ApplicationState state) {
        qInfo("SOLUM_QT_NATIVE_STAGE APPLICATION_STATE %d",int(state));
    });
    QString files;
#ifdef Q_OS_ANDROID
    const QJniObject context=QNativeInterface::QAndroidApplication::context();
    auto directory=context.callObjectMethod("getFilesDir","()Ljava/io/File;");
    if(directory.isValid())files=directory.callObjectMethod("getAbsolutePath","()Ljava/lang/String;").toString();
#else
    files=QStandardPaths::writableLocation(QStandardPaths::AppDataLocation);
#endif
    if(files.isEmpty()||!QDir().mkpath(files+"/solum/ui")||!QDir().mkpath(files+"/solum/user-content")) {
        qCritical("SOLUM_QT_NATIVE_STAGE PRIVATE_STORAGE_UNAVAILABLE");return 1;
    }
    UiPreferences preferences(files+"/solum/ui/preferences.json");
    if(QFileInfo::exists(files+"/solum/ui/preferences.json"))preferences.load();
    UiFileBrowser folders(files+"/solum/user-content",nullptr,files+"/solum/ui/folders.json");
    UiGameplayDocument gameGraph(files+"/solum/user-content/Blueprint.json");
    UiGameplayWorkspace gameDocuments(files+"/solum/user-content",&gameGraph);
    QDir().mkpath(files+"/solum/projects"); // Project storage failure must not crash the engine/editor.
    UiProjectSession projects(files+"/solum/projects",&gameDocuments,nullptr,&folders);
    QObject::connect(&app,&QGuiApplication::applicationStateChanged,&projects,[&](Qt::ApplicationState state){if(state!=Qt::ApplicationActive)projects.cancel("PROJECT_APPLICATION_INACTIVE");});
    UiEditorSession editorSession(files+"/solum/ui/editor_session.json");
    QObject::connect(&app,&QGuiApplication::applicationStateChanged,&editorSession,[&](Qt::ApplicationState state){
        if(state!=Qt::ApplicationActive)editorSession.flush();
    });
    QQmlEngine::setObjectOwnership(&preferences,QQmlEngine::CppOwnership);
    QQmlEngine::setObjectOwnership(&folders,QQmlEngine::CppOwnership);
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"Preferences",&preferences);
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"Folders",&folders);
    QQmlEngine::setObjectOwnership(&gameGraph,QQmlEngine::CppOwnership);
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"GameGraph",&gameGraph);
    QQmlEngine::setObjectOwnership(&gameDocuments,QQmlEngine::CppOwnership);
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"GameDocuments",&gameDocuments);
    QQmlEngine::setObjectOwnership(&projects,QQmlEngine::CppOwnership);
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"Projects",&projects);
    QQmlEngine::setObjectOwnership(&editorSession,QQmlEngine::CppOwnership);
    qmlRegisterSingletonInstance("Solum.NativeUi",1,0,"EditorSession",&editorSession);
    qInfo("SOLUM_QT_NATIVE_STAGE SINGLETONS_READY_ENTER_EVENT_LOOP");
    return app.exec();
}
