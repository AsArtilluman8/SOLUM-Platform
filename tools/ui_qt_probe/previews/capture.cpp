#include "UiPreferences.h"
#include <QGuiApplication>
#include <QQuickView>
#include <QQuickItem>
#include <QQmlContext>
#include <QQmlEngine>
#include <QTemporaryDir>
#include <QFontDatabase>
#include <QImage>
#include <QTimer>
#include <QImageReader>
#include <QBuffer>
#include <QPainter>
#include <QMouseEvent>
#include <QKeyEvent>
#include <cstdio>
#include <functional>

// Bounded presentation capture, not a loader/runtime benchmark or engine harness.
int main(int argc,char** argv){
    QGuiApplication app(argc,argv);if(argc!=7)return 2;
    QTemporaryDir prefsDir;UiPreferences preferences(prefsDir.filePath("preview.json"));
    preferences.setValue("accent",QString("#67c9d1"));
    const int font=QFontDatabase::addApplicationFont(":/qt/qml/Solum/EditorProbe/assets/fonts/Onest.ttf");
    if(font<0)return 3;app.setFont(QFont(QFontDatabase::applicationFontFamilies(font).first(),12));
    const int displayFont=QFontDatabase::addApplicationFont(":/qt/qml/Solum/EditorProbe/assets/fonts/Exo2.ttf");
    if(displayFont<0 || !QFontDatabase::applicationFontFamilies(displayFont).contains("Exo 2"))return 3;
    if(QString::fromLocal8Bit(argv[2])=="folders") {
        QImage sheet(1440,1410,QImage::Format_ARGB32_Premultiplied);
        sheet.fill(QColor("#142028"));QPainter painter(&sheet);
        painter.setRenderHint(QPainter::Antialiasing);painter.setRenderHint(QPainter::SmoothPixmapTransform);
        auto label=[&](QRect r,QString text,int size,QColor color){QFont f=app.font();f.setPixelSize(size);painter.setFont(f);painter.setPen(color);painter.drawText(r,Qt::AlignCenter,text);};
        label({0,18,1440,44},QString::fromUtf8("Настоящие SVG · отрисовка Qt"),26,QColor("#d6e3e8"));
        const QStringList styles{"premium","faceted","layered"},titles{QString::fromUtf8("Рамка"),QString::fromUtf8("Грани"),QString::fromUtf8("Слои")},states{"empty","contents","open"};
        auto icon=[&](QString name,QColor color,QSize size){
            auto bytes=QByteArray::fromBase64(preferences.iconSource(name,color).section(',',1).toLatin1());
            if(bytes.isEmpty()||bytes.contains("<image")||bytes.contains("href=")||bytes.contains("<script"))return QImage{};
            QBuffer buffer(&bytes);buffer.open(QIODevice::ReadOnly);QImageReader reader(&buffer,"SVG");reader.setScaledSize(size);return reader.read();
        };
        int checked=0;
        for(int column=0;column<3;++column){
            label({column*480,70,480,36},titles[column],22,QColor("#8ca8b3"));
            for(int row=0;row<3;++row){
                const QString name="folder-"+styles[column]+"-"+states[row];
                const auto image=icon(name,QColor("#247581"),QSize(384,336));
                if(image.isNull()||image.pixelColor(0,0).alpha()!=0)return 10;
                // The delivered standalone SVG must look exactly like the UI's tinted SVG.
                const auto standalone=QImage(":/qt/qml/Solum/EditorProbe/assets/icons/original/"+name+".svg");
                const auto standard=icon(name,QColor("#247581"),QSize(128,112));
                if(standalone.isNull()||standalone!=standard)return 12;
                if(column==0){
                    const auto other=icon(name,QColor("#775991"),QSize(128,112));
                    if(standard.pixelColor(18,60)!=other.pixelColor(18,60)||standard.pixelColor(60,75)==other.pixelColor(60,75))return 11;
                }
                painter.drawImage(QRect(column*480+48,100+row*288,384,336),image);++checked;
                const auto small=icon(name,QColor("#247581"),QSize(64,56));
                if(small.isNull())return 10;
                painter.drawImage(QPoint(column*480+115+row*85,1065),small);++checked;
            }
        }
        label({0,1010,1440,36},QString::fromUtf8("Пустая · с файлами · открытая"),19,QColor("#7895a2"));
        label({0,1161,1440,32},QString::fromUtf8("Одна геометрия — разные цвета"),19,QColor("#7895a2"));
        const QStringList colors{"#247581","#507eab","#7c6299","#a47a39","#9a5965"};
        for(int i=0;i<colors.size();++i){
            const auto image=icon("folder-premium-contents",QColor(colors[i]),QSize(160,140));
            if(image.isNull())return 10;painter.drawImage(QPoint(160+i*235,1200),image);++checked;
        }
        auto normal=[&](QColor color){return icon("folder-premium-contents",color,QSize(128,112));};
        const auto teal=normal(QColor("#247581")),purple=normal(QColor("#775991"));
        if(teal.pixelColor(18,60)!=purple.pixelColor(18,60)||teal.pixelColor(60,75)==purple.pixelColor(60,75))return 11;
        painter.end();if(!sheet.save(QString::fromLocal8Bit(argv[4])))return 8;
        fprintf(stderr,"FOLDER_QT_DECODE_CHECKS=%d STANDALONE_EQUIVALENCE=9 RECOLOR_STATES=3 ALPHA=PASS NO_RASTER\n",checked);return 0;
    }
    QQuickView view;bool warnings=false;
    QObject::connect(view.engine(),&QQmlEngine::warnings,[&](const QList<QQmlError>& list){for(const auto& e:list)fprintf(stderr,"QML_ERROR=%s\n",qPrintable(e.toString()));warnings=true;});
    view.engine()->rootContext()->setContextProperty("uiPrefs",&preferences);
    view.engine()->rootContext()->setContextProperty("previewMode",QString::fromLocal8Bit(argv[2]));
    view.engine()->rootContext()->setContextProperty("previewLogo",QUrl::fromLocalFile(QString::fromLocal8Bit(argv[3])));
    view.engine()->rootContext()->setContextProperty("previewBackdrop",QUrl::fromLocalFile(QString::fromLocal8Bit(argv[6])));
    view.setColor(Qt::transparent);view.setResizeMode(QQuickView::SizeRootObjectToView);
    view.setSource(QUrl::fromLocalFile(QString::fromLocal8Bit(argv[1])));if(view.status()!=QQuickView::Ready)return 4;
    // Native device scale, not a magnified 360px software backing store.
    view.resize(360,640);view.show();const bool video=QString::fromLocal8Bit(argv[2])=="loading";
    const int total=video?348:1;int frame=0;
    // Actual Qt pointer/key delivery, isolated fixtures only; never launches an engine project.
    auto uxChecks=[&]() -> bool {
        auto root=view.rootObject();int checked=0;
        std::function<QQuickItem*(QQuickItem*,const QString&)> visualChild;
        visualChild=[&](QQuickItem* parent,const QString& name)->QQuickItem* {
            if(parent->objectName()==name)return parent;
            for(auto child:parent->childItems())if(auto found=visualChild(child,name))return found;
            return nullptr;
        };
        auto item=[&](const char* name){return visualChild(root,QString::fromLatin1(name));};
        auto expect=[&](bool ok,const char* name){++checked;fprintf(stderr,"UX_%s=%s\n",name,ok?"PASS":"FAIL");return ok;};
        auto settle=[](){QCoreApplication::processEvents(QEventLoop::AllEvents,30);};
        auto click=[&](const char* name){
            auto target=item(name);if(!target||!target->isVisible()||!target->isEnabled())return false;
            const auto p=target->mapToScene(QPointF(target->width()/2,target->height()/2));
            QMouseEvent down(QEvent::MouseButtonPress,p,p,Qt::LeftButton,Qt::LeftButton,Qt::NoModifier);
            QMouseEvent up(QEvent::MouseButtonRelease,p,p,Qt::LeftButton,Qt::NoButton,Qt::NoModifier);
            QCoreApplication::sendEvent(&view,&down);QCoreApplication::sendEvent(&view,&up);settle();return true;
        };
        auto type=[&](const QString& text){
            QKeyEvent select(QEvent::KeyPress,Qt::Key_A,Qt::ControlModifier);QCoreApplication::sendEvent(&view,&select);
            QKeyEvent write(QEvent::KeyPress,Qt::Key_unknown,Qt::NoModifier,text);QCoreApplication::sendEvent(&view,&write);settle();
        };
        if(!expect(root->property("projectStep")=="home","INITIAL_HOME"))return false;
        for(const char* name:{"newProject","recentProject","searchToggle","projectCard0","projectCard1"}){
            auto t=item(name);if(!expect(t&&t->width()>=48&&t->height()>=48,"HOME_TOUCH_48"))return false;
        }
        if(!expect(click("recentProject")&&root->property("lastOpenedProject")==QString::fromUtf8("Моя игра"),"RECENT_SIGNAL"))return false;
        if(!expect(click("projectCard0")&&root->property("lastOpenedProject")==QString::fromUtf8("Прототип"),"CARD_SIGNAL"))return false;
        if(!expect(click("newProject")&&root->property("projectStep")=="create","NEW_SINGLE_WINDOW"))return false;
        if(!expect(click("projectKind1")&&item("createPage")->property("selectedKind").toInt()==1,"SELECT_KIND"))return false;
        if(!expect(click("projectName"),"NAME_FOCUS"))return false;
        type("   ");
        if(!expect(!item("createConfirm")->isEnabled(),"WHITESPACE_REJECTED"))return false;
        type("Invalid/name");
        if(!expect(!item("createConfirm")->isEnabled(),"PATH_CHARS_REJECTED"))return false;
        type(QString::fromUtf8("Новая игра"));
        if(!expect(item("createConfirm")->isEnabled()&&click("createConfirm")&&root->property("lastCreateName")==QString::fromUtf8("Новая игра"),"TYPED_CREATE_SIGNAL_ONLY"))return false;
        if(!expect(click("createBack")&&root->property("projectStep")=="home","BACK_HOME"))return false;
        if(!expect(click("newProject")&&item("projectName")->property("text")==QString::fromUtf8("Новая игра"),"DRAFT_RETAINED"))return false;
        if(!expect(click("createCancel")&&root->property("projectStep")=="home","CANCEL_HOME"))return false;
        if(!expect(click("searchToggle")&&item("projectSearch")->hasActiveFocus(),"SEARCH_FOCUS"))return false;
        type(QString::fromUtf8("Прототип"));
        if(!expect(item("projectCard0")&&!item("projectCard1")&&!item("recentProject")->isVisible(),"FILTER_NOT_PAINTED_LABEL"))return false;
        if(!expect(click("searchToggle")&&item("homePage")->property("query").toString().isEmpty(),"SEARCH_RESET"))return false;
        view.resize(320,640);settle();
        auto newButton=item("newProject");auto grid=item("projectGrid");
        if(!expect(newButton&&newButton->height()>=48&&newButton->mapToScene(QPointF(newButton->width(),0)).x()<=302.1&&grid&&grid->width()==284,"COMPACT_NOT_SCALED_DOWN"))return false;
        if(!expect(click("newProject")&&item("createConfirm")->width()>=180&&item("projectName")->width()==284,"COMPACT_FORM"))return false;
        view.resize(360,640);root->setProperty("projectStep","home");settle();
        fprintf(stderr,"PRESENTATION_UX_CHECKS=%d PASS_FIXTURES_ONLY_NO_ENGINE_WRITE\n",checked);return true;
    };
    std::function<void()> capture;
    capture=[&]{
        if(warnings){app.exit(5);return;}
        if(frame>=total){fprintf(stderr,"PRESENTATION_FRAMES=%d COMPLETE_NOT_RUNTIME\n",frame);app.exit(0);return;}
        view.rootObject()->setProperty("previewTime",video?double(frame)/24.0:8.0);
        QTimer::singleShot(1,&app,[&]{
            const auto image=view.grabWindow().convertToFormat(QImage::Format_RGBA8888);
            if(image.isNull()||image.size()!=QSize(1080,1920)){app.exit(6);return;}
            if(video){const size_t bytes=size_t(image.sizeInBytes());if(fwrite(image.constBits(),1,bytes,stdout)!=bytes){app.exit(7);return;}fflush(stdout);}
            else if(!image.save(QString::fromLocal8Bit(argv[4]))){app.exit(8);return;}
            ++frame;QTimer::singleShot(0,&app,capture);
        });
    };
    QTimer::singleShot(160,&app,[&]{
        if(qEnvironmentVariableIsSet("SOLUM_PRESENTATION_UX_CHECKS")&&!uxChecks()){app.exit(13);return;}
        capture();
    });QTimer::singleShot(90000,&app,[]{QCoreApplication::exit(9);});
    return app.exec();
}
