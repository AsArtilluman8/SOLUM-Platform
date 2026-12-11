#pragma once
// Isolated UI fixture only. Never a Scene/Material/engine state owner.
#include <QObject>
#include <QVariantList>
#include <QVariantMap>
#include <QColor>
#include <QPointF>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QSaveFile>
#include <QFile>
#include <QRegularExpression>
#include <QFileInfo>
#include <limits>
#include <algorithm>
#include <cmath>
#include <QJSValue>
#include "UiPropertyDescriptor.h"

class ProbeModel : public QObject {
    Q_OBJECT
    Q_PROPERTY(double intensity READ intensity WRITE setIntensity NOTIFY changed)
    Q_PROPERTY(QColor color READ color WRITE setColor NOTIFY changed)
    Q_PROPERTY(bool numeric READ numeric WRITE setNumeric NOTIFY changed)
    Q_PROPERTY(QVariantList keys READ keys NOTIFY changed)
    Q_PROPERTY(int revision READ revision NOTIFY changed)
    Q_PROPERTY(QString reason READ reason NOTIFY rejected)
    Q_PROPERTY(QVariantList propertySchema READ propertySchema CONSTANT)
public:
    explicit ProbeModel(QString resources=QString(),QObject *parent=nullptr):QObject(parent),m_resources(std::move(resources)) {}
    double intensity() const { return m_intensity; }
    QColor color() const { return m_color; }
    bool numeric() const { return m_numeric; }
    int revision() const { return m_revision; }
    QString reason() const { return m_reason; }
    QVariantList propertySchema() const {
        UiPropertyDescriptor scalar;
        scalar.id="probe.scalar";scalar.label="Значение";scalar.type="number";scalar.valueType="FLOAT";
        scalar.maximum=2;scalar.presentations={"slider","number"};
        UiPropertyDescriptor tint;
        tint.id="probe.tint";tint.label="Цвет";tint.type="color";tint.valueType="UI_COLOR";
        UiPropertyDescriptor enabled;
        enabled.id="probe.enabled";enabled.label="Включено";enabled.type="bool";enabled.valueType="BOOLEAN";enabled.presentations={"switch","check"};
        UiPropertyDescriptor space;
        space.id="probe.space";space.label="Пространство (пример)";space.type="enum";space.valueType="STRING";
        space.choices={QVariantMap{{"id","local"},{"label","Локальное"}},QVariantMap{{"id","world"},{"label","Мировое"}}};
        UiPropertyDescriptor offset;
        offset.id="probe.offset";offset.label="Вектор (пример)";offset.type="vector3";offset.valueType="FLOAT3";offset.minimum=-100;offset.maximum=100;offset.unit="м";
        UiPropertyDescriptor asset;
        asset.id="probe.asset";asset.label="Ресурс (пример)";asset.type="asset";asset.valueType="ASSET_ID";
        asset.choices={QVariantMap{{"id","preview.reference"},{"label","Референс сферы"}},QVariantMap{{"id","preview.icon"},{"label","Иконка палитры"}}};
        UiPropertyDescriptor identity;
        identity.id="probe.identity";identity.label="Владелец примера";identity.type="text";identity.valueType="ENTITY_ID";
        identity.readOnly=true;identity.readOnlyReason="Идентификатор доступен только для чтения";
        return {scalar.map(),tint.map(),enabled.map(),space.map(),offset.map(),asset.map(),identity.map()};
    }
    Q_INVOKABLE QVariant readProperty(const QString &id) const {
        if(id=="probe.scalar") return m_intensity;
        if(id=="probe.tint") return m_color;
        if(id=="probe.enabled") return m_enabled;
        if(id=="probe.space") return m_space;
        if(id=="probe.offset") return m_offset;
        if(id=="probe.asset") return m_asset;
        if(id=="probe.identity") return QStringLiteral("ui-probe-fixture");
        return {};
    }
    Q_INVOKABLE bool writeProperty(const QString &id,QVariant value) {
        if(value.metaType()==QMetaType::fromType<QJSValue>()) value=value.value<QJSValue>().toVariant();
        if(id=="probe.identity") { reject("PROPERTY_READ_ONLY");return false; }
        auto number=[](const QVariant &v) {
            const auto t=v.typeId();return (t==QMetaType::Double||t==QMetaType::Int||t==QMetaType::LongLong)&&std::isfinite(v.toDouble());
        };
        if(id=="probe.scalar") {
            if(!number(value)||value.toDouble()<0||value.toDouble()>2) { reject("PROPERTY_NUMBER_INVALID");return false; }
            setIntensity(value.toDouble());return true;
        }
        if(id=="probe.tint") {
            if(value.typeId()!=QMetaType::QString) { reject("PROPERTY_COLOR_INVALID");return false; }
            return setHex(value.toString());
        }
        if(id=="probe.enabled") {
            if(value.typeId()!=QMetaType::Bool) { reject("PROPERTY_BOOLEAN_INVALID");return false; }
            if(m_enabled==value.toBool())return true;
            m_enabled=value.toBool();notify();return true;
        }
        if(id=="probe.space") {
            if(value.typeId()!=QMetaType::QString||(value.toString()!="local"&&value.toString()!="world")) { reject("PROPERTY_ENUM_INVALID");return false; }
            if(m_space==value.toString())return true;
            m_space=value.toString();notify();return true;
        }
        if(id=="probe.offset") {
            if(value.typeId()!=QMetaType::QVariantList||value.toList().size()!=3) { reject("PROPERTY_VECTOR_INVALID");return false; }
            const auto list=value.toList();
            for(const auto &v:list) if(!number(v)||v.toDouble()<-100||v.toDouble()>100) { reject("PROPERTY_VECTOR_INVALID");return false; }
            const QVariantList next{list[0].toDouble(),list[1].toDouble(),list[2].toDouble()};
            if(m_offset==next)return true;
            m_offset=next;notify();return true;
        }
        if(id=="probe.asset") {
            if(value.typeId()!=QMetaType::QString||(value.toString()!="preview.reference"&&value.toString()!="preview.icon")) { reject("PROPERTY_ASSET_ID_UNKNOWN");return false; }
            if(!assetExists(value.toString())) { reject("PROPERTY_ASSET_RESOURCE_MISSING");return false; }
            if(m_asset==value.toString())return true;
            m_asset=value.toString();notify();return true;
        }
        reject("PROPERTY_ID_UNKNOWN");return false;
    }
    QVariantList keys() const {
        QVariantList result;
        for (const auto &p : m_keys) result << QVariantMap{{"t",p.x()},{"v",p.y()}};
        return result;
    }
    void setIntensity(double v) {
        if (!std::isfinite(v) || v < 0 || v > 2) { reject("INTENSITY_RANGE_0_2"); return; }
        if (m_intensity == v) return;
        m_intensity=v; notify();
    }
    void setColor(QColor v) {
        if (!v.isValid()) { reject("COLOR_INVALID"); return; }
        if (m_color==v) return;
        m_color=v; notify();
    }
    void setNumeric(bool v) { if (m_numeric!=v) { m_numeric=v; notify(); } }
    Q_INVOKABLE bool setHex(QString v) {
        static const QRegularExpression hex("^#[0-9a-fA-F]{6}$");
        if (!hex.match(v).hasMatch()) { reject("HEX_EXPECTED_RRGGBB"); return false; }
        QColor c(v); c.setAlphaF(m_color.alphaF()); setColor(c); return true;
    }
    Q_INVOKABLE void setAlpha(double a) {
        if (!std::isfinite(a) || a<0 || a>1) { reject("ALPHA_RANGE_0_1"); return; }
        QColor c=m_color; c.setAlphaF(a); setColor(c);
    }
    Q_INVOKABLE bool setRgbChannel(int channel,int value) {
        if(channel<0||channel>2||value<0||value>255) { reject("RGB_CHANNEL_RANGE");return false; }
        QColor next=m_color;
        if(channel==0) next.setRed(value);
        else if(channel==1) next.setGreen(value);
        else next.setBlue(value);
        setColor(next);return true;
    }
    Q_INVOKABLE void setHsv(double h,double s,double v) {
        if (!std::isfinite(h)||!std::isfinite(s)||!std::isfinite(v)||h<0||h>1||s<0||s>1||v<0||v>1) {
            reject("HSV_RANGE_0_1"); return;
        }
        setColor(QColor::fromHsvF(h==1?0:h,s,v,m_color.alphaF()));
    }
    Q_INVOKABLE bool moveKey(int i,double t,double v) {
        if (i<0||i>=m_keys.size()||!std::isfinite(t)||!std::isfinite(v)) { reject("CURVE_KEY_INVALID"); return false; }
        t = i==0 ? 0 : i==m_keys.size()-1 ? 1 : std::clamp(t,m_keys[i-1].x()+0.025,m_keys[i+1].x()-0.025);
        m_keys[i]=QPointF(t,std::clamp(v,0.0,1.0)); notify(); return true;
    }
    Q_INVOKABLE double sample(double t) const {
        t=std::clamp(t,0.0,1.0);
        for(int i=1;i<m_keys.size();++i) if(t<=m_keys[i].x()) {
            const auto a=m_keys[i-1], b=m_keys[i];
            double u=(t-a.x())/(b.x()-a.x());
            return a.y()+(b.y()-a.y())*u;
        }
        return m_keys.last().y();
    }
    bool save(const QString &path) const {
        QJsonArray points;
        for(const auto &p:m_keys) points.append(QJsonObject{{"t",p.x()},{"v",p.y()}});
        QJsonObject o{{"schema",2},{"owner","SOLUM_UI_PROBE_ONLY"},{"intensity",m_intensity},
            {"rgba",m_color.name(QColor::HexArgb)},{"numeric",m_numeric},{"keys",points},
            {"enabled",m_enabled},{"space",m_space},{"offset",QJsonArray::fromVariantList(m_offset)},{"asset",m_asset}};
        QSaveFile f(path);
        if(!f.open(QIODevice::WriteOnly)) return false;
        const auto bytes=QJsonDocument(o).toJson();
        return f.write(bytes)==bytes.size() && f.commit();
    }
    bool load(const QString &path) {
        QFile f(path); if(!f.open(QIODevice::ReadOnly)||f.size()>16384) return false;
        QJsonParseError err;
        const auto doc=QJsonDocument::fromJson(f.readAll(),&err);
        const auto o=doc.object(); const double v=o.value("intensity").toDouble(-1);
        const QColor c(o.value("rgba").toString()); const auto points=o.value("keys").toArray();
        const int version=o.value("schema").toInt();
        if(err.error!=QJsonParseError::NoError||(version!=1&&version!=2)||o.value("owner")!="SOLUM_UI_PROBE_ONLY"||
           !std::isfinite(v)||v<0||v>2||!c.isValid()||!o.value("numeric").isBool()||points.size()!=4) return false;
        QList<QPointF> next;
        for(const auto &item:points) {
            auto p=item.toObject(); double t=p.value("t").toDouble(-1),y=p.value("v").toDouble(-1);
            if(!std::isfinite(t)||!std::isfinite(y)||t<0||t>1||y<0||y>1||(!next.isEmpty()&&t-next.last().x()<0.025)) return false;
            next << QPointF(t,y);
        }
        if(next.first().x()!=0||next.last().x()!=1) return false;
        bool enabled=true;QString space="local",asset="preview.reference";QVariantList offset{0.0,0.0,0.0};
        if(version==2) {
            if(!o.value("enabled").isBool()||!o.value("space").isString()||!o.value("asset").isString()||!o.value("offset").isArray()) return false;
            enabled=o.value("enabled").toBool();space=o.value("space").toString();asset=o.value("asset").toString();
            if((space!="local"&&space!="world")||!assetExists(asset)) return false;
            const auto xyz=o.value("offset").toArray();if(xyz.size()!=3) return false;
            for(int i=0;i<3;i++) { double n=xyz[i].toDouble(std::numeric_limits<double>::quiet_NaN());if(!std::isfinite(n)||n<-100||n>100)return false;offset[i]=n; }
        }
        m_intensity=v;m_color=c;m_numeric=o.value("numeric").toBool();m_keys=next;
        m_enabled=enabled;m_space=space;m_asset=asset;m_offset=offset;notify();return true;
    }
signals:
    void changed();
    void rejected();
private:
    bool assetExists(const QString &id) const {
        QString path=id=="preview.reference" ? "assets/scene-reference.jpg" : id=="preview.icon" ? "assets/icons/original/palette.svg" : "";
        return !m_resources.isEmpty()&&!path.isEmpty()&&QFileInfo(m_resources+"/"+path).isFile();
    }
    void reject(const QString &code) { m_reason=code;emit rejected(); }
    void notify() { ++m_revision;emit changed(); }
    double m_intensity=0.8;
    QColor m_color=QColor("#63d4d0");
    bool m_numeric=false;
    int m_revision=0;
    QString m_reason;
    QString m_resources;
    bool m_enabled=true;
    QString m_space="local",m_asset="preview.reference";
    QVariantList m_offset{0.0,0.0,0.0};
    QList<QPointF> m_keys{{0,0},{0.35,0.8},{0.72,0.4},{1,0.9}};
};
