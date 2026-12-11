#pragma once
#include <QObject>
#include <QProcess>
#include <QTimer>
#include <QFileInfo>
#include <QDir>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QSaveFile>
#include <QRegularExpression>
#include <QVariantList>
#include <QImageReader>
#include <QUrl>
#include "UiAssetCollections.h"

// Host-only transport to ACTUAL existing engine owners. No asset identity/payload logic.
// Android U10 must replace this transport with an in-process integration, not ship a JVM worker.
class UiAssetBridge final : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool available READ available CONSTANT)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(QVariantList items READ items NOTIFY changed)
    Q_PROPERTY(QVariantList jobs READ jobs NOTIFY changed)
    Q_PROPERTY(QVariantList folders READ folders NOTIFY changed)
    Q_PROPERTY(QString folderFilter READ folderFilter NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    Q_PROPERTY(QString project READ project NOTIFY changed)
    Q_PROPERTY(QString reason READ reason NOTIFY changed)
    Q_PROPERTY(QString query READ query NOTIFY changed)
    Q_PROPERTY(QString typeFilter READ typeFilter NOTIFY changed)
    Q_PROPERTY(QString validationFilter READ validationFilter NOTIFY changed)
    Q_PROPERTY(QString sort READ sort NOTIFY changed)
    Q_PROPERTY(bool truncated READ truncated NOTIFY changed)
    Q_PROPERTY(bool verifyHashes READ verifyHashes NOTIFY changed)
    Q_PROPERTY(bool hashesVerified READ hashesVerified NOTIFY changed)
    Q_PROPERTY(int totalItems READ totalItems NOTIFY changed)
    Q_PROPERTY(QVariantMap selectedItem READ selectedItem NOTIFY changed)
    Q_PROPERTY(QString selectedAssetId READ selectedAssetId NOTIFY changed)
    Q_PROPERTY(QObject* collectionModel READ collectionModel CONSTANT)
public:
    UiAssetBridge(QString classes,QString jar,QString projectRoot,QString sources,QString receipt,QString collectionPath={},QObject *parent=nullptr)
        :QObject(parent),m_classes(std::move(classes)),m_jar(std::move(jar)),m_root(std::move(projectRoot)),m_sources(QFileInfo(sources).canonicalFilePath()),m_receiptPath(std::move(receipt)),m_collections(collectionPath.isEmpty()?QFileInfo(m_receiptPath).absolutePath()+"/asset_collections.json":std::move(collectionPath)) {
        m_timer.setSingleShot(true);m_timer.setInterval(15000);
        m_queryTimer.setSingleShot(true);m_queryTimer.setInterval(180);
        connect(&m_queryTimer,&QTimer::timeout,this,[this]{if(!m_busy)refresh();});
        connect(&m_collections,&UiAssetCollections::changed,this,[this]{
            const auto key=m_collections.active()+":"+m_collections.members().join(",");
            if(key!=m_collectionKey){m_collectionKey=key;requestQuery();}
        });
        connect(&m_timer,&QTimer::timeout,this,[this]{m_timedOut=true;m_process.kill();});
        connect(&m_process,&QProcess::readyReadStandardOutput,this,[this]{
            m_output+=m_process.readAllStandardOutput();
            if(m_output.size()>2*1024*1024) {m_outputExceeded=true;m_process.kill();}
        });
        connect(&m_process,&QProcess::readyReadStandardError,this,[this]{m_process.readAllStandardError();});
        connect(&m_process,&QProcess::errorOccurred,this,[this](QProcess::ProcessError error){
            if(error==QProcess::FailedToStart)finish(false);
        });
        connect(&m_process,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),this,[this](int code,QProcess::ExitStatus status){
            finish(code==0&&status==QProcess::NormalExit);
        });
        m_message=available()?"Хранилище preview · импорт через владельца движка":"Host bridge не собран. Импорт недоступен.";
    }
    ~UiAssetBridge() override {m_timer.stop();m_queryTimer.stop();if(m_process.state()!=QProcess::NotRunning){m_process.kill();m_process.waitForFinished(1000);}}
    bool available() const {return QFileInfo(m_classes+"/HostAssetBridge.class").isFile()&&QFileInfo(m_jar).isFile();}
    bool busy() const {return m_busy||m_queryTimer.isActive()||m_queryDirty||pendingJob()>=0;}
    QVariantList items() const {return m_items;}
    QVariantList jobs() const {return m_jobs;}
    QVariantList folders() const {return m_folders;}
    QString folderFilter() const {return m_folder;}
    Q_INVOKABLE bool setFolderFilter(QString value) {
        bool known=value=="/All";
        for(const auto &row:m_folders)if(row.toMap()["folder"]==value)known=true;
        if(!known)return refuse("FOLDER_FILTER_UNKNOWN","Выберите категорию из реестра");
        if(value==m_folder)return true;
        m_folder=std::move(value);requestQuery();return true;
    }
    QString message() const {return m_message;}
    QString project() const {return m_project;}
    QString reason() const {return m_reason;}
    QString query() const {return m_query;}
    QString typeFilter() const {return m_type;}
    QString validationFilter() const {return m_validation;}
    QString sort() const {return m_sort;}
    bool truncated() const {return m_truncated;}
    bool verifyHashes() const {return m_verifyHashes;}
    bool hashesVerified() const {return m_hashesVerified;}
    int totalItems() const {return m_totalItems;}
    Q_INVOKABLE bool setVerifyHashes(bool value) {
        if(!value&&m_validation=="DERIVED_HASH_MISMATCH")return refuse("HASH_FILTER_REQUIRES_VERIFY","Сначала уберите фильтр изменения содержимого");
        if(value==m_verifyHashes)return true;m_verifyHashes=value;requestQuery();return true;
    }
    QString selectedAssetId() const {return m_selectedId;}
    QVariantMap selectedItem() const {for(const auto &row:m_items)if(row.toMap()["assetId"]==m_selectedId)return row.toMap();return {};}
    QObject *collectionModel(){return &m_collections;}
    UiAssetCollections &collections(){return m_collections;}
    Q_INVOKABLE bool selectAsset(QString id) {
        for(const auto &row:m_items)if(row.toMap()["assetId"]==id){m_selectedId=std::move(id);emit changed();return true;}
        return refuse("ASSET_NOT_IN_QUERY","Ассет не найден в текущем результате");
    }
    Q_INVOKABLE bool setQuery(QString value) {
        if(value.size()>128)return refuse("QUERY_BUDGET","Поиск ограничен 128 знаками");
        if(value==m_query)return true;m_query=std::move(value);requestQuery();return true;
    }
    Q_INVOKABLE bool setTypeFilter(QString type) {
        if(!QStringList{"","MODEL","IBL","MATERIAL","TEXTURE","ANIMATION","VFX","SCENE","OTHER"}.contains(type))return refuse("TYPE_FILTER_UNKNOWN","Неизвестный тип ассета");
        if(type==m_type)return true;m_type=std::move(type);requestQuery();return true;
    }
    Q_INVOKABLE bool setValidationFilter(QString value) {
        if(!QStringList{"","VALID","DERIVED_MISSING","DERIVED_SIZE_MISMATCH","DERIVED_HASH_MISMATCH"}.contains(value))return refuse("VALIDATION_FILTER_UNKNOWN","Неизвестное состояние проверки");
        if(value=="DERIVED_HASH_MISMATCH"&&!m_verifyHashes)return refuse("HASH_FILTER_REQUIRES_VERIFY","Сначала включите проверку содержимого в расширенных фильтрах");
        if(value==m_validation)return true;m_validation=std::move(value);requestQuery();return true;
    }
    Q_INVOKABLE bool setSort(QString value) {
        if(!QStringList{"NAME_ASC","TYPE_THEN_NAME","UPDATED_DESC"}.contains(value))return refuse("SORT_UNKNOWN","Неизвестная сортировка");
        if(value==m_sort)return true;m_sort=std::move(value);requestQuery();return true;
    }
    Q_INVOKABLE void clearFilters(){m_query.clear();m_type.clear();m_validation.clear();m_folder="/All";m_collections.select("");requestQuery();}
    Q_INVOKABLE bool openProject(QString id) {
        if(m_busy||pendingJob()>=0)return refuse("WORKER_BUSY","Сначала дождитесь очереди импорта");
        if(!QRegularExpression("^[A-Za-z0-9_-]{1,48}$").match(id).hasMatch())return refuse("PROJECT_ID_INVALID","Имя: буквы, цифры, _ или -; до 48 знаков");
        m_project=std::move(id);m_selectedId.clear();m_collections.setProject(m_project);m_items.clear();emit changed();return refresh();
    }
    Q_INVOKABLE bool refresh() {
        if(m_busy)return refuse("WORKER_BUSY","Операция уже выполняется");
        return start("query",{},-1);
    }
    Q_INVOKABLE bool renameAsset(QString id,QString name) {
        if(m_busy||pendingJob()>=0)return refuse("WORKER_BUSY","Сначала дождитесь очереди импорта");
        return start("rename",{id,name},-1);
    }
    Q_INVOKABLE bool enqueueImport(QString relative) {
        const QString canonical=QFileInfo(QDir(m_sources).filePath(relative)).canonicalFilePath();
        if(m_sources.isEmpty()||QDir::isAbsolutePath(relative)||!canonical.startsWith(m_sources+QDir::separator())||!QFileInfo(canonical).isFile()||QFileInfo(canonical).size()>8*1024*1024)return refuse("SOURCE_OUTSIDE_BUDGET_OR_ROOT","Выберите доступный файл до 8 МБ внутри ресурсов");
        if(!available()||m_halted)return refuse("IMPORT_UNAVAILABLE","Сначала восстановите соединение с реестром");
        int pending=0;for(const auto &job:m_jobs)if(job.toMap()["state"]=="QUEUED")++pending;
        if(pending>=8)return refuse("QUEUE_FULL","В очереди уже восемь файлов");
        if(m_jobs.size()>=16&&!m_busy)m_jobs.removeFirst();
        if(m_jobs.size()>=24)return refuse("JOB_HISTORY_FULL","Дождитесь окончания текущего пакета");
        m_jobs<<QVariantMap{{"id",++m_nextJob},{"project",m_project},{"source",relative},{"state","QUEUED"},{"reason",""},{"assetId",""}};
        emit changed();pump();return true;
    }
    Q_INVOKABLE bool cancelQueued(int id) {
        for(int i=0;i<m_jobs.size();++i) {auto job=m_jobs[i].toMap();if(job["id"].toInt()==id&&job["state"]=="QUEUED") {job["state"]="CANCELLED";m_jobs[i]=job;emit changed();return true;}}
        return refuse("JOB_NOT_QUEUED","Выполняющийся commit нельзя выдавать за безопасно отменённый");
    }
signals:
    void changed();
private:
    void requestQuery(){++m_queryRevision;m_queryDirty=true;m_queryTimer.start();emit changed();}
    int pendingJob() const {for(int i=0;i<m_jobs.size();++i)if(m_jobs[i].toMap()["state"]=="QUEUED")return i;return -1;}
    void pump() {if(m_busy||m_halted)return;const int next=pendingJob();if(next>=0)start("import",{m_jobs[next].toMap()["source"].toString()},next);else if(m_queryDirty)refresh();}
    bool start(QString operation,QStringList args,int job) {
        if(!available()) {
            m_queryDirty=false;m_queryTimer.stop();m_halted=true;
            for(int i=0;i<m_jobs.size();++i){auto value=m_jobs[i].toMap();if(value["state"]=="QUEUED"){value["state"]="BLOCKED";value["reason"]="BRIDGE_UNAVAILABLE";m_jobs[i]=value;}}
            return refuse("BRIDGE_UNAVAILABLE","Host bridge не собран. Ничего не импортировано.");
        }
        m_queryTimer.stop();m_queryDirty=false;m_runningQueryRevision=m_queryRevision;
        m_activeJob=job;m_operation=std::move(operation);m_output.clear();m_timedOut=false;m_outputExceeded=false;m_busy=true;m_reason.clear();
        if(job>=0){auto value=m_jobs[job].toMap();value["state"]="RUNNING";m_jobs[job]=value;}
        m_message=m_operation=="query"?"Чтение реестра…":"Импорт через SolumAssetRegistryV1…";
        QStringList command{"-cp",m_classes+":"+m_jar,"HostAssetBridge",m_root,m_project,m_sources,m_operation};command<<args;
        command<<"--query"<<m_query<<m_folder<<m_type<<m_validation<<m_sort<<m_collections.active()<<m_collections.members().join(",")<<(m_verifyHashes?"true":"false");
        m_process.setProgram("java");m_process.setArguments(command);m_timer.start();m_process.start();emit changed();return true;
    }
    void finish(bool normal) {
        if(!m_busy)return;m_timer.stop();m_output+=m_process.readAllStandardOutput();
        QJsonParseError error;const auto object=QJsonDocument::fromJson(m_output,&error).object();
        const bool protocol=error.error==QJsonParseError::NoError&&object["accepted"].isBool()&&object["reason"].isString();
        const bool accepted=normal&&protocol&&object["accepted"].toBool()&&object["items"].isArray();
        m_reason=m_timedOut?"TIMEOUT_COMMIT_UNKNOWN":m_outputExceeded?"RESPONSE_BUDGET_EXCEEDED":protocol?object["reason"].toString():"WORKER_EXIT_OR_PROTOCOL_FAILURE";
        const bool currentQuery=m_runningQueryRevision==m_queryRevision;
        if(accepted){if(currentQuery){
            m_folders=object["folders"].toArray().toVariantList();
            m_items.clear();
            for(const auto &entry:object["items"].toArray()) {
                auto row=entry.toObject().toVariantMap();
                row["previewUrl"]=safeTexturePreview(row);
                m_items<<row;
            }
            m_truncated=object["truncated"].toBool();m_hashesVerified=object["hashesVerified"].toBool();m_totalItems=object["total"].toInt();}m_halted=false;}
        if(m_activeJob>=0){auto job=m_jobs[m_activeJob].toMap();job["state"]=accepted?"DONE":"FAILED";job["reason"]=m_reason;job["assetId"]=object["assetId"].toString();m_jobs[m_activeJob]=job;}
        if(m_timedOut||m_outputExceeded||!protocol||!normal){m_halted=true;m_queryDirty=false;for(int i=0;i<m_jobs.size();++i){auto job=m_jobs[i].toMap();if(job["state"]=="QUEUED"){job["state"]="BLOCKED";job["reason"]="REOPEN_REGISTRY_FIRST";m_jobs[i]=job;}}}
        m_message=accepted?(m_operation=="query"?"Найдено "+QString::number(m_items.size())+" из "+QString::number(m_totalItems):"Импорт подтверждён владельцем · "+QString::number(m_totalItems)+" ассетов"):"Операция не подтверждена: "+m_reason+". Обновите реестр перед повтором.";
        if(accepted&&!currentQuery)m_message="Обновляю результат под текущие фильтры…";
        if(accepted&&currentQuery&&m_truncated)m_message+=" · показаны первые 256, уточните фильтры";
        QSaveFile receipt(m_receiptPath);
        const auto data=QJsonDocument(QJsonObject{{"owner","UI_ASSET_BRIDGE"},{"reason",m_reason},{"operation",m_operation},{"project",m_project},{"accepted",accepted},{"inputState",m_activeJob>=0?m_jobs[m_activeJob].toMap()["source"].toString():"query"},{"expected","canonical_owner_receipt"},{"actual",accepted?"OWNER_ACCEPTED":"NOT_CONFIRMED"},{"actionTaken",m_halted?"QUEUE_HALTED_REOPEN_REQUIRED":"SOURCE_RETAINED"},{"nativeDiagnostic",object}}).toJson();
        if(receipt.open(QIODevice::WriteOnly)&&receipt.write(data)==data.size())receipt.commit();
        m_busy=false;m_activeJob=-1;emit changed();if(!m_halted)QTimer::singleShot(0,this,[this]{pump();});
    }
    bool refuse(QString code,QString human){m_reason=std::move(code);m_message=std::move(human);emit changed();return false;}
    QString safeTexturePreview(const QVariantMap &row) const {
        if(row["type"]!="TEXTURE"||row["validation"]!="VALID")return {};
        const QFileInfo file(row["derivedPath"].toString());
        const auto base=QFileInfo(QDir(m_root).filePath(m_project+"/assets")).canonicalFilePath();
        const auto path=file.canonicalFilePath();
        if(base.isEmpty()||!path.startsWith(base+QDir::separator())||file.isSymLink()||!file.isFile()||file.size()>8*1024*1024)return {};
        QImageReader reader(path);const auto extent=reader.size();
        // Header-only check here; QML decodes a bounded thumbnail on demand.
        // Exclude SVG/external references and excessive decompression dimensions.
        if(!QList<QByteArray>{"png","jpeg","webp"}.contains(reader.format())||!extent.isValid()||qint64(extent.width())*extent.height()>4*1024*1024)return {};
        return QUrl::fromLocalFile(path).toString();
    }
    QString m_classes,m_jar,m_root,m_sources,m_receiptPath,m_project="preview",m_operation,m_message,m_reason;
    QString m_query,m_type,m_validation,m_sort="TYPE_THEN_NAME",m_selectedId,m_collectionKey=":";
    UiAssetCollections m_collections;
    QProcess m_process;QTimer m_timer,m_queryTimer;QByteArray m_output;QVariantList m_items,m_jobs,m_folders;
    QString m_folder="/All";
    int m_activeJob=-1,m_nextJob=0;bool m_busy=false,m_halted=false,m_timedOut=false,m_outputExceeded=false;
    quint64 m_queryRevision=0,m_runningQueryRevision=0;bool m_queryDirty=false,m_truncated=false;
    bool m_verifyHashes=false,m_hashesVerified=false;
    int m_totalItems=0;
};
