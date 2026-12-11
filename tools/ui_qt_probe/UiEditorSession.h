#pragma once
#include <QObject>
#include <QVariantMap>
#include <QJsonDocument>
#include <QJsonObject>
#include <QFile>
#include <QSaveFile>
#include <QTimer>
#include <QSet>
#include <QStringList>
#include <cmath>

// Presentation only. Never stores engine values, document dirty or a second history.
// Outlives embedded QML views; atomic disk checkpoint covers Activity recreation.
class UiEditorSession final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantMap state READ state NOTIFY changed)
    Q_PROPERTY(QString reason READ reason NOTIFY changed)
public:
    explicit UiEditorSession(QString path,QObject* parent=nullptr):QObject(parent),m_path(std::move(path)) {
        m_timer.setSingleShot(true);m_timer.setInterval(180);
        connect(&m_timer,&QTimer::timeout,this,[this]{flush();});
        QFile file(m_path);
        if(file.exists()){
            if(!file.open(QIODevice::ReadOnly)||file.size()>32768){m_reason="UI_SESSION_READ_BUDGET";return;}
            const auto doc=QJsonDocument::fromJson(file.readAll());
            const auto object=doc.object();auto view=object.value("view").toObject().toVariantMap();
            if(object.value("schema").toInt()!=1||!valid(view)){m_reason="UI_SESSION_INVALID";return;}
            m_state=view;
        }
    }
    ~UiEditorSession() override {flush();}
    QVariantMap state()const{return m_state;}
    QString reason()const{return m_reason;}
    Q_INVOKABLE bool update(QVariantMap next){
        if(!valid(next)){m_reason="UI_SESSION_INVALID";emit changed();return false;}
        if(next==m_state)return true;
        m_state=std::move(next);m_pending=true;m_reason.clear();m_timer.start();emit changed();return true;
    }
    Q_INVOKABLE bool flush(){
        m_timer.stop();if(!m_pending)return true;
        const auto bytes=QJsonDocument(QJsonObject{{"schema",1},{"view",QJsonObject::fromVariantMap(m_state)}}).toJson(QJsonDocument::Compact);
        QSaveFile file(m_path);
        if(bytes.size()>32768||!file.open(QIODevice::WriteOnly)||file.write(bytes)!=bytes.size()||!file.commit()){
            m_reason="UI_SESSION_CHECKPOINT_FAILED";emit changed();return false;
        }
        m_pending=false;return true;
    }
signals:
    void changed();
private:
    static bool valid(const QVariantMap& state){
        const QSet<QString> strings{"page","sceneDock","graphDock","query","objectQuery","assetType","activeFunction","selectedNode","activeDocRef","worldGroup"};
        const QSet<QString> numbers{"panelPortrait","panelLandscape","panX","panY","zoom"};
        const QSet<QString> flags{"filesMode","showFolderTree","workspaceFocus","hudVisible","mapsMode"};
        if(state.size()>32||QJsonDocument(QJsonObject::fromVariantMap(state)).toJson(QJsonDocument::Compact).size()>32000)return false;
        for(auto it=state.cbegin();it!=state.cend();++it){
            if(it.key()=="openFunctions"||it.key()=="openDocuments"){if(it.value().metaType().id()!=QMetaType::QVariantList&&it.value().metaType().id()!=QMetaType::QStringList)return false;auto rows=it.value().toList();if(rows.size()>(it.key()=="openFunctions"?16:8))return false;for(const auto& row:rows)if(row.metaType().id()!=QMetaType::QString||row.toString().size()>256)return false;}
            else if(it.key()=="documentViews"){
                if(it.value().metaType().id()!=QMetaType::QVariantMap)return false;auto views=it.value().toMap();if(views.size()>8)return false;
                for(auto view=views.cbegin();view!=views.cend();++view){if(view.key().size()>256||view.value().metaType().id()!=QMetaType::QVariantMap)return false;auto row=view.value().toMap();if(row.size()>8)return false;
                    for(auto field=row.cbegin();field!=row.cend();++field){if(field.key()=="activeFunction"||field.key()=="selectedNode"){if(field.value().metaType().id()!=QMetaType::QString||field.value().toString().size()>128)return false;}
                        else if(field.key()=="openFunctions"){
                            if(field.value().metaType().id()!=QMetaType::QVariantList&&field.value().metaType().id()!=QMetaType::QStringList)return false;
                            const auto tabs=field.value().toList();if(tabs.size()>16)return false;
                            for(const auto& tab:tabs)if(tab.metaType().id()!=QMetaType::QString||tab.toString().size()>128)return false;
                        }
                        else if(field.key()=="cameras"){
                            if(field.value().metaType().id()!=QMetaType::QVariantMap)return false;
                            const auto cameras=field.value().toMap();if(cameras.size()>16)return false;
                            for(auto camera=cameras.cbegin();camera!=cameras.cend();++camera){
                                if(!camera.key().startsWith(view.key()+"::")||camera.key().size()>512||camera.value().metaType().id()!=QMetaType::QVariantList)return false;
                                auto xyz=camera.value().toList();if(xyz.size()!=3)return false;
                                for(int i=0;i<3;++i){bool ok=false;double value=xyz[i].toDouble(&ok);if(!ok||!std::isfinite(value)||std::abs(value)>1000000||(i==0&&(value<.1||value>4)))return false;}
                            }
                        }
                        else if(field.key()=="zoom"||field.key()=="panX"||field.key()=="panY"){bool ok=false;double value=field.value().toDouble(&ok);if(!ok||!std::isfinite(value)||std::abs(value)>1000000||(field.key()=="zoom"&&(value<.1||value>4)))return false;}
                        else return false;
                    }
                }
            }
            else if(strings.contains(it.key())){if(it.value().metaType().id()!=QMetaType::QString||it.value().toString().size()>256)return false;}
            else if(numbers.contains(it.key())){bool ok=false;double v=it.value().toDouble(&ok);if(!ok||!std::isfinite(v)||std::abs(v)>1000000)return false;
                if(it.key()=="zoom"&&(v<.1||v>4))return false;
                if(it.key().startsWith("panel")&&(v<.1||v>.95))return false;}
            else if(flags.contains(it.key())){if(it.value().metaType().id()!=QMetaType::Bool)return false;}
            else return false;
        }
        return !state.contains("page")||QStringList{"scene","graph","settings"}.contains(state.value("page").toString());
    }
    QString m_path,m_reason;QVariantMap m_state;QTimer m_timer;bool m_pending=false;
};
