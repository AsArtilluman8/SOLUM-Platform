#pragma once
#include "UiGameplayWorkspace.h"
#include "UiProjectStore.h"
#include "UiFileBrowser.h"
#include "../../apps/engine/src/main/cpp/creator/SolumSceneDocument.h"
#include <QDateTime>
#include <QTimer>
#include <optional>

// One cold project save coordinator, not another document/history/VM/registry.
// Android owns scene preparation/ack, Qt owns graphs, native manifest owns metadata.
class UiProjectSession final:public QObject{
    Q_OBJECT
    Q_PROPERTY(bool active READ active NOTIFY changed)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(QString key READ key NOTIFY changed)
    Q_PROPERTY(QString title READ title NOTIFY changed)
    Q_PROPERTY(QString mainMapId READ mainMapId NOTIFY changed)
    Q_PROPERTY(QVariantList maps READ maps NOTIFY changed)
    Q_PROPERTY(QString phase READ phase NOTIFY changed)
    Q_PROPERTY(QString reason READ reason NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    Q_PROPERTY(QVariantList projects READ projects NOTIFY projectsChanged)
    Q_PROPERTY(QString listGeneration READ listGeneration NOTIFY projectsChanged)
    Q_PROPERTY(QString listReason READ listReason NOTIFY projectsChanged)
    Q_PROPERTY(bool hasMoreProjects READ hasMoreProjects NOTIFY projectsChanged)
    Q_PROPERTY(bool projectListTruncated READ projectListTruncated NOTIFY projectsChanged)
    Q_PROPERTY(int projectCount READ projectCount NOTIFY projectsChanged)
    Q_PROPERTY(qint64 checkpointBytes READ checkpointBytes NOTIFY projectsChanged)
public:
    UiProjectSession(QString trustedRoot,UiGameplayWorkspace* workspace,QObject* parent=nullptr,UiFileBrowser* browser=nullptr)
        :QObject(parent),m_workspace(workspace),m_browser(browser){
        try{m_store=std::make_unique<UiProjectStore>(std::move(trustedRoot));}
        catch(const solum::creator::ContractError& error){m_phase="unavailable";m_reason=QString::fromStdString(error.code);m_message="Хранилище проектов недоступно";}
        m_timeout.setParent(this);m_timeout.setSingleShot(true);m_timeout.setInterval(80000);
        connect(&m_timeout,&QTimer::timeout,this,[this]{
            if(m_open){cancelOpen("PROJECT_OPEN_TRANSPORT_TIMEOUT");return;}
            if(m_job&&m_job->published)pending("PROJECT_TRANSPORT_TIMEOUT");
            else cancel("PROJECT_TRANSPORT_TIMEOUT");
        });
        if(m_store)refreshProjects();
        if(m_browser&&m_workspace){QPointer<UiGameplayWorkspace> workspace=m_workspace;QPointer<UiFileBrowser> browser=m_browser;
            m_browser->setReferencedFolderCheck([workspace,browser](const QString& folder){return workspace&&browser&&workspace->root()==browser->root()&&workspace->referencesFolder(folder);});}
    }
    bool active()const{return !m_key.isEmpty();}bool busy()const{return bool(m_open)||m_phase=="capture"||m_phase=="ack";}
    QString key()const{return m_key;}QString title()const{return QString::fromStdString(m_manifest.displayName);}
    QString mainMapId()const{return QString::fromStdString(m_manifest.mainMapId());}
    QVariantList maps()const{
        QVariantList result;for(const auto& resource:m_manifest.resources)if(resource.role=="scene")
            result.push_back(QVariantMap{{"id",QString::fromStdString(resource.id)},{"label",QString::fromStdString(resource.name)}});
        return result;
    }
    QString phase()const{return m_phase;}QString reason()const{return m_reason;}QString message()const{return m_message;}
    QVariantList projects()const{return m_projects;}QString listGeneration()const{return m_listGeneration;}
    QString listReason()const{return m_listReason;}bool hasMoreProjects()const{return m_nextOffset>=0;}
    bool projectListTruncated()const{return m_listTruncated;}
    int projectCount()const{return m_projectCount;}
    qint64 checkpointBytes()const{return m_checkpointBytes;}
    Q_INVOKABLE bool refreshProjects(){return listPage(false);}
    Q_INVOKABLE bool moreProjects(){return listPage(true);}
    // One application session entry, not every QML view recreation/resume.
    Q_INVOKABLE bool takeHomeRequest(){if(m_homePresented)return false;m_homePresented=true;return true;}
    Q_INVOKABLE bool createMapProject(QString name,QString map,QVariantMap context){
        if(QThread::currentThread()!=thread()||busy())return false;
        if(map!="empty"&&map!="meadow"){openFailed("SCENE_MAP_PROFILE_UNSUPPORTED");return false;}
        context["initialMapProfile"]=map;return createEmptyProject(std::move(name),std::move(context));
    }
    Q_INVOKABLE bool createEmptyProject(QString name,QVariantMap context){
        if(QThread::currentThread()!=thread()||busy())return false;
        try{
            require(m_store&&m_workspace&&m_browser,"PROJECT_OPEN_OWNERS_UNAVAILABLE");
            require(QStringList{"cold","empty","meadow"}.contains(context.value("sceneKind").toString()),"PROJECT_EMPTY_REQUIRES_COLD_OR_EMPTY_SCENE");
            name=name.trimmed();solum::creator::text(name.toStdString(),1,256);
            const auto key=UiProjectStore::newKey();UiProjectStore::Manifest manifest;
            manifest.projectId="project:"+key.toStdString();manifest.displayName=name.toStdString();
            manifest.createdAt=QDateTime::currentDateTimeUtc().toString(Qt::ISODate).toStdString();manifest.createdBy="editor";
            manifest.assetRoots={"packaged:engine"};manifest.revision=1;manifest.schemaVersion=2;manifest.commitId=UiProjectStore::newKey().toStdString();
            solum::creator::SceneDocument scene{"scene:"+UiProjectStore::newKey().toStdString(),1};
            scene.mapProfile=context.value("initialMapProfile","empty").toString().toStdString();
            // Native v3 is testable before the Android scene sink is wired.
            // Do not publish an unopenable project via the legacy API.
            require(scene.mapProfile!="blockout","PROJECT_BLOCKOUT_RENDER_UNBOUND");
            scene.validate();
            manifest.mainMap=scene.id;
            const auto bytes=QByteArray::fromStdString(scene.encode());
            const auto cohort=m_workspace->prepareDocuments();
            const auto result=m_store->commit(key,manifest,{UiProjectStore::payload(QString::fromStdString(scene.id),"scene",scene.mapProfile=="meadow"?"Meadow":"Пустая карта",bytes)}, {},
                [&]{return m_workspace->preparedCurrent(cohort);},[&](const QString& path){QFile file(path);return file.open(QIODevice::ReadOnly)&&file.read(4097)==bytes;});
            require(result.published,"PROJECT_EMPTY_PUBLICATION_FAILED");refreshProjects();
            // Durable creation is not scene activation. The same Open transaction
            // still has to obtain an actual renderer apply/confirm receipt.
            return openProject(key,result.manifestHash,std::move(context),"clean");
        }catch(const solum::creator::ContractError& error){openFailed(QString::fromStdString(error.code));return false;}
        catch(...){openFailed("PROJECT_EMPTY_CREATE_FAILED");return false;}
    }
    Q_INVOKABLE bool createFromScene(QString name,QVariantMap context){
        return start(true,std::move(name),std::move(context));
    }
    Q_INVOKABLE bool save(QVariantMap context){return start(false,{},std::move(context));}
    Q_INVOKABLE bool openProject(QString key,QString manifestHash,QVariantMap context,QString disposition){
        if(QThread::currentThread()!=thread()||busy())return false;
        try{
            require(m_store&&m_workspace&&m_browser,"PROJECT_OPEN_OWNERS_UNAVAILABLE");
            require(disposition=="clean"||disposition=="discard","PROJECT_OPEN_POLICY");
            const bool resident=context.value("editableScene").toBool();
            const auto epoch=context.value("ownerEpoch").toString(),revision=context.value("revision").toString(),id=context.value("documentId").toString();
            require(QRegularExpression("^[A-Za-z0-9_.:-]{1,128}$").match(epoch).hasMatch()
                &&(!resident||(QRegularExpression("^[0-9]{1,19}$").match(revision).hasMatch()&&!id.isEmpty()&&id.size()<=256)),"PROJECT_SCENE_CONTEXT_INVALID");
            auto value=std::make_unique<OpenJob>();value->key=key;value->discard=disposition=="discard";value->bundle=m_store->read(key);
            require(value->bundle.manifestHash==manifestHash,"PROJECT_MANIFEST_CONFLICT");
            for(const auto& payload:value->bundle.payloads)if(payload.descriptor.role=="scene"){
                require(payload.descriptor.id==value->bundle.manifest.mainMapId(),"PROJECT_MAIN_MAP_NOT_SCENE");
                const auto raw=QJsonDocument::fromJson(payload.bytes).object();
                if(raw.value("schema")=="solum.scene.authoring")value->nativeScene=solum::creator::SceneDocument::decode(payload.bytes.toStdString());
                else if(!resident&&context.value("sceneKind")=="cold"&&raw.value("schema")=="solum.coliseum.document/v3")value->coldBootstrap=true;
            }
            require(!value->nativeScene||value->nativeScene->mapProfile!="blockout","PROJECT_BLOCKOUT_RENDER_UNBOUND");
            require(resident||value->coldBootstrap||(value->nativeScene&&QStringList{"cold","empty","meadow"}.contains(context.value("sceneKind").toString())),"PROJECT_SCENE_OWNER_UNAVAILABLE");
            require(!value->nativeScene||!resident,"PROJECT_EMPTY_REQUIRES_COLD_OR_EMPTY_SCENE");
            const auto files=checkpointSources(key,value->bundle.manifest);
            const auto root=m_store->contentRoot(key);
            value->graphs=m_workspace->prepareOpen(root,files,disposition);
            value->browser=m_browser->prepareScope(root,m_store->browserMetadata(key));
            value->context={{"ownerEpoch",epoch},{"revision",revision},{"documentId",id}};
            if(m_job){sendCancel();m_job.reset();}m_open=std::move(value);m_phase=m_open->coldBootstrap?"open.bootstrap":"open.apply";
            m_reason="PROJECT_OPEN_REQUESTED";m_message="Открытие проекта…";m_timeout.start();emit changed();
            issueOpen(m_open->coldBootstrap?"project.scene.open.bootstrap":"project.scene.open.apply");return true;
        }catch(const solum::creator::ContractError& error){openFailed(QString::fromStdString(error.code));return false;}
        catch(...){openFailed("PROJECT_OPEN_PREPARATION_FAILED");return false;}
    }
    Q_INVOKABLE bool retryOpenRollback(){if(QThread::currentThread()!=thread()||!m_open||m_open->token.isEmpty())return false;cancelOpen("PROJECT_OPEN_ROLLBACK_RETRY");return true;}
    Q_INVOKABLE void observeScene(QString ownerEpoch){
        if(QThread::currentThread()!=thread())return;
        if(m_open&&m_phase!="open.bootstrap"&&ownerEpoch!=m_open->context.value("ownerEpoch").toString()){
            if(undoQtOpen())openFailed("PROJECT_OPEN_SCENE_EPOCH_CHANGED");else openRecovery("PROJECT_OPEN_QT_ROLLBACK_STALE");return;}
        if(m_job&&ownerEpoch!=m_job->context.value("ownerEpoch").toString())cancel("PROJECT_SCENE_EPOCH_CHANGED");
    }
    Q_INVOKABLE bool retryAcknowledgement(){
        if(QThread::currentThread()!=thread()||!m_job||!m_job->published||busy())return false;
        if(!current()){pending("PROJECT_CURRENT_GRAPHS_CHANGED_AFTER_COMMIT");return false;}
        issueAck();return true;
    }
    Q_INVOKABLE void consume(QString sceneReply,QVariantMap result){
        if(QThread::currentThread()==thread()&&m_open){consumeOpen(std::move(sceneReply),std::move(result));return;}
        if(QThread::currentThread()!=thread()||!m_job||!busy())return;
        if(result.value("requestId").toString()==m_job->request&&!result.value("accepted").toBool()){
            auto reason=result.value("reason").toString();
            if(!QRegularExpression("^[A-Z][A-Z0-9_]{0,95}$").match(reason).hasMatch())reason="PROJECT_SCENE_REJECTED";
            if(m_job->published)pending(reason);else fail(reason);return;
        }
        if(sceneReply.size()>4096)return;
        const auto reply=QJsonDocument::fromJson(sceneReply.toUtf8()).object();
        if(reply.value("requestId").toString()!=m_job->request||reply.value("projectKey").toString()!=m_job->key
            ||reply.value("ownerEpoch").toString()!=m_job->context.value("ownerEpoch").toString())return;
        try{
            if(m_phase=="capture"&&reply.value("phase")=="CAPTURED")captured(reply);
            else if(m_phase=="ack"&&reply.value("phase")=="ACKNOWLEDGED")acknowledged(reply);
        }catch(const solum::creator::ContractError& error){if(m_job&&m_job->published)pending(QString::fromStdString(error.code));else fail(QString::fromStdString(error.code));}
        catch(...){if(m_job&&m_job->published)pending("PROJECT_HOST_OPERATION_FAILED");else fail("PROJECT_HOST_OPERATION_FAILED");}
    }
    Q_INVOKABLE void cancel(QString cause="PROJECT_CANCELLED"){
        if(QThread::currentThread()==thread()&&m_open){cancelOpen(std::move(cause));return;}
        if(QThread::currentThread()!=thread()||!m_job)return;
        if(!QRegularExpression("^[A-Z][A-Z0-9_]{0,95}$").match(cause).hasMatch())cause="PROJECT_CANCELLED";
        sendCancel();if(m_job->published)pending(cause);else fail(cause);
    }
    QString diagnostic()const{return "OWNER=UiProjectSession REASON_CODE="+m_reason+" INPUT_STATE=PHASE:"+m_phase
        +" EXPECTED=MANIFEST_AND_ALL_OWNER_ACKS ACTUAL="+(m_phase=="idle"&&m_reason=="PROJECT_SAVED"?"ACKNOWLEDGED":"NOT_FULLY_ACKNOWLEDGED")
        +" ACTION_TAKEN=KEEP_DURABLE_CHECKPOINT_AND_CURRENT_EDITS";}
signals:
    void changed();
    void projectsChanged();
    void commandRequested(QString json);
    void finished(bool saved,QString message);
    void opened(bool accepted,QString message);
private:
    std::vector<UiGameplayWorkspace::SavedFiles> checkpointSources(const QString& key,const UiProjectStore::Manifest& manifest)const{
        std::vector<UiGameplayWorkspace::SavedFiles> files;
        for(const auto& resource:manifest.resources)if(resource.role=="blueprint.authoring"){
            auto layout=std::find_if(manifest.resources.begin(),manifest.resources.end(),[&](const auto& row){return row.role=="blueprint.layout"&&row.name==resource.name;});
            require(layout!=manifest.resources.end(),"PROJECT_GRAPH_LAYOUT_MISSING");
            files.push_back({QString::fromStdString(resource.name),m_store->blobPath(key,QString::fromStdString(resource.sha256)),
                m_store->blobPath(key,QString::fromStdString(layout->sha256)),QString::fromStdString(resource.id),
                QString::fromStdString(resource.sha256),QString::fromStdString(layout->sha256)});
        }return files;
    }
    struct OpenJob{
        QString key,request,applyRequest,token;QVariantMap context;UiProjectStore::Bundle bundle;
        UiGameplayWorkspace::PreparedOpen graphs;UiFileBrowser::PreparedScope browser;
        std::optional<solum::creator::SceneDocument> nativeScene;
        bool coldBootstrap=false;
        bool graphsActivated=false,browserActivated=false,cancelRequested=false,discard=false;QString failure;
    };
    void issueOpen(QString operation){
        require(bool(m_open),"PROJECT_OPEN_MISSING");
        auto args=m_open->context;m_open->request="project-"+UiProjectStore::newKey();
        args["op"]=operation;args["requestId"]=m_open->request;args["projectKey"]=m_open->key;
        args["manifestSha256"]=m_open->bundle.manifestHash;
        args["mainMap"]=QString::fromStdString(m_open->bundle.manifest.mainMapId());
        if(m_open->nativeScene){args["sceneProfile"]=QString::fromStdString(m_open->nativeScene->mapProfile);args["targetDocumentId"]=QString::fromStdString(m_open->nativeScene->id);args["targetRevision"]=QString::number(m_open->nativeScene->revision);}
        if(operation=="project.scene.open.apply"||operation=="project.scene.open.bootstrap"){
            args["discardChanges"]=m_open->discard;
            m_open->applyRequest=m_open->request;
            for(const auto& resource:m_open->bundle.manifest.resources)if(resource.role=="scene"){
                args["sceneId"]=QString::fromStdString(resource.id);args["sceneSha256"]=QString::fromStdString(resource.sha256);args["sceneBytes"]=qint64(resource.bytes);}
        }else args["token"]=m_open->token;
        emit commandRequested(QString::fromUtf8(QJsonDocument(QJsonObject::fromVariantMap(args)).toJson(QJsonDocument::Compact)));
    }
    bool undoQtOpen(){
        if(!m_open)return true;
        if(!m_open->graphsActivated&&!m_open->browserActivated)return true;
        if(!m_workspace||!m_browser)return false;
        if((m_open->graphsActivated&&(!m_workspace||!m_workspace->canRollbackOpen()))
            ||(m_open->browserActivated&&(!m_browser||!m_browser->canRollbackScope())))return false;
        QSignalBlocker graphs(m_workspace),browser(m_browser);
        if(m_open->graphsActivated){m_workspace->rollbackOpen();m_open->graphsActivated=false;}
        if(m_open->browserActivated){m_browser->rollbackScope();m_open->browserActivated=false;}
        graphs.unblock();browser.unblock();emit m_workspace->resourcesChanged();emit m_workspace->changed();emit m_browser->scopeChanged();emit m_browser->selectionChanged();emit m_browser->changed();return true;
    }
    void openFailed(QString reason){m_timeout.stop();m_open.reset();m_phase="idle";m_reason=std::move(reason);
        m_message="Проект не открыт. Текущие изменения оставлены.";emit changed();emit opened(false,m_message);}
    void openRecovery(QString reason){m_timeout.stop();m_phase="open.recovery";m_reason=std::move(reason);
        m_message="Открытие не подтверждено. Требуется восстановление.";emit changed();}
    void cancelOpen(QString reason){
        m_open->failure=std::move(reason);m_open->cancelRequested=true;m_timeout.stop();
        if(m_phase=="open.bootstrap"){
            m_reason="PROJECT_BOOTSTRAP_CANCEL_REQUESTED";emit changed();
            auto args=m_open->context;args["op"]="project.scene.open.bootstrap.cancel";args["projectKey"]=m_open->key;
            args["bootstrapRequestId"]=m_open->request;args["requestId"]="project-"+UiProjectStore::newKey();
            emit commandRequested(QString::fromUtf8(QJsonDocument(QJsonObject::fromVariantMap(args)).toJson(QJsonDocument::Compact)));return;
        }
        if(m_open->token.isEmpty()){
            m_phase="open.observe";m_reason="PROJECT_OPEN_AWAITING_APPLY_OBSERVATION";emit changed();
            emit commandRequested("{\"op\":\"refresh\"}");return;
        }
        m_phase="open.rollback";m_reason="PROJECT_OPEN_ROLLBACK_REQUESTED";m_timeout.start();emit changed();issueOpen("project.scene.open.rollback");
    }
    void consumeOpen(QString raw,QVariantMap result){
        if(raw.size()>4096)return;
        const auto reply=QJsonDocument::fromJson(raw.toUtf8()).object();
        const bool scope=reply.value("projectKey").toString()==m_open->key&&reply.value("ownerEpoch").toString()==m_open->context.value("ownerEpoch").toString();
        const auto phase=reply.value("phase").toString();
        const bool matched=scope&&reply.value("requestId").toString()==m_open->request;
        const bool lifecycleRollback=scope&&phase=="OPEN_ROLLED_BACK"
            &&QRegularExpression("^[0-9a-f-]{36}$").match(reply.value("token").toString()).hasMatch()
            &&((!m_open->token.isEmpty()&&reply.value("token").toString()==m_open->token)
                ||(!m_open->applyRequest.isEmpty()&&reply.value("applyRequestId").toString()==m_open->applyRequest));
        try{
            if(m_phase=="open.bootstrap"&&reply.value("phase")=="BOOTSTRAP_READY"
                &&reply.value("requestId").toString()==m_open->request&&reply.value("projectKey").toString()==m_open->key){
                require(reply.value("previousOwnerEpoch").toString()==m_open->context.value("ownerEpoch").toString()
                    &&reply.value("manifestSha256").toString()==m_open->bundle.manifestHash,"PROJECT_OPEN_RECEIPT_MISMATCH");
                const auto epoch=reply.value("ownerEpoch").toString(),id=reply.value("documentId").toString(),revision=reply.value("revision").toString();
                require(QRegularExpression("^[A-Za-z0-9_.:-]{1,128}$").match(epoch).hasMatch()&&!id.isEmpty()&&id.size()<=256
                    &&QRegularExpression("^[0-9]{1,19}$").match(revision).hasMatch(),"PROJECT_SCENE_CONTEXT_INVALID");
                m_open->context={{"ownerEpoch",epoch},{"documentId",id},{"revision",revision}};
                if(m_open->cancelRequested){openFailed("PROJECT_BOOTSTRAP_CANCELLED_BEFORE_APPLY");return;}
                m_phase="open.apply";m_timeout.start();issueOpen("project.scene.open.apply");return;
            }
            if(matched&&phase=="OPEN_RECOVERY"){
                m_open->token=reply.value("token").toString();require(QRegularExpression("^[0-9a-f-]{36}$").match(m_open->token).hasMatch(),"PROJECT_OPEN_TOKEN_INVALID");
                openRecovery("PROJECT_OPEN_RENDER_RECOVERY_REQUIRED");return;
            }
            if(lifecycleRollback){require(undoQtOpen(),"PROJECT_OPEN_QT_ROLLBACK_STALE");openFailed("PROJECT_OPEN_ROLLED_BACK");return;}
            if(matched&&phase=="OPEN_REJECTED"&&!m_open->graphsActivated){openFailed(reply.value("reasonCode").toString());return;}
            if(result.value("requestId").toString()==m_open->request&&!result.value("accepted").toBool()){
                auto reason=result.value("reason").toString();if(!QRegularExpression("^[A-Z][A-Z0-9_]{0,95}$").match(reason).hasMatch())reason="PROJECT_OPEN_SCENE_REJECTED";
                if(m_phase=="open.apply"&&(reason=="PROJECT_SCENE_OPEN_REJECTED_RESTORED"||reason=="PROJECT_SCENE_MANIFEST_CHANGED"
                    ||reason=="PROJECT_SCENE_MANIFEST_BINDING"||reason=="PROJECT_SCENE_REVISION_STALE"||reason=="PROJECT_SCENE_OPEN_DIRTY")){openFailed(reason);return;}
                if(m_phase=="open.rollback"){openRecovery(reason);return;}cancelOpen(reason);return;
            }
            if(!matched)return;
            if(phase=="OPEN_APPLIED"&&(m_phase=="open.apply"||m_phase=="open.observe")){
                m_open->token=reply.value("token").toString();
                require(QRegularExpression("^[0-9a-f-]{36}$").match(m_open->token).hasMatch(),"PROJECT_OPEN_TOKEN_INVALID");
                require(reply.value("manifestSha256").toString()==m_open->bundle.manifestHash,"PROJECT_OPEN_RECEIPT_MISMATCH");
                if(m_open->cancelRequested){cancelOpen(m_open->failure);return;}
                require(m_store->read(m_open->key).manifestHash==m_open->bundle.manifestHash,"PROJECT_MANIFEST_CONFLICT");
                require(m_workspace->preparedOpenCurrent(m_open->graphs)&&m_browser->preparedScopeCurrent(m_open->browser),"PROJECT_OPEN_PREPARATION_STALE");
                {QSignalBlocker graphs(m_workspace),browser(m_browser);
                    m_workspace->activateOpen(std::move(m_open->graphs),true);m_open->graphsActivated=true;
                    m_browser->activateScope(std::move(m_open->browser));m_open->browserActivated=true;}
                m_phase="open.confirm";m_reason="PROJECT_OPEN_CONFIRM_REQUESTED";
                emit m_workspace->resourcesChanged();emit m_workspace->changed();emit m_browser->scopeChanged();emit m_browser->selectionChanged();emit m_browser->changed();emit changed();
                m_timeout.start();issueOpen("project.scene.open.confirm");return;
            }
            if(phase=="OPEN_CONFIRMED"&&m_phase=="open.confirm"){
                require(reply.value("token").toString()==m_open->token&&reply.value("manifestSha256").toString()==m_open->bundle.manifestHash,"PROJECT_OPEN_RECEIPT_MISMATCH");
                m_workspace->finishOpen();m_browser->finishScope();m_key=m_open->key;m_hash=m_open->bundle.manifestHash;m_manifest=m_open->bundle.manifest;
                m_nativeScene=m_open->nativeScene;
                m_timeout.stop();m_open.reset();m_phase="idle";m_reason="PROJECT_OPENED";m_message="Проект открыт";emit changed();emit opened(true,m_message);
            }
        }catch(const solum::creator::ContractError& error){if(m_open&&m_phase!="open.rollback")cancelOpen(QString::fromStdString(error.code));else openRecovery(QString::fromStdString(error.code));}
        catch(...){if(m_open)openRecovery("PROJECT_OPEN_HOST_OPERATION_FAILED");}
    }
    bool listPage(bool append){
        if(QThread::currentThread()!=thread())return false;
        if(!m_store){m_listReason="PROJECT_STORAGE_UNAVAILABLE";emit projectsChanged();return false;}
        if(append&&m_nextOffset<0)return false;
        try{const auto page=m_store->listProjects(32,append?m_nextOffset:0,append?m_listGeneration:QString());
            QVariantList rows=append?m_projects:QVariantList();
            for(const auto& row:page.items)rows.push_back(QVariantMap{{"key",row.key},{"title",row.title},{"revision",QString::number(row.revision)},
                {"version",int(row.version)},{"metadataValid",row.metadataValid},{"manifestHash",row.manifestHash},{"contentVerified",false},{"reason",row.reason},
                {"modifiedMs",row.modifiedMs},{"checkpointBytes",row.checkpointBytes},{"mainMapId",row.mainMapId},{"mainMapName",row.mainMapName}});
            m_projects=std::move(rows);m_listGeneration=page.generation;m_nextOffset=page.nextOffset;m_listTruncated=page.truncated;
            m_projectCount=page.total;m_checkpointBytes=page.checkpointBytes;
            m_listReason=page.truncated?"PROJECT_LIST_SCAN_BUDGET":"PROJECT_LIST_READY";emit projectsChanged();return true;
        }catch(const solum::creator::ContractError& error){m_listReason=QString::fromStdString(error.code);m_nextOffset=-1;emit projectsChanged();return false;}
        catch(...){m_listReason="PROJECT_LIST_READ_FAILED";m_nextOffset=-1;emit projectsChanged();return false;}
    }
    struct Job{QString key,expectedHash,request,token,publishedHash;QVariantMap context;
        UiProjectStore::Manifest manifest;UiGameplayWorkspace::PreparedDocuments cohort;
        std::vector<UiGameplayWorkspace::SavedFiles> files;bool published=false,nativeScene=false;};
    static void require(bool ok,const char* code){solum::creator::require(ok,code);}
    bool current()const{return m_job&&m_workspace&&m_workspace->preparedCurrent(m_job->cohort);}
    bool start(bool create,QString name,QVariantMap context){
        if(QThread::currentThread()!=thread()||busy())return false;
        try{
            require(bool(m_store),"PROJECT_STORAGE_UNAVAILABLE");require(m_workspace,"PROJECT_WORKSPACE_UNAVAILABLE");require(create||active(),"PROJECT_NOT_ACTIVE");
            const bool nativeScene=!create&&bool(m_nativeScene);
            require(nativeScene?context.value("sceneKind").toString()==QString::fromStdString(m_nativeScene->mapProfile):context.value("editableScene").toBool(),"PROJECT_SCENE_OWNER_UNAVAILABLE");
            const auto epoch=context.value("ownerEpoch").toString(),revision=context.value("revision").toString(),id=context.value("documentId").toString();
            require(QRegularExpression("^[A-Za-z0-9_.:-]{1,128}$").match(epoch).hasMatch()
                &&QRegularExpression("^[0-9]{1,19}$").match(revision).hasMatch()&&!id.isEmpty()&&id.size()<=256,"PROJECT_SCENE_CONTEXT_INVALID");
            require(!nativeScene||(id==QString::fromStdString(m_nativeScene->id)&&revision==QString::number(m_nativeScene->revision)),"PROJECT_SCENE_CONTEXT_INVALID");
            Job next;next.cohort=m_workspace->prepareDocuments();next.nativeScene=nativeScene;
            next.context={{"ownerEpoch",epoch},{"revision",revision},{"documentId",id}};
            if(create){name=name.trimmed();solum::creator::text(name.toStdString(),1,256);
                next.key=UiProjectStore::newKey();next.manifest.projectId="project:"+next.key.toStdString();next.manifest.displayName=name.toStdString();
                next.manifest.createdAt=QDateTime::currentDateTimeUtc().toString(Qt::ISODate).toStdString();next.manifest.createdBy="editor";
                next.manifest.assetRoots={"packaged:engine"};next.manifest.revision=1;
            }else{next.key=m_key;next.expectedHash=m_hash;next.manifest=m_manifest;++next.manifest.revision;}
            if(context.contains("projectDisplayName")){
                const auto title=context.value("projectDisplayName").toString().trimmed();solum::creator::text(title.toStdString(),1,256);
                next.manifest.displayName=title.toStdString();
            }
            if(context.contains("projectMainMap")){
                const auto map=context.value("projectMainMap").toString().toStdString();
                require(!create&&map==m_manifest.mainMapId(),"PROJECT_MAIN_MAP_NOT_SCENE");next.manifest.mainMap=map;
            }
            if(context.contains("documentName"))next.context["documentName"]=context.value("documentName");
            next.manifest.schemaVersion=2;next.manifest.commitId=UiProjectStore::newKey().toStdString();
            // Release an older pending Android capture before a user explicitly
            // requests a fresh save. Retrying ack is a separate no-rewrite path.
            if(m_job)sendCancel();m_job=std::move(next);m_phase="capture";m_reason="PROJECT_CAPTURE_REQUESTED";m_message="Сохранение проекта…";
            m_timeout.start();emit changed();
            if(nativeScene){publishScene(UiProjectStore::payload(QString::fromStdString(m_nativeScene->id),"scene","Scene",QByteArray::fromStdString(m_nativeScene->encode())));return m_reason=="PROJECT_SAVED";}
            issue("project.scene.capture",{});return true;
        }catch(const solum::creator::ContractError& error){fail(QString::fromStdString(error.code));return false;}
        catch(...){fail("PROJECT_HOST_OPERATION_FAILED");return false;}
    }
    void issue(QString operation,QVariantMap arguments){
        require(bool(m_job),"PROJECT_REQUEST_MISSING");
        if(!busy())return;
        const auto requestId="project-"+UiProjectStore::newKey();m_job->request=requestId;
        for(auto it=m_job->context.cbegin();it!=m_job->context.cend();++it)arguments[it.key()]=it.value();
        arguments["op"]=operation;arguments["projectKey"]=m_job->key;arguments["requestId"]=requestId;
        emit commandRequested(QString::fromUtf8(QJsonDocument(QJsonObject::fromVariantMap(arguments)).toJson(QJsonDocument::Compact)));
    }
    void sendCancel(){if(!m_job||m_job->token.isEmpty())return;
        auto data=m_job->context;data["op"]="project.scene.cancel";data["projectKey"]=m_job->key;data["token"]=m_job->token;data["requestId"]="project-"+UiProjectStore::newKey();
        emit commandRequested(QString::fromUtf8(QJsonDocument(QJsonObject::fromVariantMap(data)).toJson(QJsonDocument::Compact)));}
    void captured(const QJsonObject& reply){
        auto token=reply.value("token").toString();require(QRegularExpression("^[0-9a-f-]{36}$").match(token).hasMatch(),"PROJECT_CAPTURE_TOKEN_INVALID");
        m_job->token=token;require(current(),"UI_WORKSPACE_SAVE_STALE");require(reply.value("documentId").toString()==m_job->context.value("documentId").toString(),"PROJECT_CAPTURE_IDENTITY_INVALID");
        const auto bytes=reply.value("bytes").toDouble(-1);require(std::isfinite(bytes)&&std::trunc(bytes)==bytes&&bytes>0&&bytes<=1048576,"PROJECT_RESOURCE_BYTE_BUDGET");
        const auto sha=reply.value("sha256").toString(),resourceId=reply.value("resourceId").toString();
        const auto expectedId="scene:"+UiProjectStore::hash(m_job->context.value("documentId").toString().toUtf8());
        require(resourceId==expectedId,"PROJECT_CAPTURE_IDENTITY_INVALID");
        publishScene(UiProjectStore::payload(resourceId,"scene",m_job->context.value("documentName","Scene").toString(),m_store->readPreparedBlob(m_job->key,sha,qint64(bytes))));
    }
    void publishScene(UiProjectStore::Payload scene){
        if(m_job->nativeScene)scene.descriptor.name=m_nativeScene->mapProfile=="meadow"?"Meadow":"Пустая карта";
        if(!m_job->manifest.mainMap.empty())require(m_job->manifest.mainMapId()==scene.descriptor.id,"PROJECT_MAIN_MAP_CHANGED");
        m_job->manifest.mainMap=scene.descriptor.id;
        std::vector<UiProjectStore::Payload> payloads;
        if(!m_job->expectedHash.isEmpty()){auto previous=m_store->read(m_job->key);require(previous.manifestHash==m_job->expectedHash,"PROJECT_MANIFEST_CONFLICT");payloads=std::move(previous.payloads);}
        // Updating the live scene must not silently rename the saved map.
        for(const auto& old:payloads)if(old.descriptor.role=="scene"&&old.descriptor.id==scene.descriptor.id)scene.descriptor.name=old.descriptor.name;
        auto replace=[&](UiProjectStore::Payload value){
            payloads.erase(std::remove_if(payloads.begin(),payloads.end(),[&](const auto& old){return old.descriptor.id==value.descriptor.id
                ||(value.descriptor.role=="scene"&&old.descriptor.role=="scene");}),payloads.end());payloads.push_back(std::move(value));};
        replace(std::move(scene));
        std::set<QString> documentIds;
        for(const auto& row:m_job->cohort.entries()){
            require(documentIds.insert(row.snapshot.documentId()).second,"PROJECT_DOCUMENT_ID_CONFLICT");
            replace(UiProjectStore::payload(row.snapshot.documentId(),"blueprint.authoring",row.ref,row.snapshot.authoring()));
            replace(UiProjectStore::payload(row.snapshot.documentId()+":layout","blueprint.layout",row.ref,row.snapshot.layout()));}
        const auto result=m_store->commit(m_job->key,m_job->manifest,payloads,m_job->expectedHash,[this]{return current();},[](const QString&){return false;});
        if(!result.published){fail(result.reason);return;}
        // Publication happened. Any error from here must be pending, never a rollback.
        m_job->published=true;m_job->publishedHash=result.manifestHash;
        m_job->manifest.resources.clear();for(const auto& value:payloads)m_job->manifest.resources.push_back(value.descriptor);
        m_key=m_job->key;m_hash=result.manifestHash;m_manifest=m_job->manifest;
        if(!m_job->nativeScene)m_nativeScene.reset();
        refreshProjects();
        for(const auto& row:m_job->cohort.entries())m_job->files.push_back({row.ref,m_store->blobPath(m_key,UiProjectStore::hash(row.snapshot.authoring())),m_store->blobPath(m_key,UiProjectStore::hash(row.snapshot.layout()))});
        issueAck();
    }
    void issueAck(){m_phase="ack";m_reason="PROJECT_COMMITTED_ACK_PENDING";m_message="Подтверждение сохранения…";m_timeout.start();emit changed();
        if(m_job->nativeScene){acknowledged(QJsonObject{{"token",m_job->token},{"manifestSha256",m_job->publishedHash}});return;}
        issue("project.scene.ack",{{"token",m_job->token},{"manifestSha256",m_job->publishedHash}});}
    void acknowledged(const QJsonObject& reply){
        require(reply.value("token").toString()==m_job->token&&reply.value("manifestSha256").toString()==m_job->publishedHash,"PROJECT_ACK_IDENTITY_INVALID");
        require(current(),"PROJECT_CURRENT_GRAPHS_CHANGED_AFTER_COMMIT");
        // The manifest still has to be the one acknowledged, not a newer writer.
        require(m_store->read(m_job->key).manifestHash==m_job->publishedHash,"PROJECT_MANIFEST_CONFLICT");
        const auto sources=checkpointSources(m_key,m_manifest);
        m_workspace->acknowledgeDocuments(m_job->cohort,m_job->files,&sources);m_timeout.stop();m_job.reset();
        m_phase="idle";m_reason="PROJECT_SAVED";m_message="Проект сохранён";emit changed();emit finished(true,m_message);
    }
    void fail(QString reason){if(m_job&&m_job->published){pending(std::move(reason));return;}sendCancel();m_timeout.stop();m_job.reset();m_phase="idle";
        m_reason=std::move(reason);m_message="Проект не сохранён. Изменения оставлены.";emit changed();emit finished(false,m_message);}
    void pending(QString reason){m_timeout.stop();m_phase="pending";m_reason=std::move(reason);
        m_message="Копия проекта записана. Текущие изменения ещё не подтверждены.";emit changed();emit finished(false,m_message);}
    std::unique_ptr<UiProjectStore> m_store;QPointer<UiGameplayWorkspace> m_workspace;QTimer m_timeout;
    QPointer<UiFileBrowser> m_browser;std::unique_ptr<OpenJob> m_open;
    QString m_key,m_hash,m_phase="idle",m_reason="PROJECT_IDLE",m_message;UiProjectStore::Manifest m_manifest;std::optional<Job> m_job;
    QVariantList m_projects;QString m_listGeneration,m_listReason="PROJECT_LIST_IDLE";int m_nextOffset=-1;bool m_listTruncated=false;
    int m_projectCount=0;qint64 m_checkpointBytes=-1;
    bool m_homePresented=false;
    std::optional<solum::creator::SceneDocument> m_nativeScene;
};
