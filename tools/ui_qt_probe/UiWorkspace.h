#pragma once
#include <QObject>
#include <QVariantList>
#include <QVariantMap>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QSaveFile>
#include <QFile>
#include <QMap>
#include <QSet>
#include <QStringList>
#include <algorithm>
#include <cmath>

// UI layout/session only. Never owns scene selection, renderer resources or Undo.
class UiWorkspace final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantMap values READ values NOTIFY changed)
    Q_PROPERTY(QVariantList schema READ schema NOTIFY limitsChanged)
    Q_PROPERTY(QVariantList tabs READ tabs NOTIFY tabsChanged)
    Q_PROPERTY(QString effectiveDock READ effectiveDock NOTIFY changed)
    Q_PROPERTY(int panelWidth READ panelWidth NOTIFY changed)
    Q_PROPERTY(int panelHeight READ panelHeight NOTIFY changed)
    Q_PROPERTY(bool collapsed READ collapsed NOTIFY changed)
    Q_PROPERTY(bool pinned READ pinned NOTIFY changed)
    Q_PROPERTY(bool open READ open NOTIFY changed)
    Q_PROPERTY(int activePanel READ activePanel NOTIFY changed)
    Q_PROPERTY(QString orientation READ orientation NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
public:
    explicit UiWorkspace(QString path,QObject *parent=nullptr):QObject(parent),m_path(std::move(path)) { resetProfiles(); }
    QString orientation() const { return m_orientation; }
    QString message() const { return m_message; }
    int activePanel() const { return m_active; }
    bool collapsed() const { return profile()["collapsed"].toBool(); }
    bool pinned() const { return profile()["pinned"].toBool(); }
    bool open() const { return profile()["open"].toBool(); }
    QString effectiveDock() const {
        const QString requested=profile()["dock"].toString();
        return requested!="bottom"&&pinned()&&m_width<640 ? "bottom" : requested;
    }
    int panelWidth() const {
        if(collapsed()&&effectiveDock()!="bottom")return m_collapsedExtent;
        return std::clamp(profile()["width"].toInt(),m_minWidth,std::max(m_minWidth,m_width-24-(pinned()?172:0)));
    }
    int panelHeight() const {
        if(collapsed())return m_collapsedExtent;
        return std::clamp(profile()["height"].toInt(),128,std::max(128,m_height-m_top-m_bottom-152));
    }
    QVariantMap values() const {
        auto p=profile();
        p["width"]=std::clamp(profile()["width"].toInt(),m_minWidth,std::max(m_minWidth,m_width-24-(pinned()?172:0)));
        p["height"]=std::clamp(profile()["height"].toInt(),128,std::max(128,m_height-m_top-m_bottom-152));
        return p;
    }
    QVariantList tabs() const {
        QVariantList out;static const QStringList labels{"Свойства","Цвет","Кривые"},icons{"sliders-horizontal","palette","bezier-curve"};
        for(const auto &v:profile()["tabs"].toList()) { int i=v.toInt();out<<QVariantMap{{"panel",i},{"title",labels[i]},{"icon",icons[i]}}; }
        return out;
    }
    QVariantList schema() const {
        QVariantList out;
        out<<QVariantMap{{"id","dock"},{"label","Положение панели"},{"type","enum"},{"choices",QVariantList{QVariantMap{{"id","left"},{"label","Слева"}},QVariantMap{{"id","right"},{"label","Справа"}},QVariantMap{{"id","bottom"},{"label","Снизу"}}}}};
        out<<number("width","Ширина боковой панели",m_minWidth,std::max(m_minWidth,m_width-24-(pinned()?172:0)));
        out<<number("height","Высота нижней панели",128,std::max(128,m_height-m_top-m_bottom-152));
        for(const auto &pair:QList<QPair<QString,QString>>{{"pinned","Закрепить рядом с видом"},{"collapsed","Свернуть панель"},{"open","Показать панель"}})
            out<<QVariantMap{{"id",pair.first},{"label",pair.second},{"type","bool"}};
        return out;
    }
    Q_INVOKABLE void configure(int width,int height,int minWidth=240,int collapsedExtent=56,int top=80,int bottom=78) {
        if(width<240||height<240)return;
        const QString next=width>height ? "landscape" : "portrait";
        if(width==m_width&&height==m_height&&next==m_orientation&&profile()["height"].toInt()>0&&minWidth==m_minWidth&&collapsedExtent==m_collapsedExtent&&top==m_top&&bottom==m_bottom)return;
        bool orientationChanged=next!=m_orientation;
        m_width=width;m_height=height;m_orientation=next;
        m_minWidth=std::clamp(minWidth,240,400);m_collapsedExtent=std::clamp(collapsedExtent,56,80);m_top=std::clamp(top,80,120);m_bottom=std::clamp(bottom,78,120);
        if(profile()["height"].toInt()==0) m_profiles[m_orientation]["height"]=std::max(128,qRound(height*.55));
        emit limitsChanged();if(orientationChanged)emit tabsChanged();emit changed();
    }
    Q_INVOKABLE bool setValue(QString key,QVariant value) {
        if(key=="dock") {
            QString dock=value.toString();
            if(value.typeId()!=QMetaType::QString||(dock!="left"&&dock!="right"&&dock!="bottom"))return fail("Недопустимое положение панели");
        } else if(key=="width"||key=="height") {
            if(value.typeId()!=QMetaType::Double&&value.typeId()!=QMetaType::Int)return fail("Нужен числовой размер");
            double n=value.toDouble();
            int low=key=="width"?m_minWidth:128;
            int high=key=="width"?std::max(m_minWidth,m_width-24-(pinned()?172:0)):std::max(128,m_height-m_top-m_bottom-152);
            if(!std::isfinite(n)||n<low||n>high||std::floor(n)!=n)return fail("Размер не помещается на экране");
            value=int(n);
        } else if(key=="pinned"||key=="collapsed"||key=="open") {
            if(value.typeId()!=QMetaType::Bool)return fail("Нужно логическое значение");
        } else return fail("Неизвестная настройка окна");
        if(profile()[key]==value)return true;
        m_profiles[m_orientation][key]=value;
        m_message=effectiveDock()!=profile()["dock"].toString()?"На узком экране закреплённая панель показана снизу":"Раскладка изменена";
        if(key=="pinned")emit limitsChanged();
        emit changed();return true;
    }
    Q_INVOKABLE bool selectPanel(int panel) {
        if(panel<0||panel>5)return fail("Неизвестная вкладка");
        if(panel==m_active)return true;
        emit beforePanelChange(m_active,panel);m_active=panel;emit changed();return true;
    }
    Q_INVOKABLE bool moveTab(int from,int to) {
        auto order=profile()["tabs"].toList();
        if(from<0||to<0||from>=order.size()||to>=order.size())return false;
        order.move(from,to);m_profiles[m_orientation]["tabs"]=order;emit tabsChanged();emit changed();return true;
    }
    Q_INVOKABLE void resizePanel(double width,double height) {
        if(!std::isfinite(width)||!std::isfinite(height))return;
        if(effectiveDock()=="bottom") setValue("height",double(std::clamp(qRound(height),128,std::max(128,m_height-m_top-m_bottom-152))));
        else setValue("width",double(std::clamp(qRound(width),m_minWidth,std::max(m_minWidth,m_width-24-(pinned()?172:0)))));
    }
    Q_INVOKABLE bool dockAt(double x,double y) {
        if(!std::isfinite(x)||!std::isfinite(y)||x<0||y<0||x>m_width||y>m_height)return false;
        return setValue("dock",x<m_width/3.0 ? "left" : x>m_width*2.0/3.0 ? "right" : "bottom");
    }
    Q_INVOKABLE void storeScroll(int panel,double y) {
        if(panel>=0&&panel<=5&&std::isfinite(y))m_scroll[QString::number(panel)]=std::clamp(y,0.0,100000.0);
    }
    Q_INVOKABLE double scrollFor(int panel) const { return m_scroll.value(QString::number(panel),0).toDouble(); }
    Q_INVOKABLE void resetLayout() { resetProfiles();configure(m_width,m_height,m_minWidth,m_collapsedExtent,m_top,m_bottom);m_message="Раскладка по умолчанию";emit tabsChanged();emit changed(); }
    Q_INVOKABLE bool save() {
        QJsonObject profiles;for(auto it=m_profiles.cbegin();it!=m_profiles.cend();++it)profiles[it.key()]=QJsonObject::fromVariantMap(it.value());
        auto bytes=QJsonDocument(QJsonObject{{"schema",1},{"owner","SOLUM_UI_WORKSPACE"},{"profiles",profiles},{"activePanel",m_active},{"scroll",QJsonObject::fromVariantMap(m_scroll)}}).toJson();
        QSaveFile file(m_path);if(!file.open(QIODevice::WriteOnly)||file.write(bytes)!=bytes.size()||!file.commit())return fail("Не удалось сохранить раскладку");
        m_message="Раскладка сохранена";emit changed();return true;
    }
    Q_INVOKABLE bool load() {
        QFile file(m_path);if(!file.open(QIODevice::ReadOnly)||file.size()>16384)return fail("Раскладка недоступна");
        QJsonParseError error;auto object=QJsonDocument::fromJson(file.readAll(),&error).object();
        if(error.error!=QJsonParseError::NoError||object["schema"].toInt()!=1||object["owner"]!="SOLUM_UI_WORKSPACE"||!object["profiles"].isObject()||!object["scroll"].isObject())return fail("Файл раскладки повреждён");
        QMap<QString,QVariantMap> next;
        for(const QString &orientation:{QString("portrait"),QString("landscape")}) {
            auto p=object["profiles"].toObject()[orientation].toObject();
            QString dock=p["dock"].toString();
            if((dock!="left"&&dock!="right"&&dock!="bottom")||!p["pinned"].isBool()||!p["collapsed"].isBool()||!p["open"].isBool()||!p["width"].isDouble()||!p["height"].isDouble())return fail("Параметры раскладки повреждены");
            double w=p["width"].toDouble(),h=p["height"].toDouble();
            if(!std::isfinite(w)||!std::isfinite(h)||w<240||w>4096||h<0||h>4096||std::floor(w)!=w||std::floor(h)!=h)return fail("Размеры раскладки повреждены");
            const auto order=p["tabs"].toArray();QSet<int> seen;
            for(const auto &id:order) { int n=id.toInt(-1);if(!id.isDouble()||id.toDouble()!=n||n<0||n>2)return fail("Порядок вкладок повреждён");seen.insert(n); }
            if(order.size()!=3||seen.size()!=3)return fail("Порядок вкладок повреждён");
            next[orientation]=p.toVariantMap();
        }
        if(!object["activePanel"].isDouble())return fail("Контекст вкладки повреждён");
        int active=object["activePanel"].toInt(-1);if(active<0||active>5||object["activePanel"].toDouble()!=active)return fail("Контекст вкладки повреждён");
        QVariantMap scroll=object["scroll"].toObject().toVariantMap();
        for(auto it=scroll.cbegin();it!=scroll.cend();++it) {
            bool ok=false;int panel=it.key().toInt(&ok);double y=it.value().toDouble();
            const auto type=it.value().typeId();
            if(!ok||panel<0||panel>5||(type!=QMetaType::Double&&type!=QMetaType::LongLong&&type!=QMetaType::Int)||!std::isfinite(y)||y<0||y>100000)return fail("Прокрутка раскладки повреждена");
        }
        m_profiles=next;m_scroll=scroll;m_active=active;
        m_message="Раскладка восстановлена";emit limitsChanged();emit tabsChanged();emit changed();emit restored();return true;
    }
signals:
    void changed();
    void limitsChanged();
    void tabsChanged();
    void restored();
    void beforePanelChange(int oldPanel,int newPanel);
private:
    QVariantMap profile() const { return m_profiles.value(m_orientation); }
    static QVariantMap number(QString id,QString label,int low,int high) { return {{"id",id},{"label",label},{"type","number"},{"min",low},{"max",high},{"step",1},{"unit","px"}}; }
    void resetProfiles() {
        m_profiles.clear();
        for(const QString &o:{QString("portrait"),QString("landscape")})m_profiles[o]={{"dock",o=="portrait"?"bottom":"left"},{"width",348},{"height",0},{"pinned",true},{"collapsed",false},{"open",true},{"tabs",QVariantList{0,1,2}}};
    }
    bool fail(QString message) { m_message=std::move(message);emit changed();return false; }
    QString m_path,m_orientation="portrait",m_message;
    int m_width=480,m_height=1040,m_active=0;
    int m_minWidth=240,m_collapsedExtent=56,m_top=80,m_bottom=78;
    QMap<QString,QVariantMap> m_profiles;
    QVariantMap m_scroll;
};
