#pragma once
#include "UiProjectSession.h"
// Real native coordinator/owners/IO. Android reply provider is deliberately a
// transport fixture; separate ART69 proof checks the actual Android provider.
inline int checkProjectSession(const QString& root){
    int checks=0;auto test=[&](bool ok,const char* why){++checks;if(!ok)throw std::runtime_error(why);};
    test(QDir().mkpath(root+"/flow"),"coordinator workspace root");
    UiGameplayDocument base(root+"/flow/Blueprint.json");UiGameplayWorkspace workspace(root+"/flow",&base);
    test(base.addNode("Number",320,90)&&base.number("n2",17)&&workspace.create("More"),"coordinator real graph owners");
    auto* second=workspace.active();test(second->addNode("Number",330,80),"coordinator second source");
    UiProjectStore store(root+"/projects");UiProjectSession project(root+"/projects",&workspace);
    test(project.listReason()=="PROJECT_LIST_READY"&&!project.listGeneration().isEmpty()&&!project.projects().isEmpty(),"coordinator exposes real bounded project metadata model");
    std::vector<QVariantMap> commands;
    QObject::connect(&project,&UiProjectSession::commandRequested,[&](const QString& json){commands.push_back(QJsonDocument::fromJson(json.toUtf8()).object().toVariantMap());});
    const QVariantMap context{{"editableScene",true},{"ownerEpoch","view:scene"},{"revision","7"},{"documentId","lab:fixture"}};
    const QByteArray scene="{\"sceneProvider\":\"TRANSPORT_FIXTURE_NOT_ANDROID\"}";
    auto captured=[&](QVariantMap request,bool corrupt=false){
        const auto key=request["projectKey"].toString();const auto payload=corrupt?scene+"2":scene;const auto sha=UiProjectStore::hash(payload);
        test(QDir().mkpath(root+"/projects/"+key+"/blobs"),"fixture Android private blob directory");
        QSaveFile file(root+"/projects/"+key+"/blobs/"+sha+".bin");auto bytes=payload;if(corrupt)bytes[0]='X';
        test(file.open(QIODevice::WriteOnly)&&file.write(bytes)==bytes.size()&&file.commit(),"fixture Android blob");
        return QJsonObject{{"phase","CAPTURED"},{"requestId",request["requestId"].toString()},{"captureRequestId",request["requestId"].toString()},
            {"projectKey",key},{"ownerEpoch","view:scene"},{"documentId","lab:fixture"},{"ownerRevision","7"},{"documentRevision","3"},
            {"resourceId","scene:"+UiProjectStore::hash(QByteArray("lab:fixture"))},{"token",UiProjectStore::newKey()},
            {"sha256",sha},{"bytes",payload.size()}};
    };
    auto reply=[&](const QJsonObject& data){project.consume(QString::fromUtf8(QJsonDocument(data).toJson(QJsonDocument::Compact)),{});};
    auto ack=[&](QVariantMap request){return QJsonObject{{"phase","ACKNOWLEDGED"},{"requestId",request["requestId"].toString()},
        {"projectKey",request["projectKey"].toString()},{"ownerEpoch","view:scene"},{"token",request["token"].toString()},{"manifestSha256",request["manifestSha256"].toString()}};};
    test(!project.save(context)&&project.reason()=="PROJECT_NOT_ACTIVE","no pretend active project");
    test(project.createFromScene("Первый проект",context)&&project.busy()&&!project.active(),"create requests capture before publication");
    test(commands.back()["op"]=="project.scene.capture"&&commands.back()["ownerEpoch"]==context["ownerEpoch"],"existing bridge command contract");
    auto first=captured(commands.back());auto late=first;late["requestId"]="old-request";reply(late);
    test(project.phase()=="capture"&&!project.active(),"foreign reply cannot publish");
    reply(first);const auto firstAck=commands.back();const auto key=project.key();
    test(project.active()&&project.phase()=="ack"&&firstAck["op"]=="project.scene.ack"&&base.dirty()&&second->dirty(),"publication alone never clears graphs");
    const auto initial=store.read(key);
    test(!initial.manifest.mainMap.empty()&&project.mainMapId()==QString::fromStdString(initial.manifest.mainMapId())&&project.maps().size()==1,"main map belongs to real scene checkpoint, not global map selection");
    test(initial.manifest.revision==1&&initial.payloads.size()==5&&initial.manifestHash==firstAck["manifestSha256"],"whole project actual native publication");
    bool listed=false;for(const auto& item:project.projects()){const auto row=item.toMap();listed=listed||(row["key"]==key&&row["title"]==QString::fromUtf8("Первый проект")&&row["metadataValid"].toBool()&&row.contains("contentVerified")&&!row["contentVerified"].toBool());}
    test(listed,"published metadata visible without claiming scene Open");
    test(base.number("n2",18),"edit while async Android ack pending");reply(ack(firstAck));
    test(project.phase()=="pending"&&base.dirty()&&second->dirty()&&project.reason()=="PROJECT_CURRENT_GRAPHS_CHANGED_AFTER_COMMIT","late ack cannot clean newer state");
    test(workspace.closeDocument("More.json","discard"),"close inactive source before next save");
    test(project.save(context),"fresh save from pending checkpoint");
    test(commands.size()>=2&&commands[commands.size()-2]["op"]=="project.scene.cancel","old capture token cancelled before new save");
    reply(captured(commands.back()));const auto secondAck=commands.back();const auto updated=store.read(key);
    test(updated.manifest.revision==2&&updated.payloads.size()==5,"closed sources retained not dropped from open-tab snapshot");
    bool closed=false;for(const auto& resource:updated.manifest.resources)closed=closed||(resource.role=="blueprint.authoring"&&resource.name=="More.json");
    test(closed,"closed document resource retained with identity");
    reply(ack(firstAck));test(project.phase()=="ack"&&base.dirty(),"previous ack ignored");
    const auto sentBeforeTimeout=commands.size();auto timer=project.findChild<QTimer*>();
    test(timer&&QMetaObject::invokeMethod(timer,"timeout")&&project.phase()=="pending"&&commands.size()==sentBeforeTimeout&&base.dirty(),"published timeout preserves ack token without sending cancel");
    test(project.retryAcknowledgement()&&store.read(key).manifestHash==updated.manifestHash,"timeout retry keeps original publication");
    project.consume("{}",{{"requestId",commands.back()["requestId"]},{"accepted",false},{"reason","PROJECT_SCENE_CAPTURE_EXPIRED"}});
    test(project.phase()=="pending"&&base.dirty(),"Android reject keeps checkpoint and dirty");
    const auto hashBefore=updated.manifestHash;
    test(project.retryAcknowledgement()&&store.read(key).manifestHash==hashBefore&&store.read(key).manifest.revision==2,"retry ack does not republish or bump revision");
    reply(ack(commands.back()));
    test(project.phase()=="idle"&&project.reason()=="PROJECT_SAVED"&&!base.dirty(),"all owner acks finally clean current graph");
    bool closedListed=false;for(const auto& row:workspace.resources()){const auto value=row.toMap();closedListed|=value["ref"]=="More.json"&&!value["open"].toBool()&&!value["sourceId"].toString().isEmpty();}
    test(closedListed,"save acknowledgement adopts all closed checkpoint resources not just current cohort");
    test(base.number("n2",19)&&base.reloadSaved()&&!base.dirty(),"coordinator ack sets correct discard anchor");
    test(base.number("n2",20)&&project.save(context),"third save begins");
    auto oldCapture=captured(commands.back());project.observeScene("view:new");
    reply(oldCapture);test(!project.busy()&&base.dirty()&&store.read(key).manifestHash==hashBefore,"epoch switch fences late capture without publication");
    test(project.save(context),"retry after uncommitted epoch cancellation");
    reply(captured(commands.back(),true));test(!project.busy()&&project.reason()=="PROJECT_BLOB_CORRUPT"&&base.dirty()&&store.read(key).manifestHash==hashBefore,"corrupt capture keeps last good project");
    test(commands.back()["op"]=="project.scene.cancel","failed capture cleanup uses matched token");
    test(project.save(context),"capture during workspace membership change");auto changedCapture=captured(commands.back());
    test(workspace.create("DuringSave"),"new tab changes cohort");reply(changedCapture);
    test(project.reason()=="UI_WORKSPACE_SAVE_STALE"&&commands.back()["op"]=="project.scene.cancel"&&base.dirty(),"stale cohort still releases Android token");
    const auto copied=base.prepareDocument();QSaveFile alias(root+"/flow/Alias.json.authoring.json");
    test(alias.open(QIODevice::WriteOnly)&&alias.write(copied.authoring())==copied.authoring().size()&&alias.commit()&&workspace.openFile("Alias.json"),"second handle with copied document identity");
    test(workspace.active()->number("n2",21)&&project.save(context),"duplicate identity with differing state");reply(captured(commands.back()));
    test(project.reason()=="PROJECT_DOCUMENT_ID_CONFLICT"&&base.dirty()&&workspace.active()->dirty()&&store.read(key).manifestHash==hashBefore,"duplicate graph identity never silently replaces another owner");
    UiProjectSession unavailable(root+"/missing-project-storage",&workspace);
    test(unavailable.phase()=="unavailable"&&!unavailable.active()&&!unavailable.createFromScene("Blocked",context)&&unavailable.reason()=="PROJECT_STORAGE_UNAVAILABLE","storage failure remains bounded not uncaught startup exception");
    test(!unavailable.refreshProjects()&&unavailable.listReason()=="PROJECT_STORAGE_UNAVAILABLE","listing unavailable storage fails closed separately from save state");
    test(project.refreshProjects()&&project.reason()=="PROJECT_DOCUMENT_ID_CONFLICT"&&base.dirty(),"metadata refresh cannot clear save error or graph dirty state");
    test(QDir().mkpath(root+"/open-flow"),"Open client root");
    const auto openRoot=QFileInfo(root+"/open-flow").canonicalFilePath();
    UiGameplayDocument initialOpen(openRoot+"/Blueprint.json");UiGameplayWorkspace openedDocs(openRoot,&initialOpen);
    UiFileBrowser openedBrowser(openRoot,nullptr,openRoot+"/folders.json");UiProjectSession opening(root+"/projects",&openedDocs,nullptr,&openedBrowser);
    std::vector<QVariantMap> openCommands;
    QObject::connect(&opening,&UiProjectSession::commandRequested,[&](const QString& json){openCommands.push_back(QJsonDocument::fromJson(json.toUtf8()).object().toVariantMap());});
    auto openReply=[&](const QVariantMap& request,const QString& phase,const QString& token){return QJsonObject{
        {"requestId",request["requestId"].toString()},{"phase",phase},{"projectKey",key},{"ownerEpoch","view:scene"},
        {"token",token},{"manifestSha256",hashBefore},{"documentId","lab:fixture"},{"ownerRevision","8"}};};
    auto deliverOpen=[&](const QJsonObject& data){opening.consume(QString::fromUtf8(QJsonDocument(data).toJson(QJsonDocument::Compact)),{});};
    test(initialOpen.addNode("Number",300,80)&&initialOpen.number("n2",52),"dirty resident before Open");
    const auto resident=initialOpen.snapshot();const auto browserScope=openedBrowser.scope();
    test(!opening.openProject(key,hashBefore,context,"clean")&&opening.reason()=="UI_WORKSPACE_OPEN_DIRTY","Open never discards dirty graphs implicitly");
    test(opening.openProject(key,hashBefore,context,"discard")&&opening.busy()&&!opening.active()
        &&openedDocs.active()==&initialOpen&&openedBrowser.scope()==browserScope,"Open admission starts transport without switching UI");
    const auto applyRequest=openCommands.back();const auto firstOpenToken=UiProjectStore::newKey();
    test(applyRequest["mainMap"]==applyRequest["sceneId"],"Open uses the project main-map scene binding");
    test(applyRequest["op"]=="project.scene.open.apply"&&applyRequest["manifestSha256"]==hashBefore&&applyRequest["discardChanges"].toBool(),"Open command binds admitted checkpoint and explicit discard");
    auto foreignOpen=openReply(applyRequest,"OPEN_APPLIED",firstOpenToken);foreignOpen["requestId"]="foreign";deliverOpen(foreignOpen);
    test(opening.phase()=="open.apply"&&openedDocs.active()==&initialOpen,"foreign Open reply cannot activate graph root");
    deliverOpen(openReply(applyRequest,"OPEN_APPLIED",firstOpenToken));const auto confirmRequest=openCommands.back();
    test(opening.phase()=="open.confirm"&&confirmRequest["op"]=="project.scene.open.confirm"&&openedDocs.openRetained()
        &&openedDocs.active()!=&initialOpen&&openedDocs.root()==openedBrowser.root(),"scene applied stages coherent browser and retained document cohort");
    opening.consume("{}",{{"requestId",confirmRequest["requestId"]},{"accepted",false},{"reason","PROJECT_SCENE_MANIFEST_CHANGED"}});
    test(opening.phase()=="open.rollback"&&openCommands.back()["op"]=="project.scene.open.rollback","failed confirmation requests actual scene rollback");
    deliverOpen(openReply(openCommands.back(),"OPEN_ROLLED_BACK",firstOpenToken));
    test(!opening.busy()&&!opening.active()&&openedDocs.active()==&initialOpen&&initialOpen.snapshot()==resident
        &&openedBrowser.scope()==browserScope&&openedDocs.root()==openRoot,"scene rollback restores exact old Qt owners browser and unsaved history");
    test(opening.openProject(key,hashBefore,context,"discard"),"Open retry after restored failure");
    const auto lateApply=openCommands.back();const auto lateToken=UiProjectStore::newKey();
    test(initialOpen.number("n2",53),"late resident graph edit during async apply");deliverOpen(openReply(lateApply,"OPEN_APPLIED",lateToken));
    test(opening.phase()=="open.rollback"&&openedDocs.active()==&initialOpen,"late edit cancels scene Open before Qt activation");
    deliverOpen(openReply(openCommands.back(),"OPEN_ROLLED_BACK",lateToken));
    test(initialOpen.dirty()&&initialOpen.snapshot()!=resident&&!opening.busy(),"late edit remains after rejected Open");
    test(opening.openProject(key,hashBefore,context,"discard"),"Open after late edit");
    const auto lifecycleApply=openCommands.back();opening.cancel("PROJECT_APPLICATION_INACTIVE");
    test(opening.phase()=="open.observe"&&openCommands.back()["op"]=="refresh","missing apply observation is not treated as stopped operation");
    auto lifecycle=openReply(lifecycleApply,"OPEN_ROLLED_BACK",UiProjectStore::newKey());lifecycle["requestId"]="lifecycle-cancel";lifecycle["applyRequestId"]=lifecycleApply["requestId"].toString();
    deliverOpen(lifecycle);test(!opening.busy()&&openedDocs.active()==&initialOpen,"matched lifecycle rollback resolves unobserved apply safely");
    test(opening.openProject(key,hashBefore,context,"discard"),"final positive Open");
    const auto positiveApply=openCommands.back();const auto positiveToken=UiProjectStore::newKey();deliverOpen(openReply(positiveApply,"OPEN_APPLIED",positiveToken));
    auto* positiveOwner=openedDocs.active();test(positiveOwner->number("n2",77),"new project edit before final observation");
    deliverOpen(openReply(openCommands.back(),"OPEN_CONFIRMED",positiveToken));
    test(!opening.busy()&&opening.active()&&opening.key()==key&&opening.reason()=="PROJECT_OPENED"
        &&!openedDocs.openRetained()&&openedDocs.documents().size()==2&&openedDocs.active()==positiveOwner&&positiveOwner->dirty(),"whole Open confirms same owners without cleaning newer edits");
    test(store.read(key).manifestHash==hashBefore&&store.read(key).manifest.revision==2,"Open never republishes or rewrites saved content");
    const auto sceneOnlyKey=UiProjectStore::newKey();auto sceneOnly=initial.manifest;sceneOnly.projectId="project:"+sceneOnlyKey.toStdString();
    sceneOnly.displayName="Scene only";sceneOnly.commitId=UiProjectStore::newKey().toStdString();sceneOnly.revision=1;
    auto scenePayload=std::find_if(initial.payloads.begin(),initial.payloads.end(),[](const auto& p){return p.descriptor.role=="scene";});
    const auto sceneCommit=store.commit(sceneOnlyKey,sceneOnly,{*scenePayload},{},[]{return true;},[](const QString&){return true;});
    test(sceneCommit.published&&opening.openProject(sceneOnlyKey,sceneCommit.manifestHash,context,"discard"),"scene-only native checkpoint admits through same coordinator");
    const auto emptyToken=UiProjectStore::newKey();auto emptyReply=QJsonObject::fromVariantMap(openCommands.back());emptyReply["phase"]="OPEN_APPLIED";emptyReply["token"]=emptyToken;
    deliverOpen(emptyReply);test(opening.phase()=="open.confirm"&&!openedDocs.active()&&openedDocs.documents().isEmpty(),"scene-only apply stages an absent graph owner");
    emptyReply=QJsonObject::fromVariantMap(openCommands.back());emptyReply["phase"]="OPEN_CONFIRMED";emptyReply["token"]=emptyToken;deliverOpen(emptyReply);
    test(opening.reason()=="PROJECT_OPENED"&&opening.key()==sceneOnlyKey&&!openedDocs.active()&&openedDocs.resources().isEmpty(),"scene-only Open confirms without a fabricated Blueprint");
    for(const auto& field:{"OWNER=","REASON_CODE=","INPUT_STATE=","EXPECTED=","ACTUAL=","ACTION_TAKEN="})test(project.diagnostic().contains(field),"coordinator bounded diagnostic");
    test(QDir().mkpath(root+"/empty-flow"),"cold project graph scope");
    UiGameplayDocument emptyBase(root+"/empty-flow/Blueprint.json");UiGameplayWorkspace emptyDocs(root+"/empty-flow",&emptyBase);
    UiFileBrowser emptyBrowser(root+"/empty-flow",nullptr,root+"/empty-folders.json");
    UiProjectSession emptyProject(root+"/projects",&emptyDocs,nullptr,&emptyBrowser);
    std::vector<QVariantMap> emptyCommands;
    QObject::connect(&emptyProject,&UiProjectSession::commandRequested,[&](const QString& json){emptyCommands.push_back(QJsonDocument::fromJson(json.toUtf8()).object().toVariantMap());});
    const QVariantMap cold{{"editableScene",false},{"sceneKind","cold"},{"ownerEpoch","cold:1"}};
    test(emptyProject.createEmptyProject("Чистый проект",cold)&&emptyProject.phase()=="open.apply"&&!emptyProject.active(),"cold create writes real native empty scene but waits renderer receipt");
    const auto emptyRequest=emptyCommands.back();const auto createdKey=emptyRequest.value("projectKey").toString();
    const auto created=store.read(createdKey);
    test(created.payloads.size()==1&&created.payloads[0].descriptor.role=="scene","new empty checkpoint has no inherited Laboratory or Blueprint resources");
    const auto emptyScene=solum::creator::SceneDocument::decode(created.payloads[0].bytes.toStdString());
    test(emptyRequest["sceneProfile"]=="empty"&&emptyRequest["targetDocumentId"]==QString::fromStdString(emptyScene.id),"renderer request bound to canonical native empty identity");
    const auto emptyRenderToken=UiProjectStore::newKey();
    auto emptyResponse=[&](QString phase){auto data=QJsonObject::fromVariantMap(emptyCommands.back());data["phase"]=phase;data["token"]=emptyRenderToken;
        emptyProject.consume(QString::fromUtf8(QJsonDocument(data).toJson(QJsonDocument::Compact)),{});};
    emptyResponse("OPEN_APPLIED");test(emptyProject.phase()=="open.confirm"&&!emptyDocs.active()&&emptyDocs.documents().isEmpty(),"empty scene apply has real zero graph handles");
    emptyResponse("OPEN_CONFIRMED");test(emptyProject.active()&&emptyProject.key()==createdKey&&emptyProject.reason()=="PROJECT_OPENED","empty project activates only after matched renderer confirmation");
    auto emptyContext=cold;emptyContext["sceneKind"]="empty";emptyContext["documentId"]=QString::fromStdString(emptyScene.id);emptyContext["revision"]="1";
    test(emptyDocs.create("Ability")&&emptyDocs.active()->addNode("Number",280,90),"real Blueprint can be authored in empty native project");
    const auto emptyCommandCount=emptyCommands.size();
    test(emptyProject.save(emptyContext)&&emptyProject.reason()=="PROJECT_SAVED"&&!emptyDocs.active()->dirty(),"native empty scene and same real Blueprint cohort save through project publication");
    test(emptyCommands.size()==emptyCommandCount&&store.read(createdKey).payloads.size()==3,"empty native save has no fake Android capture and retains scene plus editable source and layout");
    auto foreignEmpty=emptyContext;foreignEmpty["documentId"]="scene:foreign";
    const auto savedBeforeSettings=store.read(createdKey);
    auto settings=emptyContext;settings["projectDisplayName"]="Имя проекта";settings["projectMainMap"]=emptyProject.mainMapId();
    test(emptyProject.save(settings)&&emptyProject.title()==QString::fromUtf8("Имя проекта"),"project settings use existing save coordinator and native title owner");
    const auto savedSettings=store.read(createdKey);
    test(savedSettings.manifest.resources.front().name==created.manifest.resources.front().name,"ordinary/settings Save preserves map name");
    test(savedSettings.manifest.mainMap==emptyScene.id&&savedSettings.manifest.revision==savedBeforeSettings.manifest.revision+1&&savedSettings.payloads.size()==3,"main map persists without losing Blueprint sources/layout");
    test(emptyCommands.size()==emptyCommandCount,"native empty save has no fake Android capture");
    settings["projectMainMap"]="MEADOW";
    test(!emptyProject.save(settings)&&emptyProject.reason()=="PROJECT_MAIN_MAP_NOT_SCENE"&&store.read(createdKey).manifestHash==savedSettings.manifestHash,"foreign map rejection preserves durable checkpoint");
    test(!emptyProject.save(foreignEmpty)&&emptyProject.reason()=="PROJECT_SCENE_CONTEXT_INVALID","empty save cannot acknowledge foreign scene identity");
    test(!emptyProject.createEmptyProject("No template",context),"resident Laboratory cannot be silently renamed as fresh empty project");
    auto packagedPayload=*scenePayload;packagedPayload.bytes="{\"schema\":\"solum.coliseum.document/v3\",\"version\":3,\"test\":\"TRANSPORT_FIXTURE_NOT_SCENE_ADMISSION\"}";
    packagedPayload.descriptor.sha256=UiProjectStore::hash(packagedPayload.bytes).toStdString();packagedPayload.descriptor.bytes=packagedPayload.bytes.size();
    auto packaged=sceneOnly;const auto packagedKey=UiProjectStore::newKey();packaged.projectId="project:"+packagedKey.toStdString();packaged.commitId=UiProjectStore::newKey().toStdString();
    const auto packagedCommit=store.commit(packagedKey,packaged,{packagedPayload},{},[]{return true;},[](const QString&){return true;});
    test(packagedCommit.published,"packaged profile checkpoint fixture published by actual native store");
    test(emptyProject.openProject(packagedKey,packagedCommit.manifestHash,cold,"clean")&&emptyProject.phase()=="open.bootstrap"
        &&emptyCommands.back()["op"]=="project.scene.open.bootstrap","cold packaged Open requests admission before any scene apply");
    const auto bootRequest=emptyCommands.back();emptyProject.observeScene("loaded:2");
    test(emptyProject.phase()=="open.bootstrap"&&emptyDocs.active()!=nullptr,"bootstrap epoch change does not drop staged graphs or activate target");
    auto bootReady=QJsonObject::fromVariantMap(bootRequest);bootReady["phase"]="BOOTSTRAP_READY";bootReady["previousOwnerEpoch"]="cold:1";
    bootReady["ownerEpoch"]="loaded:2";bootReady["documentId"]="lab:loaded";bootReady["revision"]="0";
    emptyProject.consume(QString::fromUtf8(QJsonDocument(bootReady).toJson(QJsonDocument::Compact)),{});
    test(emptyProject.phase()=="open.apply"&&emptyCommands.back()["op"]=="project.scene.open.apply"
        &&emptyCommands.back()["ownerEpoch"]=="loaded:2"&&emptyCommands.back()["documentId"]=="lab:loaded","only matched bootstrap readiness binds real resident owner context");
    auto bootRejected=QJsonObject::fromVariantMap(emptyCommands.back());bootRejected["phase"]="OPEN_REJECTED";bootRejected["reasonCode"]="PROJECT_SCENE_SOURCE_MISMATCH";
    emptyProject.consume(QString::fromUtf8(QJsonDocument(bootRejected).toJson(QJsonDocument::Compact)),{});
    test(!emptyProject.busy()&&emptyProject.key()==createdKey&&emptyDocs.active()!=nullptr,"rejected resident apply preserves previous native project and graph cohort");
    test(emptyProject.openProject(packagedKey,packagedCommit.manifestHash,cold,"clean"),"cold bootstrap can be explicitly retried after known reject");
    const auto cancelledBoot=emptyCommands.back();emptyProject.cancel();
    test(emptyProject.phase()=="open.bootstrap"&&emptyCommands.back()["op"]=="project.scene.open.bootstrap.cancel"
        &&emptyCommands.back()["bootstrapRequestId"]==cancelledBoot["requestId"],"bootstrap cancellation is explicit matched renderer cancellation not pretending idle");
    bootRejected=QJsonObject::fromVariantMap(cancelledBoot);bootRejected["phase"]="OPEN_REJECTED";bootRejected["reasonCode"]="PROJECT_BOOTSTRAP_CANCELLED";
    emptyProject.consume(QString::fromUtf8(QJsonDocument(bootRejected).toJson(QJsonDocument::Compact)),{});
    test(!emptyProject.busy()&&emptyProject.key()==createdKey,"cancel completes only on matching no-apply receipt");
    test(QDir().mkpath(root+"/meadow-scope"),"meadow workspace root");
    UiGameplayDocument meadowInitial(root+"/meadow-scope/Initial.json");UiGameplayWorkspace meadowDocs(root+"/meadow-scope",&meadowInitial);
    UiFileBrowser meadowBrowser(root+"/meadow-scope",nullptr,root+"/meadow-folders.json");
    UiProjectSession meadowProject(root+"/projects",&meadowDocs,nullptr,&meadowBrowser);
    std::vector<QVariantMap> meadowCommands;
    QObject::connect(&meadowProject,&UiProjectSession::commandRequested,[&](const QString& json){meadowCommands.push_back(QJsonDocument::fromJson(json.toUtf8()).object().toVariantMap());});
    auto meadowReply=[&](const QString& phase){auto data=QJsonObject::fromVariantMap(meadowCommands.back());data["phase"]=phase;data["token"]="12345678-1234-1234-1234-123456789abc";
        meadowProject.consume(QString::fromUtf8(QJsonDocument(data).toJson(QJsonDocument::Compact)),{});};
    test(meadowProject.createMapProject("Meadow project","meadow",cold)&&meadowCommands.back()["sceneProfile"]=="meadow","native map factory requests Meadow, not empty or Lab substitute");
    const auto meadowKey=meadowCommands.back()["projectKey"].toString();const auto meadowSource=store.read(meadowKey);
    const auto meadowScene=solum::creator::SceneDocument::decode(meadowSource.payloads[0].bytes.toStdString());
    test(meadowScene.mapProfile=="meadow"&&meadowSource.manifest.mainMap==meadowScene.id,"actual saved map resource is canonical Meadow reference");
    meadowReply("OPEN_APPLIED");meadowReply("OPEN_CONFIRMED");
    test(meadowProject.active()&&!meadowProject.busy()&&meadowDocs.documents().isEmpty(),"Meadow project admitted through existing transaction");
    test(meadowBrowser.navigate("Blueprints")&&meadowDocs.create("Ability","Blueprints"),"new Blueprint is created in selected real project directory");
    auto meadowContext=cold;meadowContext["sceneKind"]="meadow";meadowContext["documentId"]=QString::fromStdString(meadowScene.id);meadowContext["revision"]="1";
    const auto meadowBeforeSave=meadowCommands.size();
    test(meadowProject.save(meadowContext)&&meadowProject.reason()=="PROJECT_SAVED"&&meadowCommands.size()==meadowBeforeSave,"Meadow reference and real graph save without fake scene capture");
    const auto meadowSaved=store.read(meadowKey);
    bool nestedSaved=false;for(const auto& resource:meadowSaved.manifest.resources)nestedSaved|=resource.role=="blueprint.authoring"&&resource.name=="Blueprints/Ability.json";
    test(nestedSaved&&meadowSaved.manifest.mainMap==meadowScene.id,"nested source retains stable project main map");
    test(meadowBrowser.navigate("")&&!meadowBrowser.trashFolder("Blueprints")&&meadowBrowser.state()=="FOLDER_RESOURCE_REFERENCES","folder deletion cannot orphan saved graph references");
    test(!meadowBrowser.renameFolder("Blueprints","Renamed")&&meadowBrowser.setFolderColor("Blueprints","#247581"),"dependent directory move rejects while color remains editable");
    test(meadowProject.openProject(meadowKey,meadowSaved.manifestHash,meadowContext,"clean"),"saved Meadow reopens through common Open");
    meadowReply("OPEN_APPLIED");meadowReply("OPEN_CONFIRMED");
    test(meadowDocs.resources().size()==1&&meadowDocs.openFile("Blueprints/Ability.json"),"nested native graph reopens from exact immutable checkpoint bytes");
    // A new source-owned project must not inherit the previous native map's
    // local acknowledgement path and falsely skip the Android scene ack.
    test(meadowProject.createFromScene("Lab after Meadow",context)&&meadowProject.phase()=="capture","new resident project uses source capture path after native map");
    const auto requested=meadowCommands.back();const auto capturedReply=captured(requested);
    meadowProject.consume(QString::fromUtf8(QJsonDocument(capturedReply).toJson(QJsonDocument::Compact)),{});
    test(meadowProject.phase()=="ack"&&meadowCommands.back()["op"]=="project.scene.ack","previous native map never bypasses new source scene acknowledgement");
    meadowProject.consume(QString::fromUtf8(QJsonDocument(ack(meadowCommands.back())).toJson(QJsonDocument::Compact)),{});
    test(meadowProject.reason()=="PROJECT_SAVED"&&store.read(meadowKey).manifestHash==meadowSaved.manifestHash,"new source project keeps old Meadow checkpoint untouched");
    return checks;
}
