#pragma once
#include "UiGameplayDocument.h"
#include <QDir>
#include <QFileInfo>
#include <QQmlEngine>
#include <QSignalBlocker>
#include <QPointer>
#include <memory>
#include <set>
#include <QCryptographicHash>

// Bounded editor document handles, not a second Program/VM/history owner.
// Each file is edited by the same UiGameplayDocument implementation.
class UiGameplayWorkspace final : public QObject {
    Q_OBJECT
    Q_PROPERTY(UiGameplayDocument* active READ active NOTIFY changed)
    Q_PROPERTY(QString activeRef READ activeRef NOTIFY changed)
    Q_PROPERTY(QVariantList documents READ documents NOTIFY changed)
    Q_PROPERTY(QString reason READ reason NOTIFY changed)
    Q_PROPERTY(QVariantList resources READ resources NOTIFY resourcesChanged)
public:
    struct PreparedEntry final {QString ref;QPointer<UiGameplayDocument> document;UiGameplayDocument::PreparedDocument snapshot;};
    class PreparedDocuments final {
    public:const std::vector<PreparedEntry>& entries()const{return m_entries;}
    private:friend class UiGameplayWorkspace;QString m_owner;quint64 m_topology=0;std::vector<PreparedEntry> m_entries;
    };
    struct SavedFiles final {QString ref,authoring,layout,sourceId,authoringHash,layoutHash;};
    // Host-only Open admission. Candidates are ordinary existing documents,
    // invisible to QML until the enclosing scene transaction can commit.
    class PreparedOpen final {
        friend class UiGameplayWorkspace;
        struct Candidate {SavedFiles files;std::unique_ptr<UiGameplayDocument> document;QByteArray source,layout;};
        QString owner,root;PreparedDocuments previous;std::vector<Candidate> candidates;std::map<QString,SavedFiles> sources;
    };
    UiGameplayWorkspace(QString root,UiGameplayDocument* initial,QObject* parent=nullptr)
        :QObject(parent),m_root(QFileInfo(root).canonicalFilePath()),m_default(initial),m_active(initial){
        m_entries.push_back({"Blueprint.json",initial,{}});watch(initial);refreshResources();
    }
    UiGameplayDocument* active()const{return m_active;}
    QString activeRef()const{for(const auto& row:m_entries)if(row.document==m_active)return row.ref;return {};}
    QString reason()const{return m_reason;}
    QString root()const{return m_root;}
    QVariantList resources()const{return m_resources;}
    PreparedOpen prepareOpen(QString root,const std::vector<SavedFiles>& files,QString disposition){
        solum::creator::require(QThread::currentThread()==thread(),"UI_WORKSPACE_OPEN_WRONG_THREAD");
        solum::creator::require(!m_openBackup,"UI_WORKSPACE_OPEN_ACTIVE");
        solum::creator::require(disposition=="clean"||disposition=="discard","UI_WORKSPACE_OPEN_POLICY");
        solum::creator::require(files.size()<=128,"UI_WORKSPACE_OPEN_BUDGET");
        const QFileInfo directory(root);
        solum::creator::require(directory.isDir()&&!directory.isSymLink(),"UI_WORKSPACE_OPEN_ROOT_INVALID");
        PreparedOpen value;value.root=directory.canonicalFilePath();value.owner=m_owner;
        solum::creator::require(!value.root.isEmpty()&&!(m_active&&m_active->previewActive()),"UI_WORKSPACE_OPEN_NOT_READY");
        for(const auto& row:m_entries)solum::creator::require(disposition=="discard"||!row.document->dirty(),"UI_WORKSPACE_OPEN_DIRTY");
        value.previous=prepareDocuments();
        value.sources=validatedSources(value.root,files);
        std::set<QString> refs,identities;
        for(const auto& item:files){
            if(value.candidates.size()==8)break; // Other checkpoint sources stay CLOSED, not dropped.
            const auto path=resolveAtRoot(value.root,item.ref);
            solum::creator::require(!path.isEmpty()&&item.ref.endsWith(".json")&&!item.ref.endsWith(".layout.json")
                &&!item.ref.endsWith(".authoring.json")&&refs.insert(item.ref).second,"UI_WORKSPACE_OPEN_REFERENCE_INVALID");
            auto source=readOpenFile(item.authoring),layout=readOpenFile(item.layout);
            validateSourceBytes(item,source,layout);
            auto document=std::make_unique<UiGameplayDocument>(path,nullptr,item.authoring,item.layout);
            solum::creator::require(document->ready(),document->reason().toStdString().c_str());
            const auto id=document->prepareDocument().documentId();
            solum::creator::require(identities.insert(id).second&&(item.sourceId.isEmpty()||item.sourceId==id),"PROJECT_DOCUMENT_ID_CONFLICT");
            value.candidates.push_back({item,std::move(document),std::move(source),std::move(layout)});
        }
        return value;
    }
    bool preparedOpenCurrent(const PreparedOpen& value)const{
        if(QThread::currentThread()!=thread()||value.owner!=m_owner
            ||!preparedCurrent(value.previous)||(m_active&&m_active->previewActive()))return false;
        if(QFileInfo(value.root).isSymLink()||QFileInfo(value.root).canonicalFilePath()!=value.root)return false;
        try{for(const auto& row:value.candidates){
            if(resolveAtRoot(value.root,row.files.ref).isEmpty()||readOpenFile(row.files.authoring)!=row.source
                ||readOpenFile(row.files.layout)!=row.layout)return false;
        }}catch(const solum::creator::ContractError&){return false;}
        return true;
    }
    // No scene loading here. Caller commits only after Android admission and
    // browser scope preparation; failed preparation never destroys old history.
    void activateOpen(PreparedOpen&& value,bool retainPrevious=false){
        solum::creator::require(QThread::currentThread()==thread(),"UI_WORKSPACE_OPEN_WRONG_THREAD");
        solum::creator::require(!m_openBackup,"UI_WORKSPACE_OPEN_ACTIVE");
        solum::creator::require(preparedOpenCurrent(value),"UI_WORKSPACE_OPEN_STALE");
        auto backup=std::make_unique<OpenBackup>();backup->root=m_root;backup->active=m_active;backup->projectScope=m_projectScope;backup->sources=m_savedSources;
        std::vector<Entry> next;next.reserve(value.candidates.size());
        for(auto& row:value.candidates){auto* document=row.document.get();
            document->requireProjectSave();
            document->setParent(this);QQmlEngine::setObjectOwnership(document,QQmlEngine::CppOwnership);
            watch(document);next.push_back({row.files.ref,document,std::move(row.document)});}
        backup->entries=std::move(m_entries);m_entries=std::move(next);m_root=std::move(value.root);
        m_active=m_entries.empty()?nullptr:m_entries.front().document;m_projectScope=true;m_savedSources=std::move(value.sources);++m_topology;m_reason.clear();value.owner.clear();
        // QML may still hold the previous active pointer until changed is handled.
        // Disconnect first: later emissions must not look like new project edits.
        for(auto& row:backup->entries)if(row.document)disconnect(row.document,nullptr,this,nullptr);
        if(retainPrevious){backup->admitted=prepareDocuments();m_openBackup=std::move(backup);}
        else releaseEntries(backup->entries);
        refreshResources();emit changed();
    }
    bool openRetained()const{return bool(m_openBackup);}
    bool canRollbackOpen()const{return QThread::currentThread()==thread()&&m_openBackup&&preparedCurrent(m_openBackup->admitted);}
    void finishOpen(){
        solum::creator::require(QThread::currentThread()==thread(),"UI_WORKSPACE_OPEN_WRONG_THREAD");
        solum::creator::require(bool(m_openBackup),"UI_WORKSPACE_OPEN_NOT_ACTIVE");
        // Confirmation preserves edits made in the NEW project; it never acks or
        // cleans them. Only the old handles can now be released.
        releaseEntries(m_openBackup->entries);m_openBackup.reset();
    }
    void rollbackOpen(){
        solum::creator::require(QThread::currentThread()==thread(),"UI_WORKSPACE_OPEN_WRONG_THREAD");
        solum::creator::require(canRollbackOpen(),"UI_WORKSPACE_OPEN_ROLLBACK_STALE");
        auto discarded=std::move(m_entries);m_entries=std::move(m_openBackup->entries);
        m_root=std::move(m_openBackup->root);m_active=m_openBackup->active;m_projectScope=m_openBackup->projectScope;
        m_savedSources=std::move(m_openBackup->sources);
        ++m_topology;m_reason.clear();m_openBackup.reset();
        for(auto& row:m_entries)watch(row.document);
        releaseEntries(discarded);refreshResources();emit changed();
    }
    // Host-only batch over existing document handles, never a second graph store.
    // No standalone save or dirty clear during capture; the coordinator publishes
    // the enclosing manifest before ack. Membership/lifetimes and all revisions
    // must still match, not just whichever tab happens to be active.
    PreparedDocuments prepareDocuments(){
        solum::creator::require(QThread::currentThread()==thread(),"UI_WORKSPACE_SAVE_WRONG_THREAD");
        PreparedDocuments result;result.m_owner=m_owner;result.m_topology=m_topology;
        for(const auto& row:m_entries)result.m_entries.push_back({row.ref,QPointer<UiGameplayDocument>(row.document),row.document->prepareDocument()});
        return result;
    }
    bool preparedCurrent(const PreparedDocuments& value)const{
        if(QThread::currentThread()!=thread()||value.m_owner!=m_owner||value.m_topology!=m_topology||value.m_entries.size()!=m_entries.size())return false;
        for(std::size_t i=0;i<m_entries.size();++i){const auto& row=value.m_entries[i];
            if(!row.document||row.ref!=m_entries[i].ref||row.document.data()!=m_entries[i].document||!row.document->preparedCurrent(row.snapshot))return false;}
        return true;
    }
    void acknowledgeDocuments(const PreparedDocuments& value,const std::vector<SavedFiles>& files,const std::vector<SavedFiles>* checkpointSources=nullptr){
        solum::creator::require(QThread::currentThread()==thread(),"UI_WORKSPACE_SAVE_WRONG_THREAD");
        solum::creator::require(preparedCurrent(value),"UI_WORKSPACE_SAVE_STALE");
        solum::creator::require(files.size()==value.m_entries.size(),"UI_WORKSPACE_SAVE_MEMBERSHIP");
        auto nextSources=validatedSources(m_root,checkpointSources?*checkpointSources:files);
        for(std::size_t i=0;i<files.size();++i){
            solum::creator::require(files[i].ref==value.m_entries[i].ref,"UI_WORKSPACE_SAVE_MEMBERSHIP");
            value.m_entries[i].document->validatePreparedDocument(value.m_entries[i].snapshot,files[i].authoring,files[i].layout);}
        // Preflight EVERY participant, then suppress reentrant presentation until
        // all acks finish. No Qt objects may be called from the Android owner thread.
        QSignalBlocker workspaceSignals(this);
        std::exception_ptr error;
        {std::vector<std::unique_ptr<QSignalBlocker>> blockers;
            for(const auto& row:value.m_entries)blockers.push_back(std::make_unique<QSignalBlocker>(row.document.data()));
            try{for(std::size_t i=0;i<files.size();++i)value.m_entries[i].document->acknowledgePreparedDocument(value.m_entries[i].snapshot,files[i].authoring,files[i].layout);}
            catch(...){error=std::current_exception();}}
        if(!error){m_projectScope=true;m_savedSources=std::move(nextSources);refreshResources();for(const auto& row:value.m_entries)row.document->requireProjectSave();}
        for(const auto& row:value.m_entries)if(row.document)emit row.document->changed();
        workspaceSignals.unblock();emit resourcesChanged();emit changed();
        if(error)std::rethrow_exception(error);
    }
    QVariantList documents()const{
        QVariantList rows;for(const auto& row:m_entries)rows.push_back(QVariantMap{{"ref",row.ref},{"title",QFileInfo(row.ref).completeBaseName()},{"dirty",row.document->dirty()}});
        return rows;
    }
    Q_INVOKABLE bool select(QString ref){if(m_openBackup)return refuse("UI_WORKSPACE_OPEN_ACTIVE");if(m_active&&m_active->previewActive()&&ref!=activeRef())return refuse("GAME_UI_PREVIEW_ACTIVE");for(const auto& row:m_entries)if(row.ref==ref){m_active=row.document;m_reason.clear();emit changed();return true;}return refuse("UI_DOCUMENT_NOT_OPEN");}
    Q_INVOKABLE bool openFile(QString ref){
        if(m_openBackup)return refuse("UI_WORKSPACE_OPEN_ACTIVE");
        ref=QDir::cleanPath(ref);
        if(ref.endsWith(".authoring.json")){ref.chop(QString(".authoring.json").size());ref+=".json";}
        for(const auto& row:m_entries)if(row.ref==ref)return select(ref);
        auto saved=m_savedSources.find(ref);
        if(saved!=m_savedSources.end())return add(ref,resolve(ref),false,&saved->second);
        const auto path=resolve(ref);if(path.isEmpty()||!ref.endsWith(".json")||ref.endsWith(".layout.json")
            ||(!QFileInfo::exists(path)&&!QFileInfo::exists(path+".authoring.json")))return refuse("UI_DOCUMENT_NOT_FOUND");
        return add(ref,path,false);
    }
    bool referencesFolder(const QString& folder)const{
        const auto prefix=folder+"/";
        for(const auto& row:m_entries)if(row.ref.startsWith(prefix))return true;
        for(const auto& row:m_savedSources)if(row.first.startsWith(prefix))return true;
        return false;
    }
    Q_INVOKABLE bool create(QString name,QString folder=QString()){
        if(m_openBackup)return refuse("UI_WORKSPACE_OPEN_ACTIVE");
        name=name.trimmed();
        if(!QRegularExpression("^[\\p{L}\\p{N}_ -]{1,64}$").match(name).hasMatch())return refuse("UI_DOCUMENT_NAME_INVALID");
        const QString ref=(folder.isEmpty()?QString():folder+"/")+name+".json",path=resolve(ref);
        if(path.isEmpty()||QFileInfo::exists(path)||QFileInfo::exists(path+".authoring.json"))return refuse("UI_DOCUMENT_EXISTS");
        for(const auto& row:m_entries)if(row.ref==ref)return refuse("UI_DOCUMENT_EXISTS");
        if(m_savedSources.count(ref))return refuse("UI_DOCUMENT_EXISTS");
        return add(ref,path,true);
    }
    Q_INVOKABLE bool createRotation(QString name,QString folder=QString()){
        QSignalBlocker workspaceSignals(this);
        if(!create(name,folder)){workspaceSignals.unblock();emit changed();return false;}auto* doc=m_active;
        QSignalBlocker documentSignals(doc);
        // Author a normal graph using the same validated operations as the editor.
        // No rotation behaviour is implemented in this factory or in the renderer.
        bool ok=doc->setVariable("value","angle","float","0",true,false)
            &&doc->setVariable("","speed","float","90",false,true)
            &&doc->addEvent("Tick",true,{"float"})
            &&doc->addNode("Read",280,70,"speed")&&doc->addNode("Multiply",510,70)
            &&doc->addNode("Read",280,270,"angle")&&doc->addNode("Add",740,140)
            &&doc->addNode("Write",970,140,"angle")
            &&doc->link("n0:exec.0","n2:exec.in")&&doc->link("n2:exec.next","n3:exec.in")
            &&doc->link("n3:exec.next","n4:exec.in")&&doc->link("n4:exec.next","n5:exec.in")
            &&doc->link("n5:exec.next","n6:exec.in")&&doc->link("n6:exec.next","n1:exec.in")
            &&doc->link("n0:input.0","n3:arg.0")&&doc->link("n2:value","n3:arg.1")
            &&doc->link("n3:value","n5:arg.0")&&doc->link("n4:value","n5:arg.1")
            &&doc->link("n5:value","n6:arg.0");
        documentSignals.unblock();workspaceSignals.unblock();
        if(!ok)return refuse(doc->reason());emit changed();return true;
    }
    Q_INVOKABLE bool closeDocument(QString ref,QString disposition){
        if(m_openBackup)return refuse("UI_WORKSPACE_OPEN_ACTIVE");
        if(disposition!="save"&&disposition!="discard"&&disposition!="cancel")return refuse("UI_DOCUMENT_CLOSE_POLICY");
        if(disposition=="cancel")return false;
        for(auto it=m_entries.begin();it!=m_entries.end();++it)if(it->ref==ref){
            auto document=it->document;
            if(document->previewActive())return refuse("GAME_UI_PREVIEW_ACTIVE");
            if(document->dirty()){
                if(disposition=="cancel")return false;
                if(disposition=="save"&&!document->action("save"))return refuse(document->reason());
            }
            // Keep registered compatibility singleton alive, but release its old history.
            if(document==m_default&&!document->reloadSaved())return refuse(document->reason());
            auto release=std::move(it->owned);m_entries.erase(it);++m_topology;
            if(m_active==document)m_active=m_entries.empty()?nullptr:m_entries.front().document;
            m_reason.clear();refreshResources();emit changed();return true;
        }
        return refuse("UI_DOCUMENT_NOT_OPEN");
    }
signals:
    void changed();
    void resourcesChanged();
private:
    struct Entry {QString ref;UiGameplayDocument* document;std::unique_ptr<UiGameplayDocument> owned;};
    struct OpenBackup {QString root;UiGameplayDocument* active=nullptr;bool projectScope=false;
        std::vector<Entry> entries;PreparedDocuments admitted;std::map<QString,SavedFiles> sources;};
    static void validateSourceBytes(const SavedFiles& source,const QByteArray& authoring,const QByteArray& layout){
        auto digest=[](const QByteArray& bytes){return QString::fromLatin1(QCryptographicHash::hash(bytes,QCryptographicHash::Sha256).toHex());};
        solum::creator::require((source.authoringHash.isEmpty()||digest(authoring)==source.authoringHash)
            &&(source.layoutHash.isEmpty()||digest(layout)==source.layoutHash),"UI_DOCUMENT_CHECKPOINT_CORRUPT");
    }
    static std::map<QString,SavedFiles> validatedSources(const QString& root,const std::vector<SavedFiles>& files){
        solum::creator::require(files.size()<=128,"UI_WORKSPACE_OPEN_BUDGET");std::map<QString,SavedFiles> result;std::set<QString> ids;
        for(const auto& item:files){
            solum::creator::require(!resolveAtRoot(root,item.ref).isEmpty()&&item.ref.endsWith(".json")&&!item.ref.endsWith(".layout.json")
                &&!item.ref.endsWith(".authoring.json")&&result.emplace(item.ref,item).second,"UI_WORKSPACE_OPEN_REFERENCE_INVALID");
            solum::creator::require(item.sourceId.isEmpty()||ids.insert(item.sourceId).second,"PROJECT_DOCUMENT_ID_CONFLICT");
        }return result;
    }
    void refreshResources(){
        QVariantList next;std::set<QString> seen;
        auto add=[&](const QString& ref,const QString& id,bool saved){bool open=false;for(const auto& row:m_entries)open|=row.ref==ref;
            next.push_back(QVariantMap{{"ref",ref},{"name",QFileInfo(ref).completeBaseName()},{"sourceId",id},{"type","BLUEPRINT"},{"open",open},{"saved",saved}});seen.insert(ref);};
        for(const auto& row:m_savedSources)add(row.first,row.second.sourceId,true);
        for(const auto& row:m_entries)if(!seen.count(row.ref))add(row.ref,{},false);
        if(next!=m_resources){m_resources=std::move(next);emit resourcesChanged();}
    }
    void releaseEntries(std::vector<Entry>& entries){for(auto& row:entries)if(row.document){disconnect(row.document,nullptr,this,nullptr);
        if(row.owned)row.owned.release()->deleteLater();}entries.clear();}
    void watch(UiGameplayDocument* document){connect(document,&UiGameplayDocument::changed,this,[this]{emit changed();});}
    bool refuse(QString reason){m_reason=std::move(reason);emit changed();return false;}
    static QByteArray readOpenFile(const QString& path){
        const QFileInfo info(path);QFile file(path);
        solum::creator::require(!path.isEmpty()&&info.isFile()&&!info.isSymLink()&&file.open(QIODevice::ReadOnly)
            &&file.size()>0&&file.size()<=131072,"UI_WORKSPACE_OPEN_FILE_INVALID");
        auto raw=file.read(131073);solum::creator::require(raw.size()<=131072&&file.atEnd(),"UI_WORKSPACE_OPEN_FILE_INVALID");return raw;
    }
    QString resolve(QString ref)const{return resolveAtRoot(m_root,std::move(ref));}
    static QString resolveAtRoot(const QString& root,QString ref){
        if(root.isEmpty()||QDir::isAbsolutePath(ref)||ref.isEmpty()||ref.size()>256||ref.contains('\\')||QDir::cleanPath(ref)!=ref)return {};
        const QString path=QDir::cleanPath(QDir(root).filePath(ref));
        if(!path.startsWith(root+QDir::separator())||!QFileInfo(path).dir().exists())return {};
        const QString parent=QFileInfo(path).dir().canonicalPath();
        if(parent!=root&&!parent.startsWith(root+QDir::separator()))return {};
        for(const QString& suffix:QStringList{"",".authoring.json",".layout.json"}){
            const QFileInfo item(path+suffix);
            if(item.isSymLink()||(item.exists()&&!item.isFile()))return {};
        }
        return path;
    }
    bool add(QString ref,QString path,bool fresh,const SavedFiles* saved=nullptr){
        if(m_active&&m_active->previewActive())return refuse("GAME_UI_PREVIEW_ACTIVE");
        if(m_entries.size()>=8)return refuse("UI_DOCUMENT_BUDGET");
        if(path.isEmpty())return refuse("UI_DOCUMENT_NOT_FOUND");
        if(saved)try{validateSourceBytes(*saved,readOpenFile(saved->authoring),readOpenFile(saved->layout));}
            catch(const solum::creator::ContractError& error){return refuse(QString::fromStdString(error.code));}
        auto document=std::make_unique<UiGameplayDocument>(path,this,saved?saved->authoring:QString(),saved?saved->layout:QString());
        if(!document->ready())return refuse(document->reason());
        if(saved&&!saved->sourceId.isEmpty()&&document->prepareDocument().documentId()!=saved->sourceId)return refuse("PROJECT_DOCUMENT_ID_CONFLICT");
        if(m_projectScope)document->requireProjectSave();
        if(fresh)document->markUnsaved();
        auto ptr=document.get();QQmlEngine::setObjectOwnership(ptr,QQmlEngine::CppOwnership);watch(ptr);m_entries.push_back({ref,ptr,std::move(document)});++m_topology;m_active=ptr;m_reason.clear();refreshResources();emit changed();return true;
    }
    QString m_root,m_reason;UiGameplayDocument* m_default;UiGameplayDocument* m_active;std::vector<Entry> m_entries;bool m_projectScope=false;
    std::unique_ptr<OpenBackup> m_openBackup;
    std::map<QString,SavedFiles> m_savedSources;QVariantList m_resources;
    QString m_owner=QUuid::createUuid().toString(QUuid::WithoutBraces);quint64 m_topology=0;
};
