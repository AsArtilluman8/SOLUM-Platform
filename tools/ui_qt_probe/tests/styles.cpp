#include "UiPreferences.h"
#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QTemporaryDir>
#include <QTimer>
#include <iostream>
static int checks=0;
static void test(bool value,const char* name) {if(!value)throw std::runtime_error(name);++checks;}
int main(int argc,char** argv) {
    QGuiApplication app(argc,argv);QTemporaryDir dir;UiPreferences prefs(dir.filePath("styles.json"));
    try {
        const auto baselineRadius=prefs.values()["radius"];
        test(prefs.setStyle("component","button","radius",10),"component override");
        test(prefs.resolveStyle("button","save")["radius"]==10,"component resolves");
        test(prefs.resolveStyle("field","save")["radius"]==baselineRadius,"other kind unchanged");
        test(prefs.setStyle("element","save","radius",2),"element override");
        test(prefs.resolveStyle("button","save")["radius"]==2,"element wins");
        test(prefs.resolveStyle("button","open")["radius"]==10,"sibling unchanged");
        auto revision=prefs.styleRevision();
        test(prefs.setStyle("element","save","radius",2)&&revision==prefs.styleRevision(),"equal no-op");
        test(!prefs.setStyle("element","save","radius","bad"),"wrong value rejected");
        test(prefs.resolveStyle("button","save")["radius"]==2,"rejected mutation absent");
        test(!prefs.setStyle("world","save","radius",4),"scope rejected");
        test(!prefs.setStyle("element","bad\nname","radius",4),"id rejected");
        test(!prefs.setStyle("element","save","unknown",4),"token rejected");
        test(!prefs.setStyle("element","save","reducedMotion",1),"strict bool");
        test(prefs.save(),"save v2");prefs.reset();test(prefs.load(),"load v2");
        test(prefs.resolveStyle("button","save")["radius"]==2,"overrides restored");
        test(prefs.clearStyle("element","save","radius"),"clear element");
        test(prefs.resolveStyle("button","save")["radius"]==10,"inherits after clear");
        test(prefs.clearStyle("component","button","radius"),"clear component");
        test(prefs.resolveStyle("button","save")["radius"]==baselineRadius,"global after clear");
        prefs.reset();auto values=prefs.values();
        QFile f(dir.filePath("styles.json"));test(f.open(QIODevice::WriteOnly),"legacy fixture open");
        f.write(QJsonDocument(QJsonObject{{"schema",1},{"owner","SOLUM_UI_PREFERENCES"},
            {"values",QJsonObject::fromVariantMap(values)}}).toJson());f.close();
        test(prefs.load()&&prefs.styles()["elements"].toMap().isEmpty(),"legacy v1 migration");
        test(prefs.setStyle("component","button","text","#aaaaaa"),"valid component color");
        test(prefs.setStyle("element","save","field","#555555"),"individually valid surface");
        test(prefs.resolveStyle("button","save")["styleReason"]=="STYLE_COMBINATION_INVALID_KEEP_GLOBAL",
            "invalid combined contrast safe global fallback");
        prefs.reset();
        std::cout<<"STYLE_CPP_CHECKS="<<checks<<" PASS\n";
    }catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 1;}
    QQmlApplicationEngine engine;engine.rootContext()->setContextProperty("uiPrefs",&prefs);
    engine.load(QUrl::fromLocalFile(QString::fromLocal8Bit(argv[1])));
    if(engine.rootObjects().isEmpty())return 2;
    QTimer::singleShot(10000,&app,[]{QCoreApplication::exit(3);});
    return app.exec();
}
