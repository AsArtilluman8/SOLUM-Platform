#pragma once
// UI preferences only. Never owns scene/material/simulation state.
#include <QObject>
#include <QVariantMap>
#include <QVariantList>
#include <QJsonDocument>
#include <QJsonObject>
#include <QSaveFile>
#include <QFile>
#include <QRegularExpression>
#include <QColor>
#include <QCache>
#include <QStringList>
#include <cmath>
#include <algorithm>

class UiPreferences final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantMap values READ values NOTIFY changed)
    Q_PROPERTY(QVariantList schema READ schema CONSTANT)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    Q_PROPERTY(QString reason READ reason NOTIFY changed)
    Q_PROPERTY(qulonglong styleRevision READ styleRevision NOTIFY changed)
    Q_PROPERTY(QVariantMap styles READ styles NOTIFY changed)
public:
    explicit UiPreferences(QString path,QObject *parent=nullptr):QObject(parent),m_path(std::move(path)),m_values(defaults()) {}
    QVariantMap values() const { return m_values; }
    QString message() const { return m_message; }
    QString reason() const { return m_reason; }
    qulonglong styleRevision() const { return m_styleRevision; }
    QVariantMap styles() const { return {{"components",m_components},{"elements",m_elements}}; }
    Q_INVOKABLE QString licenses() const {
        QString result;
        for(const auto& path:QStringList{":/qt/qml/Solum/EditorProbe/assets/fonts/OFL.txt",":/qt/qml/Solum/EditorProbe/assets/fonts/EXO2-OFL.txt",":/qt/qml/Solum/EditorProbe/assets/icons/LICENSE.txt"}){
            QFile file(path);if(!file.open(QIODevice::ReadOnly)||file.size()>16384)return {};
            result+=QString::fromUtf8(file.readAll())+"\n\n";
        }return result;
    }
    // Cold UI styling over the existing SVG decoder, without GPU color overlays.
    Q_INVOKABLE QString iconSource(QString name,QColor ink) {
        if(!QRegularExpression("^[a-z0-9-]{1,64}$").match(name).hasMatch()||!ink.isValid())return {};
        const QString key=name+":"+ink.name(QColor::HexArgb);
        if(auto hit=m_iconSources.object(key))return *hit;
        QFile file(":/qt/qml/Solum/EditorProbe/assets/icons/original/"+name+".svg");
        if(!file.open(QIODevice::ReadOnly)||file.size()>32768)return {};
        auto svg=file.readAll();if(!svg.startsWith("<svg"))return {};
        const auto fill=ink.name(QColor::HexRgb).toUtf8();
        if(svg.contains("currentColor"))svg.replace("currentColor",fill);
        else {if(svg.left(svg.indexOf('>')).contains(" fill="))return {};svg.replace("<svg ",QByteArray("<svg fill=\"")+fill+"\" ");}
        if(ink.alphaF()<1)svg.replace("<svg ",QByteArray("<svg opacity=\"")+QByteArray::number(ink.alphaF(),'f',4)+"\" ");
        const QString uri="data:image/svg+xml;base64,"+QString::fromLatin1(svg.toBase64());
        m_iconSources.insert(key,new QString(uri));return uri;
    }
    Q_INVOKABLE QVariantMap resolveStyle(const QString &component,const QString &element) {
        auto next=m_values;
        for(const auto &patch:{m_components.value(component).toMap(),m_elements.value(element).toMap()})
            for(auto it=patch.cbegin();it!=patch.cend();++it)next[it.key()]=it.value();
        QVariantMap normalized;
        if(!validate(next,normalized,false)) {
            auto fallback=m_values;fallback["styleReason"]="STYLE_COMBINATION_INVALID_KEEP_GLOBAL";return fallback;
        }
        return normalized;
    }
    Q_INVOKABLE bool setStyle(const QString &scope,const QString &key,const QString &token,const QVariant &value) {
        if((scope!="component"&&scope!="element")||!styleKey(key))return refuse("STYLE_SCOPE_OR_ID");
        if(!m_values.contains(token))return refuse("PREFERENCE_ID_UNKNOWN");
        auto trial=m_values;trial[token]=value;QVariantMap normalized;
        if(!validate(trial,normalized))return false;
        auto &table=scope=="component"?m_components:m_elements;
        if(!table.contains(key)&&table.size()>=(scope=="component"?64:256))return refuse("STYLE_ENTRY_BUDGET");
        auto patch=table.value(key).toMap();
        if(patch.contains(token)&&patch[token]==normalized[token])return true;
        patch[token]=normalized[token];table[key]=patch;touch();return true;
    }
    Q_INVOKABLE bool clearStyle(const QString &scope,const QString &key,const QString &token) {
        if((scope!="component"&&scope!="element")||!styleKey(key))return refuse("STYLE_SCOPE_OR_ID");
        if(!m_values.contains(token))return refuse("PREFERENCE_ID_UNKNOWN");
        auto &table=scope=="component"?m_components:m_elements;
        auto patch=table.value(key).toMap();if(!patch.remove(token))return true;
        if(patch.isEmpty())table.remove(key);else table[key]=patch;
        touch();return true;
    }
    QVariantList schema() const {
        static const QVariantList list{
            number("fontSize","Размер текста",13,12,20,1,false,"px"),
            number("radius","Скругление",4,0,20,1,false,"px"),
            color("accent","Акцент","#c5c4b7",false),
            QVariantMap{{"id","folderStyle"},{"label","Стиль папок"},{"type","enum"},{"default","framed"},{"advanced",false},
                {"choices",QVariantList{QVariantMap{{"id","framed"},{"label","Графитовая рамка"}},QVariantMap{{"id","faceted"},{"label","Гранёная поверхность"}},QVariantMap{{"id","layered"},{"label","Слоистый корпус"}}}}},
            QVariantMap{{"id","reducedMotion"},{"label","Уменьшить анимацию"},{"type","bool"},{"default",false},{"advanced",false}},
            number("fontWeight","Жирность текста",400,400,700,100,true,""),
            number("borderWidth","Толщина рамок",1,0,3,0.5,true,"px"),
            number("controlHeight","Высота контролов",34,32,64,2,false,"px"),
            number("spacing","Отступы",8,4,20,1,true,"px"),
            number("iconSize","Размер иконок",18,16,28,1,true,"px"),
            number("motionDuration","Длительность переходов",120,0,300,10,true,"мс"),
            color("bg","Фон приложения","#101416",true),
            color("surface","Поверхность панелей","#1b2124",true),
            color("field","Фон полей","#101719",true),
            color("text","Основной текст","#e9e9e2",true),
            color("muted","Вторичный текст","#b9c0bf",true),
            color("selection","Выделение","#303a3d",true)
        };
        return list;
    }
    Q_INVOKABLE bool setValue(const QString &id,const QVariant &value) {
        auto next=m_values;
        if(!next.contains(id)) return refuse("PREFERENCE_ID_UNKNOWN");
        next[id]=value;
        QVariantMap normalized;
        if(!validate(next,normalized)) return false;
        if(normalized==m_values) return true;
        m_values=normalized;touch();return true;
    }
    Q_INVOKABLE void reset() { m_values=defaults();m_components.clear();m_elements.clear();++m_styleRevision;m_reason.clear();m_message="Оформление по умолчанию";emit changed(); }
    Q_INVOKABLE bool save() {
        QSaveFile file(m_path);
        if(!file.open(QIODevice::WriteOnly)) return refuse("PREFERENCES_SAVE_OPEN");
        const auto bytes=QJsonDocument(QJsonObject{{"schema",4},{"owner","SOLUM_UI_PREFERENCES"},
            {"values",QJsonObject::fromVariantMap(m_values)},
            {"components",QJsonObject::fromVariantMap(m_components)},
            {"elements",QJsonObject::fromVariantMap(m_elements)}}).toJson();
        if(bytes.size()>262144)return refuse("PREFERENCES_BYTE_BUDGET");
        if(file.write(bytes)!=bytes.size()||!file.commit()) return refuse("PREFERENCES_SAVE_COMMIT");
        m_message="Настройки сохранены";emit changed();return true;
    }
    Q_INVOKABLE bool load() {
        QFile file(m_path);
        if(!file.open(QIODevice::ReadOnly)||file.size()>262144) return refuse("PREFERENCES_LOAD_UNAVAILABLE");
        QJsonParseError error;auto doc=QJsonDocument::fromJson(file.readAll(),&error);auto o=doc.object();
        const auto version=o.value("schema").toInt();
        if(error.error!=QJsonParseError::NoError||(version!=1&&version!=2&&version!=3&&version!=4)||o.value("owner")!="SOLUM_UI_PREFERENCES"||!o.value("values").isObject()) return refuse("PREFERENCES_DOCUMENT_INVALID");
        auto values=o.value("values").toObject().toVariantMap();
        // Presentation-only field: preserve old styles and colors verbatim.
        if(version<4&&!values.contains("folderStyle"))values["folderStyle"]="framed";
        // Upgrade the complete untouched prototype palette, never individual user colors.
        const QVariantMap legacy{{"accent","#929eff"},{"bg","#101319"},{"surface","#191e27"},
            {"field","#141923"},{"text","#e5ebf5"},{"muted","#b2bdce"},{"selection","#303652"}};
        bool untouched=version<3;
        for(auto it=legacy.cbegin();it!=legacy.cend();++it)untouched=untouched&&values.value(it.key())==it.value();
        if(untouched)for(auto it=legacy.cbegin();it!=legacy.cend();++it)values[it.key()]=defaults().value(it.key());
        QVariantMap normalized;
        if(!validate(values,normalized)) return false;
        QVariantMap components,elements;
        if(version>=2&&(!readStyles(o.value("components"),normalized,64,components)
            ||!readStyles(o.value("elements"),normalized,256,elements)))return false;
        m_values=normalized;m_components=components;m_elements=elements;++m_styleRevision;
        m_reason.clear();m_message="Настройки восстановлены";emit changed();return true;
    }
signals:
    void changed();
private:
    static bool styleKey(const QString &key) {
        static const QRegularExpression pattern("^[A-Za-z0-9_][A-Za-z0-9_.:/-]{0,127}$");
        return pattern.match(key).hasMatch();
    }
    void touch() { ++m_styleRevision;m_reason.clear();m_message="Есть несохранённые изменения";emit changed(); }
    bool readStyles(const QJsonValue &value,const QVariantMap &base,int budget,QVariantMap &out) {
        if(!value.isObject()||value.toObject().size()>budget)return refuse("STYLE_ENTRY_BUDGET");
        const auto object=value.toObject();
        for(auto it=object.begin();it!=object.end();++it) {
            if(!styleKey(it.key())||!it.value().isObject())return refuse("STYLE_SCOPE_OR_ID");
            const auto patch=it.value().toObject().toVariantMap();auto trial=base;
            for(auto p=patch.cbegin();p!=patch.cend();++p) {
                if(!base.contains(p.key()))return refuse("PREFERENCE_ID_UNKNOWN");trial[p.key()]=p.value();
            }
            QVariantMap normalized;if(!validate(trial,normalized))return false;
            QVariantMap canonical;for(auto p=patch.cbegin();p!=patch.cend();++p)canonical[p.key()]=normalized[p.key()];
            if(!canonical.isEmpty())out[it.key()]=canonical;
        }
        return true;
    }
    static QVariantMap number(QString id,QString label,double v,double low,double high,double step,bool advanced,QString unit) {
        return {{"id",id},{"label",label},{"type","number"},{"default",v},{"min",low},{"max",high},{"step",step},{"advanced",advanced},{"unit",unit}};
    }
    static QVariantMap color(QString id,QString label,QString value,bool advanced) {
        return {{"id",id},{"label",label},{"type","color"},{"default",value},{"advanced",advanced},{"alphaAllowed",false}};
    }
    QVariantMap defaults() const {
        QVariantMap result;for(const auto &item:schema()) { auto d=item.toMap();result[d["id"].toString()]=d["default"]; }return result;
    }
    static double luminance(QColor c) {
        auto linear=[](double x){return x<=0.04045?x/12.92:std::pow((x+0.055)/1.055,2.4);};
        return .2126*linear(c.redF())+.7152*linear(c.greenF())+.0722*linear(c.blueF());
    }
    static double contrast(QColor a,QColor b) {
        double x=luminance(a),y=luminance(b);return (std::max(x,y)+.05)/(std::min(x,y)+.05);
    }
    bool validate(const QVariantMap &next,QVariantMap &out,bool report=true) {
        auto fail=[&](QString reason){return report?refuse(reason):false;};
        if(next.size()!=schema().size()) return fail("PREFERENCES_SCHEMA_KEYS");
        for(const auto &item:schema()) {
            const auto d=item.toMap();const QString id=d["id"].toString(),type=d["type"].toString();
            if(!next.contains(id)) return fail("PREFERENCES_SCHEMA_KEYS");
            const auto v=next[id];
            if(type=="number") {
                const auto tid=v.typeId();
                if(tid!=QMetaType::Double&&tid!=QMetaType::Int&&tid!=QMetaType::LongLong&&tid!=QMetaType::UInt) return fail("PREFERENCE_NUMBER_TYPE");
                const double n=v.toDouble(),low=d["min"].toDouble(),high=d["max"].toDouble(),step=d["step"].toDouble();
                if(!std::isfinite(n)||n<low||n>high||std::abs((n-low)/step-std::round((n-low)/step))>1e-6) return fail("PREFERENCE_NUMBER_RANGE_STEP");
                out[id]=n;
            } else if(type=="bool") {
                if(v.typeId()!=QMetaType::Bool) return fail("PREFERENCE_BOOL_TYPE");out[id]=v;
            } else if(type=="enum") {
                bool found=false;
                for(const auto& choice:d["choices"].toList())if(choice.toMap()["id"]==v)found=true;
                if(v.typeId()!=QMetaType::QString||!found)return fail("PREFERENCE_ENUM_VALUE");
                out[id]=v;
            } else {
                const QString s=v.toString();static const QRegularExpression hex("^#[0-9A-Fa-f]{6}$");
                if(v.typeId()!=QMetaType::QString||!hex.match(s).hasMatch()) return fail("PREFERENCE_COLOR_HEX");out[id]=s.toLower();
            }
        }
        for(const QString &bg: {QString("bg"),QString("surface"),QString("field")})
            if(contrast(QColor(out["text"].toString()),QColor(out[bg].toString()))<4.5) return fail("PREFERENCE_TEXT_CONTRAST_LOW");
        if(contrast(QColor(out["muted"].toString()),QColor(out["surface"].toString()))<4.5||contrast(QColor(out["accent"].toString()),QColor(out["selection"].toString()))<4.5) return fail("PREFERENCE_TEXT_CONTRAST_LOW");
        return true;
    }
    bool refuse(QString reason) {
        m_reason=reason;
        if(reason=="PREFERENCE_TEXT_CONTRAST_LOW") m_message="Текст станет нечитабельным. Выберите другой цвет.";
        else if(reason.startsWith("PREFERENCE_NUMBER")) m_message="Проверьте диапазон и шаг числового значения.";
        else if(reason=="PREFERENCE_COLOR_HEX") m_message="Введите цвет в формате #RRGGBB.";
        else if(reason.startsWith("PREFERENCES_SAVE")) m_message="Не удалось сохранить оформление. Проверьте доступ к папке.";
        else if(reason.startsWith("PREFERENCES_LOAD")||reason.startsWith("PREFERENCES_DOCUMENT")) m_message="Настройки не загружены. Текущее оформление сохранено.";
        else { m_message="Настройка не применена. Проверьте значение."; }
        emit changed();
        return false;
    }
    QString m_path;
    QVariantMap m_values;
    QVariantMap m_components,m_elements;
    qulonglong m_styleRevision=0;
    QString m_message;
    QString m_reason;
    QCache<QString,QString> m_iconSources{128};
};
