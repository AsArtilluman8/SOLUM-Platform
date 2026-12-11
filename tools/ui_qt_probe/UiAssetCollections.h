#pragma once
#include <QObject>
#include <QFile>
#include <QSaveFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QVariantList>
#include <QRegularExpression>
#include <QUuid>
#include <QSet>

// UI metadata ONLY: collections reference canonical AssetIDs, never duplicate payloads.
class UiAssetCollections final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList collections READ collections NOTIFY changed)
    Q_PROPERTY(QString active READ active NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
public:
    explicit UiAssetCollections(QString path,QObject *parent=nullptr):QObject(parent),m_path(std::move(path)) {if(QFile::exists(m_path))load();}
    QVariantList collections() const {return m_projects.value(m_project).toList();}
    QString active() const {return m_active;}
    QString message() const {return m_message;}
    QStringList members() const {for(const auto &row:collections())if(row.toMap()["id"]==m_active)return row.toMap()["members"].toStringList();return {};}
    void setProject(QString id){if(id==m_project)return;m_project=std::move(id);m_active.clear();emit changed();}
    Q_INVOKABLE bool select(QString id) {
        if(id.isEmpty()){m_active.clear();emit changed();return true;}
        for(const auto &row:collections())if(row.toMap()["id"]==id){m_active=std::move(id);emit changed();return true;}
        return fail("Подборка не найдена");
    }
    Q_INVOKABLE QString create(QString name) {
        name=name.trimmed();if(name.isEmpty()||name.size()>48){fail("Название подборки: от 1 до 48 знаков");return {};}
        auto rows=collections();if(rows.size()>=32){fail("Предел: 32 подборки в хранилище");return {};}
        for(const auto &row:rows)if(row.toMap()["name"].toString().compare(name,Qt::CaseInsensitive)==0){fail("Подборка с таким именем уже есть");return {};}
        const QString id=QUuid::createUuid().toString(QUuid::WithoutBraces);
        rows<<QVariantMap{{"id",id},{"name",name},{"members",QStringList{}}};
        if(!commit(rows))return {};
        m_active=id;emit changed();return id;
    }
    Q_INVOKABLE bool addReference(QString assetId){return editReference(std::move(assetId),true);}
    Q_INVOKABLE bool removeReference(QString assetId){return editReference(std::move(assetId),false);}
    Q_INVOKABLE bool renameCollection(QString id,QString name) {
        name=name.trimmed();if(name.isEmpty()||name.size()>48)return fail("Название: от 1 до 48 знаков");
        auto rows=collections();int index=-1;
        for(int i=0;i<rows.size();++i){const auto row=rows[i].toMap();if(row["id"]==id)index=i;
            else if(row["name"].toString().compare(name,Qt::CaseInsensitive)==0)return fail("Такое название уже занято");}
        if(index<0)return fail("Подборка не найдена");
        auto row=rows[index].toMap();row["name"]=name;rows[index]=row;return commit(rows);
    }
    Q_INVOKABLE bool deleteCollection(QString id) {
        auto rows=collections();for(int i=0;i<rows.size();++i)if(rows[i].toMap()["id"]==id){
            rows.removeAt(i);if(!commit(rows))return false;
            if(m_active==id){m_active.clear();emit changed();}
            m_message="Подборка удалена. Ассеты и файлы сохранены.";emit changed();return true;
        }
        return fail("Подборка не найдена");
    }
    bool load() {const bool ok=readState();m_healthy=ok;return ok;}
    bool readState() {
        QFile file(m_path);if(!file.open(QIODevice::ReadOnly)||file.size()>256*1024)return fail("Подборки недоступны; текущие данные сохранены");
        QJsonParseError error;const auto object=QJsonDocument::fromJson(file.readAll(),&error).object();
        if(error.error!=QJsonParseError::NoError||object["schema"]!=1||object["owner"]!="SOLUM_UI_ASSET_COLLECTIONS"||!object["projects"].isObject())return fail("Файл подборок повреждён; текущие данные сохранены");
        auto projects=object["projects"].toObject().toVariantMap();
        if(projects.size()>16)return fail("Слишком много хранилищ подборок");
        for(auto it=projects.cbegin();it!=projects.cend();++it) {
            if(!QRegularExpression("^[A-Za-z0-9_-]{1,48}$").match(it.key()).hasMatch()||it.value().typeId()!=QMetaType::QVariantList)return fail("Некорректное хранилище подборок");
            const auto rows=it.value().toList();if(rows.size()>32)return fail("Слишком много подборок");
            QSet<QString> ids,names;
            for(const auto &row:rows){
                const auto c=row.toMap();const auto id=c["id"].toString(),name=c["name"].toString();
                if(c["id"].typeId()!=QMetaType::QString||c["name"].typeId()!=QMetaType::QString||QUuid(id).isNull()||ids.contains(id)||name.trimmed().isEmpty()||name.size()>48||names.contains(name.toCaseFolded())||c["members"].typeId()!=QMetaType::QVariantList)return fail("Некорректная подборка");
                ids.insert(id);names.insert(name.toCaseFolded());QSet<QString> members;
                for(const auto &member:c["members"].toList()) {
                    if(member.typeId()!=QMetaType::QString||!validAssetId(member.toString())||members.contains(member.toString()))return fail("Некорректная ссылка в подборке");
                    members.insert(member.toString());
                }
                if(members.size()>64)return fail("Слишком много ссылок в подборке");
            }
        }
        m_projects=projects;m_active.clear();m_message="Подборки загружены";emit changed();return true;
    }
signals:
    void changed();
private:
    static bool validAssetId(const QString &id){return QRegularExpression("^[A-Za-z0-9._:-]{1,128}$").match(id).hasMatch();}
    bool editReference(QString id,bool add) {
        if(!validAssetId(id))return fail("Неверный AssetID");
        auto rows=collections();
        for(int i=0;i<rows.size();++i){auto row=rows[i].toMap();if(row["id"]!=m_active)continue;
            auto ids=row["members"].toStringList();
            if(add){if(ids.contains(id))return true;if(ids.size()>=64)return fail("Предел: 64 ссылки в подборке");ids<<id;}
            else ids.removeAll(id);
            row["members"]=ids;rows[i]=row;return commit(rows);
        }
        return fail("Сначала выберите подборку");
    }
    bool commit(const QVariantList &rows) {
        if(!m_healthy)return fail("Файл подборок повреждён. Сначала восстановите его; перезапись запрещена.");
        auto next=m_projects;next[m_project]=rows;
        if(next.size()>16)return fail("Предел: 16 хранилищ подборок");
        const auto bytes=QJsonDocument(QJsonObject{{"schema",1},{"owner","SOLUM_UI_ASSET_COLLECTIONS"},{"projects",QJsonObject::fromVariantMap(next)}}).toJson();
        if(bytes.size()>256*1024)return fail("Достигнут лимит файла подборок");
        QSaveFile file(m_path);if(!file.open(QIODevice::WriteOnly)||file.write(bytes)!=bytes.size()||!file.commit())return fail("Не удалось сохранить подборку; изменений нет");
        m_projects=next;m_message="Подборка сохранена: только ссылки, без копии файлов";emit changed();return true;
    }
    bool fail(QString text){m_message=std::move(text);emit changed();return false;}
    QString m_path,m_project="preview",m_active,m_message;
    QVariantMap m_projects;
    bool m_healthy=true;
};
