#pragma once
#include "UiGameplayDocument.h"
#include "UiProjectStore.h"
#include "UiGameplayWorkspace.h"
#include "UiFileBrowser.h"
#include <QSignalBlocker>
#include <stdexcept>
#include <thread>

// Runs in the real Qt/native harness, before the QML journey. No Android scene
// or installed-APK claim: only the scene participant is fault-injected here.
inline int checkPreparedProject(const QString& root){
    int checks=0;
    auto test=[&](bool ok,const char* why){++checks;if(!ok)throw std::runtime_error(why);};
    auto rejects=[&](auto call,const char* reason){try{call();}catch(const solum::creator::ContractError& error){test(error.code==reason,reason);return;}throw std::runtime_error("PREPARED_EXPECTED_REJECT");};
    auto write=[&](const QString& path,const QByteArray& bytes){QSaveFile file(path);test(file.open(QIODevice::WriteOnly)&&file.write(bytes)==bytes.size()&&file.commit(),"prepared fixture write");};
    test(QDir().mkpath(root+"/projects"),"prepared project root");
    UiProjectStore store(root+"/projects");
    UiGameplayDocument one(root+"/one.json"),two(root+"/two.json"),foreign(root+"/foreign.json");
    test(one.addNode("Number",300,80)&&one.number("n2",17),"first source edit");
    test(one.setNodeProperty("n2","caption",QString::fromUtf8("Сила")),"saved layout caption");
    test(two.addNode("Integer",300,80)&&two.setNodeProperty("n2","literal",QString("9223372036854775807")),"second exact integer source");
    const auto before=one.snapshot();
    const auto first=one.prepareDocument(),second=two.prepareDocument();
    test(one.dirty()&&two.dirty()&&one.snapshot()==before,"preparation changes no dirty history or revision");
    test(one.preparedCurrent(first)&&two.preparedCurrent(second),"prepared owner guards");
    test(first.executable().isEmpty(),"project capture does not compile unused runtime cache");
    auto mutated=first.authoring();mutated[0]='X';
    test(first.authoring()[0]!='X',"prepared bytes immutable via detached copy");
    test(first.documentId()!=second.documentId(),"real stable document identities");
    rejects([&]{foreign.acknowledgePreparedDocument(first,"missing","missing");},"GAME_UI_SAVE_FOREIGN_OR_SUPERSEDED");
    const auto key=UiProjectStore::newKey();UiProjectStore::Manifest manifest;
    manifest.projectId="project:"+key.toStdString();manifest.displayName="Prepared";
    manifest.createdAt="2026-11-16T00:00:00Z";manifest.createdBy="editor";manifest.commitId="commit:prepared";manifest.revision=1;
    const auto scene=UiProjectStore::payload("scene:test","scene","Laboratory","{\"sceneParticipant\":\"FAULT_INJECTION\"}");
    std::vector<UiProjectStore::Payload> payloads{scene,
        UiProjectStore::payload(first.documentId(),"blueprint.authoring","Первый.json",first.authoring()),
        UiProjectStore::payload(first.documentId()+":layout","blueprint.layout","Первый.json",first.layout()),
        UiProjectStore::payload(second.documentId(),"blueprint.authoring","Второй.json",second.authoring()),
        UiProjectStore::payload(second.documentId()+":layout","blueprint.layout","Второй.json",second.layout())};
    auto current=[&]{return one.preparedCurrent(first)&&two.preparedCurrent(second);};
    int acknowledgements=0;QString sourceOne,layoutOne,sourceTwo,layoutTwo;
    auto acknowledge=[&](const QString& scenePath){
        ++acknowledgements;const auto dir=QFileInfo(scenePath).dir();
        auto path=[&](const QByteArray& bytes){return dir.filePath(UiProjectStore::hash(bytes)+".bin");};
        sourceOne=path(first.authoring());layoutOne=path(first.layout());sourceTwo=path(second.authoring());layoutTwo=path(second.layout());
        QSignalBlocker blockOne(&one),blockTwo(&two);
        one.acknowledgePreparedDocument(first,sourceOne,layoutOne);
        two.acknowledgePreparedDocument(second,sourceTwo,layoutTwo);return true;
    };
    // Failed enclosing commit must not call any document ack or clear dirty.
    int guards=0;auto failed=store.commit(key,manifest,payloads,{},[&]{return ++guards<2&&current();},acknowledge);
    test(!failed.published&&failed.reason=="PROJECT_OWNER_STALE"&&acknowledgements==0&&one.dirty()&&two.dirty(),"failed project preserves both dirty owners");
    const auto saved=store.commit(key,manifest,payloads,{},current,acknowledge);
    test(saved.published&&saved.acknowledged&&acknowledgements==1&&!one.dirty()&&!two.dirty(),"actual two-owner project commit ack");
    const auto reopened=store.read(key);
    test(reopened.payloads.size()==5&&reopened.payloads[1].bytes==first.authoring()&&reopened.payloads[4].bytes==second.layout(),"real project source layout reopen");
    one.acknowledgePreparedDocument(first,sourceOne,layoutOne);
    test(!one.dirty(),"ack idempotent");
    test(one.number("n2",99)&&one.dirty(),"edit after project commit");
    rejects([&]{one.acknowledgePreparedDocument(first,sourceOne,layoutOne);},"GAME_UI_SAVE_STALE");
    test(one.reloadSaved()&&!one.dirty(),"discard reads immutable project anchor");
    const auto reloaded=one.prepareDocument();
    test(reloaded.authoring()==first.authoring()&&reloaded.layout()==first.layout(),"discard restores exact source and presentation");
    test(!one.action("save")&&one.reason()=="GAME_UI_PROJECT_SAVE_REQUIRED","project owner cannot bypass enclosing save");
    UiGameplayDocument opened(root+"/not-a-local-copy.json",nullptr,sourceTwo,layoutTwo);
    test(opened.ready()&&!opened.dirty()&&opened.prepareDocument().authoring()==second.authoring(),"construct from actual project files");
    // Tampering is rejected before dirty is cleared, even with a live source.
    test(one.number("n2",23),"new prepared state");const auto pending=one.prepareDocument();
    write(root+"/pending-source",pending.authoring());write(root+"/pending-layout","{}");
    rejects([&]{one.acknowledgePreparedDocument(pending,root+"/pending-source",root+"/pending-layout");},"GAME_UI_SAVE_BYTES_MISMATCH");
    test(one.dirty(),"bad saved bytes cannot clean owner");
    write(root+"/pending-layout",pending.layout());one.acknowledgePreparedDocument(pending,root+"/pending-source",root+"/pending-layout");
    rejects([&]{one.acknowledgePreparedDocument(first,sourceOne,layoutOne);},"GAME_UI_SAVE_FOREIGN_OR_SUPERSEDED");
    // Existing standalone Save now executes exactly this protocol too.
    UiGameplayDocument local(root+"/standalone.json");
    test(local.addNode("Number",300,80)&&local.number("n2",47)&&local.action("save")&&!local.dirty(),"legacy save through prepare write ack");
    const auto localSaved=local.prepareDocument();test(local.number("n2",81)&&local.reloadSaved(),"legacy reload");
    test(local.prepareDocument().authoring()==localSaved.authoring(),"legacy same source");
    test(local.addNode("Multiply",600,80)&&local.action("save")&&!local.dirty(),"unfinished authoring saves");
    test(local.prepareDocument(true).executable().isEmpty(),"unfinished authoring never gets stale compiled bytes");
    // Bounded whole-workspace capture, not active-tab-only save. All owner file
    // checks precede any dirty clearing, and closed/deleted handles fail closed.
    UiGameplayDocument base(root+"/Blueprint.json");UiGameplayWorkspace workspace(root,&base);
    test(base.addNode("Number",310,80)&&workspace.create("Additional"),"workspace fixture");
    auto* extra=workspace.active();test(extra->addNode("Number",320,90),"second workspace edit");
    auto cohort=workspace.prepareDocuments();
    test(cohort.entries().size()==2&&workspace.preparedCurrent(cohort)&&base.dirty()&&extra->dirty(),"whole workspace immutable capture");
    test(workspace.select("Blueprint.json")&&workspace.preparedCurrent(cohort),"tab selection does not invalidate membership");
    test(extra->number("n2",4)&&!workspace.preparedCurrent(cohort),"inactive document change invalidates cohort");
    rejects([&]{workspace.acknowledgeDocuments(cohort,{});},"UI_WORKSPACE_SAVE_STALE");
    cohort=workspace.prepareDocuments();std::vector<UiGameplayWorkspace::SavedFiles> files;
    for(std::size_t i=0;i<cohort.entries().size();++i){const auto& row=cohort.entries()[i];
        const auto source=root+"/cohort-"+QString::number(i)+"-source",layout=root+"/cohort-"+QString::number(i)+"-layout";
        write(source,row.snapshot.authoring());write(layout,row.snapshot.layout());files.push_back({row.ref,source,layout});}
    auto wrong=files;wrong[1].ref="other.json";
    rejects([&]{workspace.acknowledgeDocuments(cohort,wrong);},"UI_WORKSPACE_SAVE_MEMBERSHIP");
    test(base.dirty()&&extra->dirty(),"membership refusal clears no dirty owner");
    write(files[1].layout,"{}");
    rejects([&]{workspace.acknowledgeDocuments(cohort,files);},"GAME_UI_SAVE_BYTES_MISMATCH");
    test(base.dirty()&&extra->dirty(),"late participant preflight protects first owner");
    write(files[1].layout,cohort.entries()[1].snapshot.layout());
    int consistentSignals=0;bool noPartialSignals=true;
    auto connection=QObject::connect(&base,&UiGameplayDocument::changed,[&]{++consistentSignals;noPartialSignals=noPartialSignals&&!base.dirty()&&!extra->dirty();});
    workspace.acknowledgeDocuments(cohort,files);QObject::disconnect(connection);
    test(!base.dirty()&&!extra->dirty()&&consistentSignals==1&&noPartialSignals,"batch ack exposes no partially clean presentation");
    auto closing=workspace.prepareDocuments();
    test(workspace.closeDocument("Additional.json","discard")&&!closing.entries()[1].document&&!workspace.preparedCurrent(closing),"closed QObject lifetime invalidates capture");
    rejects([&]{workspace.acknowledgeDocuments(closing,files);},"UI_WORKSPACE_SAVE_STALE");
    UiGameplayWorkspace unrelated(root,&foreign);
    test(!unrelated.preparedCurrent(workspace.prepareDocuments()),"foreign workspace capture rejected");
    const auto threadCapture=workspace.prepareDocuments();bool documentThreadRejected=false,workspaceThreadRejected=false,foreignGuards=false;
    std::thread worker([&]{
        try{one.prepareDocument();}catch(const solum::creator::ContractError& error){documentThreadRejected=error.code=="GAME_UI_SAVE_WRONG_THREAD";}
        try{workspace.prepareDocuments();}catch(const solum::creator::ContractError& error){workspaceThreadRejected=error.code=="UI_WORKSPACE_SAVE_WRONG_THREAD";}
        foreignGuards=!one.preparedCurrent(pending)&&!workspace.preparedCurrent(threadCapture);
    });worker.join();
    test(documentThreadRejected&&workspaceThreadRejected&&foreignGuards,"Android foreign-thread calls fail closed before reading owner state");
    // Saved-project Open stages the complete document cohort before replacing
    // any visible pointer/root/history. This is Qt admission, not world Open.
    test(QDir().mkpath(root+"/opened"),"open workspace root");
    const std::vector<UiGameplayWorkspace::SavedFiles> openFiles{{"Первый.json",sourceOne,layoutOne},{"Второй.json",sourceTwo,layoutTwo}};
    auto oldActive=workspace.active();const auto oldSnapshot=oldActive->snapshot();
    rejects([&]{workspace.prepareOpen(root+"/opened",openFiles,"save");},"UI_WORKSPACE_OPEN_POLICY");
    auto staged=workspace.prepareOpen(root+"/opened",openFiles,"clean");
    test(workspace.active()==oldActive&&workspace.active()->snapshot()==oldSnapshot&&workspace.root()==QFileInfo(root).canonicalFilePath(),"staging preserves current root owners and history");
    test(workspace.preparedOpenCurrent(staged),"full admitted candidate is current");
    test(oldActive->number("n2",8),"edit during scene open wait");
    test(!workspace.preparedOpenCurrent(staged),"late edit invalidates prepared Open");
    rejects([&]{workspace.activateOpen(std::move(staged));},"UI_WORKSPACE_OPEN_STALE");
    rejects([&]{workspace.prepareOpen(root+"/opened",openFiles,"clean");},"UI_WORKSPACE_OPEN_DIRTY");
    test(workspace.active()==oldActive&&oldActive->dirty(),"failed activation preserves edits");
    rejects([&]{workspace.prepareOpen(root+"/absent",openFiles,"discard");},"UI_WORKSPACE_OPEN_ROOT_INVALID");
    auto duplicate=openFiles;duplicate[1].ref=duplicate[0].ref;
    rejects([&]{workspace.prepareOpen(root+"/opened",duplicate,"discard");},"UI_WORKSPACE_OPEN_REFERENCE_INVALID");
    duplicate=openFiles;duplicate[1].authoring=sourceOne;duplicate[1].layout=layoutOne;
    rejects([&]{workspace.prepareOpen(root+"/opened",duplicate,"discard");},"PROJECT_DOCUMENT_ID_CONFLICT");
    duplicate=openFiles;duplicate[0].ref="../escape.json";
    rejects([&]{workspace.prepareOpen(root+"/opened",duplicate,"discard");},"UI_WORKSPACE_OPEN_REFERENCE_INVALID");
    write(root+"/invalid-layout","{}");duplicate=openFiles;duplicate[1].layout=root+"/invalid-layout";
    rejects([&]{workspace.prepareOpen(root+"/opened",duplicate,"discard");},"GAME_UI_PROJECT_LAYOUT_INVALID");
    test(workspace.active()==oldActive&&oldActive->dirty(),"late candidate failure discards no previous owner");
    staged=workspace.prepareOpen(root+"/opened",openFiles,"discard");
    write(layoutTwo,"{}");test(!workspace.preparedOpenCurrent(staged),"saved blob mutation invalidates admitted Open");
    write(layoutTwo,second.layout());test(workspace.preparedOpenCurrent(staged),"identical restored bytes retain admission");
    bool openThreadRejected=false;
    std::thread openWorker([&]{try{workspace.prepareOpen(root+"/opened",openFiles,"discard");}
        catch(const solum::creator::ContractError& error){openThreadRejected=error.code=="UI_WORKSPACE_OPEN_WRONG_THREAD";}});openWorker.join();
    test(openThreadRejected,"Open requires Qt owner thread");
    int openSignals=0;bool coherentOpen=true;
    auto openConnection=QObject::connect(&workspace,&UiGameplayWorkspace::changed,[&]{++openSignals;
        coherentOpen=coherentOpen&&workspace.documents().size()==2&&workspace.root()==QFileInfo(root+"/opened").canonicalFilePath()
            &&workspace.active()!=oldActive&&!workspace.active()->dirty();});
    workspace.activateOpen(std::move(staged));QObject::disconnect(openConnection);
    test(openSignals==1&&coherentOpen,"single signal sees complete project document/root activation");
    test(workspace.active()->prepareDocument().authoring()==first.authoring(),"Open retains first real source and stable ID");
    test(workspace.select("Второй.json")&&workspace.active()->prepareDocument().authoring()==second.authoring(),"Open retains second source and exact integer");
    test(workspace.closeDocument("Первый.json","discard"),"project document closes within scoped workspace");
    test(workspace.closeDocument("Второй.json","discard")&&!workspace.active()&&workspace.documents().isEmpty(),"last project tab closes to genuinely absent owner not foreign singleton");
    test(!workspace.preparedOpenCurrent(staged),"consumed admission cannot activate twice");
    test(workspace.create("NewProjectAsset")&&workspace.activeRef()=="NewProjectAsset.json","new graph uses switched root");
    test(!workspace.active()->action("save")&&workspace.active()->reason()=="GAME_UI_PROJECT_SAVE_REQUIRED"
        &&!QFileInfo::exists(root+"/opened/NewProjectAsset.json.authoring.json")
        &&!QFileInfo::exists(root+"/NewProjectAsset.json.authoring.json"),"fresh project asset cannot bypass enclosing checkpoint");
    test(QDir().mkpath(root+"/retained"),"retained candidate root");
    auto* previousOwner=workspace.active();const auto previousSnapshot=previousOwner->snapshot();const auto previousRoot=workspace.root();
    auto retained=workspace.prepareOpen(root+"/retained",openFiles,"discard");workspace.activateOpen(std::move(retained),true);
    test(workspace.openRetained()&&workspace.canRollbackOpen()&&workspace.active()!=previousOwner,"old QObject cohort retained during scene confirmation");
    test(!workspace.create("BlockedWhileOpening")&&workspace.reason()=="UI_WORKSPACE_OPEN_ACTIVE","no topology changes during project handshake");
    workspace.rollbackOpen();test(workspace.active()==previousOwner&&workspace.root()==previousRoot
        &&workspace.active()->snapshot()==previousSnapshot&&!workspace.openRetained(),"rollback restores actual unsaved owner and history not reconstructed files");
    retained=workspace.prepareOpen(root+"/retained",openFiles,"discard");workspace.activateOpen(std::move(retained),true);
    auto* admittedOwner=workspace.active();test(admittedOwner->number("n2",63)&&!workspace.canRollbackOpen(),"late admitted graph edit protects new state");
    rejects([&]{workspace.rollbackOpen();},"UI_WORKSPACE_OPEN_ROLLBACK_STALE");
    workspace.finishOpen();test(workspace.active()==admittedOwner&&admittedOwner->dirty()&&!workspace.openRetained(),"finish releases only previous cohort without cleaning newer edits");
    // One disposable browser presenter, no second registry. Root/metadata and
    // modal scope change together, and old relative operations cannot cross roots.
    const auto browserRoot=QFileInfo(root).canonicalFilePath();
    UiFileBrowser browser(browserRoot,nullptr,browserRoot+"/old-folders.json");
    test(browser.createFolder("BeforeSwitch"),"browser previous folder");
    const auto oldScope=browser.scope();auto nextScope=browser.prepareScope(browserRoot+"/retained",browserRoot+"/new-folders.json");
    test(browser.scope()==oldScope&&browser.preparedScopeCurrent(nextScope),"scope preparation changes no current browser");
    test(browser.setQuery("Before")&&!browser.preparedScopeCurrent(nextScope),"browser navigation changes invalidate admitted scope");
    rejects([&]{browser.activateScope(std::move(nextScope));},"UI_BROWSER_SCOPE_STALE");
    nextScope=browser.prepareScope(browserRoot+"/retained",browserRoot+"/new-folders.json");
    int scopeSignals=0;auto scopeConnection=QObject::connect(&browser,&UiFileBrowser::scopeChanged,[&]{++scopeSignals;});
    browser.activateScope(std::move(nextScope));test(browser.scope()!=oldScope&&browser.query().isEmpty()&&browser.canRollbackScope()&&scopeSignals==1,"browser scope changes once with fresh selection filters");
    browser.rollbackScope();test(browser.scope()==oldScope&&browser.query()=="Before"&&scopeSignals==2,"browser rollback restores previous presentation");
    nextScope=browser.prepareScope(browserRoot+"/retained",browserRoot+"/new-folders.json");browser.activateScope(std::move(nextScope));
    test(browser.createFolder("NewScopedFolder")&&!browser.canRollbackScope(),"folder write invalidates automatic browser rollback");
    rejects([&]{browser.rollbackScope();},"UI_BROWSER_SCOPE_ROLLBACK_STALE");browser.finishScope();
    test(QFileInfo::exists(browserRoot+"/retained/NewScopedFolder")&&!QFileInfo::exists(browserRoot+"/NewScopedFolder"),"new browser writes only selected root");
    QObject::disconnect(scopeConnection);
    write(browserRoot+"/bad-folders.json","{}");
    rejects([&]{browser.prepareScope(browserRoot,browserRoot+"/bad-folders.json");},"UI_BROWSER_SCOPE_METADATA_INVALID");
    test(QDir().mkpath(root+"/catalogue"),"closed-source catalogue root");
    std::vector<UiGameplayWorkspace::SavedFiles> catalogueSources;
    for(int i=0;i<9;++i){
        UiGameplayDocument source(root+"/source-"+QString::number(i)+".json");
        test(source.addNode("Number",300,80)&&source.number("n2",i),"unique checkpoint graph");const auto snapshot=source.prepareDocument();
        const auto authoring=root+"/catalogue-source-"+QString::number(i),layout=root+"/catalogue-layout-"+QString::number(i);
        write(authoring,snapshot.authoring());write(layout,snapshot.layout());
        catalogueSources.push_back({"Catalog"+QString::number(i)+".json",authoring,layout,snapshot.documentId(),
            UiProjectStore::hash(snapshot.authoring()),UiProjectStore::hash(snapshot.layout())});
    }
    const auto priorResources=workspace.resources();
    auto catalogueOpen=workspace.prepareOpen(root+"/catalogue",catalogueSources,"discard");workspace.activateOpen(std::move(catalogueOpen),true);
    test(workspace.documents().size()==8&&workspace.resources().size()==9,"checkpoint with more graphs than open handle budget retains full catalogue");
    bool ninthClosed=false;for(const auto& row:workspace.resources()){const auto entry=row.toMap();ninthClosed|=entry["ref"]=="Catalog8.json"&&!entry["open"].toBool()&&!entry["sourceId"].toString().isEmpty();}
    test(ninthClosed,"closed graph retains real source identity not an invented AssetID");
    workspace.rollbackOpen();test(workspace.resources()==priorResources,"Open rollback restores prior derived catalogue too");
    catalogueOpen=workspace.prepareOpen(root+"/catalogue",catalogueSources,"discard");workspace.activateOpen(std::move(catalogueOpen));
    test(workspace.closeDocument("Catalog0.json","discard")&&workspace.openFile("Catalog8.json")&&workspace.activeRef()=="Catalog8.json"
        &&workspace.active()->prepareDocument().documentId()==catalogueSources[8].sourceId,"closed source opens through existing owner after releasing one handle");
    test(workspace.closeDocument("Catalog1.json","discard"),"release handle for corrupt closed source check");
    QFile originalSource(catalogueSources[0].authoring);test(originalSource.open(QIODevice::ReadOnly),"read own closed fixture");const auto exactSource=originalSource.readAll();originalSource.close();
    write(catalogueSources[0].authoring,"{}");auto* beforeCorrupt=workspace.active();
    test(!workspace.openFile("Catalog0.json")&&workspace.reason()=="UI_DOCUMENT_CHECKPOINT_CORRUPT"&&workspace.active()==beforeCorrupt,"closed-source hash mismatch preserves active owner");
    write(catalogueSources[0].authoring,exactSource);
    test(workspace.openFile("Catalog0.json")&&workspace.active()->prepareDocument().documentId()==catalogueSources[0].sourceId,"closed graph recovers when exact checkpoint bytes restored");
    int resourceNotifications=0;auto resourceConnection=QObject::connect(&workspace,&UiGameplayWorkspace::resourcesChanged,[&]{++resourceNotifications;});
    const auto resourceModel=workspace.resources();test(workspace.active()->number("n2",88)&&resourceNotifications==0&&workspace.resources()==resourceModel,
        "graph hot edits do not rebuild cached resource catalogue");QObject::disconnect(resourceConnection);
    test(QDir().mkpath(root+"/empty-project"),"scene-only workspace root");
    auto* beforeEmpty=workspace.active();auto emptyOpen=workspace.prepareOpen(root+"/empty-project",{},"discard");workspace.activateOpen(std::move(emptyOpen),true);
    test(!workspace.active()&&workspace.documents().isEmpty()&&workspace.resources().isEmpty()&&workspace.prepareDocuments().entries().empty()
        &&workspace.canRollbackOpen(),"scene-only project has no phantom default graph and participates in transaction");
    workspace.rollbackOpen();test(workspace.active()==beforeEmpty&&workspace.resources()==resourceModel,"empty candidate rollback retains old actual graphs and catalogue");
    emptyOpen=workspace.prepareOpen(root+"/empty-project",{},"discard");workspace.activateOpen(std::move(emptyOpen));
    test(workspace.create("CreatedAfterEmpty")&&workspace.active()&&!workspace.active()->action("save")
        &&workspace.active()->reason()=="GAME_UI_PROJECT_SAVE_REQUIRED","fresh scene-only project can author graph through same owner and enclosing Save");
    return checks;
}
