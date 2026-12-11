import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import Solum.NativeUi 1.0 as Native
import "previews" as Launcher

Rectangle {
    id: root
    color: "transparent"
    property real androidDensity: 1
    readonly property real uiScale: Math.max(.5,Math.min(5,androidDensity/Math.max(1,Screen.devicePixelRatio)))
    property string snapshotJson: "{}"
    property var snapshot: ({})
    readonly property QtObject graphOwner: Native.GameDocuments.active
    readonly property var graphSnapshot: graphOwner?graphOwner.snapshot:({})
    property var documentViews: ({})
    property string closeDocumentRef: ""
    property string telemetryJson: "{}"
    property var telemetry: ({})
    property bool loadingVideoReady: false
    // Telemetry stops when a load finishes. Its last periodic packet can still say
    // active=true after Back or rotation, so only the scene owner's snapshot decides.
    readonly property var mapLoading: snapshot.loadProgress||({})
    readonly property bool loadingRequested: Native.Projects.busy || Boolean(mapLoading.active)
    property bool hudVisible: false
    property bool mapsMode: false
    property string worldGroup: "Orrery"
    // World sections come from the engine schema (one owner); the legacy six remain only
    // as the order/fallback while no snapshot has arrived yet.
    readonly property var worldGroups: {
        let order=["Orrery","Рендер","PostFX","Свет","Солнце и Луна","Небо","Облака","Окружение","Камера","VFX"],seen=[]
        for(let row of snapshot.worldSchema||[])if(row.group&&!seen.includes(row.group))seen.push(row.group)
        if(!seen.length)return ["Orrery","Рендер","PostFX","Свет","Камера","VFX"]
        return order.filter(g=>seen.includes(g)).concat(seen.filter(g=>!order.includes(g)))
    }
    property var openFunctions: []
    property string pendingMapId: ""
    property bool saveThenOpenMap: false
    property bool projectClosePending: false
    property var pendingProject: ({})
    property bool saveThenOpenProject: false
    property string page: "scene"
    property string sceneDock: ""
    property string graphDock: ""
    property string settingsReturn: "scene"
    property string query: ""
    property string objectQuery: ""
    property bool filesMode: false
    property bool projectResources: false
    property string assetType: "ALL"
    property string requestedAssetId: ""
    property bool fileDetails: false
    property bool showFolderTree: false
    property string resourceSelectionKey: ""
    property var resourceContext: ({})
    property real resourceTileWidth: 108
    property string lastCommandSerial: ""
    property bool workspaceFocus: false
    property bool advanced: false
    property real panelFraction: .4
    property real landscapeFraction: .44
    property bool dockDragging: false
    property bool restoringSession: true
    property bool switchingDocument: false
    property string scenePreviewId: ""
    property string previewBeginRequest: ""
    property string previewReturnPage: "graph"
    property string previewReturnDock: ""
    property QtObject previewOwner: null
    readonly property bool scenePlaying: snapshot.playActive===true
    readonly property bool playing: scenePlaying||Boolean(graphOwner&&graphOwner.previewActive)
    readonly property bool sceneEditable: Boolean(snapshot.editableScene)
    property int requestSerial: 0
    property int backSerial: 0
    property int hostResumeSerial: 0
    property var lastViewport: ({})
    readonly property bool wide: workspace.width>=600 && workspace.height<480 || workspace.width>=840
    readonly property string activePanel: page==="graph"?graphDock:sceneDock
    readonly property bool modalBlocked: loadingRequested||projectSettings.visible||projectHome.visible||projectSwitch.visible||playing||referenceResults.visible||objectPreview.visible||documentClose.visible||createGraph.visible||createProject.visible||mapSwitch.visible||licenseDialog.visible||workspaceColor.visible||assetDetails.visible||assetFilter.visible||fileSort.visible||resourceCreate.visible||resourceActions.visible||variableDialog.visible||eventDialog.visible||memberActions.visible||memberDelete.visible||appMenu.visible||folders.active
    readonly property string sceneTitle: snapshot.documentName || (snapshot.sceneKind==="empty"?"Пустая сцена":snapshot.sceneKind==="cold"?"Проекты":snapshot.mapActive==="GAMEPLAY_LAB"?"Laboratory":snapshot.mapActive==="SOURCE"?"Meadow":"Сцена")
    readonly property string documentTitle: page==="graph"?((Native.GameDocuments.documents.find(d=>d.ref===Native.GameDocuments.activeRef)||{}).title||"Blueprint"):root.sceneTitle
    // Presentation descriptors, not another engine command/document registry.
    // Future families supply their existing adapter/presenter; no dormant editors.
    property var documentTypes: [{id:"scene",kind:"scene",title:root.sceneTitle,icon:"cube",dirty:Boolean(snapshot.dirty),panels:["objects","assets","properties","world"]}].concat(
        Native.GameDocuments.documents.map(d=>({id:"graph:"+d.ref,ref:d.ref,kind:"graph",title:d.title,dirty:d.dirty,icon:"bezier-curve",panels:["structure","properties","assets"]})))
    readonly property var panelDefinitions: ({objects:{title:"Иерархия",icon:"stack"},assets:{title:"Ресурсы",icon:"folder-open"},properties:{title:"Свойства",icon:"sliders-horizontal"},structure:{title:"Структура",icon:"bezier-curve"},world:{title:"Мир",icon:"sun"}})
    readonly property var panels: (documentTypes.find(d=>d.kind===page)||{panels:[]}).panels
    signal commandRequested(string json)
    signal previewDeltaRequested(real value)
    // Platform-only media presentation, not an engine command or progress owner.
    signal loadingBackdropRequested(bool active)
    function stopScenePreview(){let token=scenePreviewId,owner=previewOwner||graphOwner;scenePreviewId="";previewBeginRequest="";previewOwner=null;if(owner)owner.stopObjectPreview();if(token){command("graph.preview.end",{previewId:token,reason:owner?owner.reason||"":""});page=previewReturnPage;sceneDock=previewReturnDock}}
    function submitScenePreview(){
        if(!graphOwner||scenePreviewId||!sceneEditable||!snapshot.selectedId||snapshot.selectedId==="NONE")return
        previewOwner=graphOwner
        previewReturnPage=page;previewReturnDock=sceneDock
        scenePreviewId="preview-"+Date.now()+"-"+(++requestSerial)
        previewBeginRequest=command("graph.preview.begin",{previewId:scenePreviewId,mode:objectPreview.mode,axis:objectPreview.axis})
        objectPreview.close()
    }
    function checkpointSession(){
        if(restoringSession||switchingDocument)return
        saveDocumentView()
        Native.EditorSession.update({page:page,sceneDock:sceneDock,graphDock:graphDock,panelPortrait:panelFraction,panelLandscape:landscapeFraction,
            query:query,objectQuery:objectQuery,assetType:assetType,filesMode:filesMode,showFolderTree:showFolderTree,workspaceFocus:workspaceFocus,
            activeFunction:root.graphSnapshot.activeFunction||"",openFunctions:openFunctions,selectedNode:gameGraph.selectedNode,
            zoom:gameGraph.zoom,panX:gameGraph.panX,panY:gameGraph.panY,activeDocRef:Native.GameDocuments.activeRef,
            openDocuments:Native.GameDocuments.documents.map(d=>d.ref),documentViews:documentViews,worldGroup:worldGroup,mapsMode:mapsMode,hudVisible:hudVisible})
    }
    function restoreSession(){
        let s=Native.EditorSession.state
        // Native QVariantList is a QML sequence, not necessarily a JS Array.
        let savedDocuments=Array.from(s.openDocuments||[])
        for(let ref of savedDocuments)Native.GameDocuments.openFile(ref)
        if(s.openDocuments!==undefined)for(let doc of Native.GameDocuments.documents)if(!savedDocuments.includes(doc.ref)&&!doc.dirty)Native.GameDocuments.closeDocument(doc.ref,"discard")
        if(s.activeDocRef)Native.GameDocuments.select(s.activeDocRef)
        documentViews=s.documentViews||({})
        let cameras={};for(let ref of Object.keys(documentViews))Object.assign(cameras,documentViews[ref].cameras||({}))
        gameGraph.cameras=cameras
        for(let key of ["page","sceneDock","graphDock","query","objectQuery","assetType","filesMode","showFolderTree","workspaceFocus","worldGroup","mapsMode","hudVisible"])
            if(s[key]!==undefined)root[key]=s[key]
        if(page==="graph"&&!Native.GameDocuments.documents.length)page="scene"
        if(s.panelPortrait!==undefined)panelFraction=s.panelPortrait
        if(s.panelLandscape!==undefined)landscapeFraction=s.panelLandscape
        if(s.activeFunction&&(root.graphSnapshot.functions||[]).includes(s.activeFunction))root.graphOwner.selectFunction(s.activeFunction)
        openFunctions=s.openFunctions!==undefined?Array.from(s.openFunctions).filter(f=>(root.graphSnapshot.functions||[]).includes(f)):[root.graphSnapshot.activeFunction||"begin"]
        if(!openFunctions.length)openFunctions=[root.graphSnapshot.activeFunction||"begin"]
        if(s.zoom!==undefined){gameGraph.zoom=s.zoom;gameGraph.panX=s.panX||0;gameGraph.panY=s.panY||0;gameGraph.initialized=true}
        if(s.selectedNode&&(root.graphSnapshot.nodes||[]).some(n=>n.id===s.selectedNode))gameGraph.selectedNode=s.selectedNode
        restoringSession=false
    }
    function saveDocumentView(){
        let ref=Native.GameDocuments.activeRef;if(!ref||page!=="graph")return
        let views=Object.assign({},documentViews),cameras={}
        let title=root.graphSnapshot.graphId||root.graphSnapshot.title||""
        let ids=root.graphSnapshot.functionIds||{}
        let validKeys=Object.keys(ids).map(name=>ref+"::"+ids[name])
        // Renames/deletions must not grow a session beyond the native function budget.
        for(let key of Object.keys(gameGraph.cameras))if(validKeys.includes(key))cameras[key]=gameGraph.cameras[key]
        if(validKeys.includes(ref+"::"+title))cameras[ref+"::"+title]=[gameGraph.zoom,gameGraph.panX,gameGraph.panY]
        views[ref]={activeFunction:root.graphSnapshot.activeFunction||"",openFunctions:openFunctions.slice(),cameras:cameras,
            zoom:gameGraph.zoom,panX:gameGraph.panX,panY:gameGraph.panY,selectedNode:gameGraph.selectedNode}
        documentViews=views
    }
    function restoreDocumentView(){
        let view=documentViews[Native.GameDocuments.activeRef]||{},names=root.graphSnapshot.functions||[]
        if(view.activeFunction&&names.includes(view.activeFunction))graphOwner.selectFunction(view.activeFunction)
        openFunctions=Array.from(view.openFunctions||[root.graphSnapshot.activeFunction||"begin"]).filter(f=>names.includes(f))
        let active=root.graphSnapshot.activeFunction;if(active&&!openFunctions.includes(active))openFunctions=openFunctions.concat([active])
        gameGraph.syncGraphKey()
        if(view.zoom!==undefined){gameGraph.zoom=view.zoom;gameGraph.panX=view.panX;gameGraph.panY=view.panY;gameGraph.initialized=true}
        if(view.selectedNode&&(root.graphSnapshot.nodes||[]).some(n=>n.id===view.selectedNode))gameGraph.selectedNode=view.selectedNode
    }
    function selectDocument(model){
        saveDocumentView();switchingDocument=true
        try {if(model.kind==="graph"){if(!Native.GameDocuments.select(model.ref))return;page="graph";restoreDocumentView()}else page="scene"}
        finally {switchingDocument=false;checkpointSession()}
    }
    function requestCloseDocument(ref){closeDocumentRef=ref;let doc=Native.GameDocuments.documents.find(d=>d.ref===ref);if(doc&&doc.dirty)documentClose.open();else finishCloseDocument("discard")}
    function finishCloseDocument(disposition){
        if(disposition==="save"&&Native.Projects.active){projectClosePending=Native.Projects.save(projectContext());return}
        closeDocumentNow(disposition)
    }
    function closeDocumentNow(disposition){
        switchingDocument=true
        try {if(!Native.GameDocuments.closeDocument(closeDocumentRef,disposition)){feedbackToast.show("Документ не закрыт. Проверьте сохранение");return}
            let views=Object.assign({},documentViews);delete views[closeDocumentRef];documentViews=views
            let cameras=Object.assign({},gameGraph.cameras);for(let key of Object.keys(cameras))if(key.startsWith(closeDocumentRef+"::"))delete cameras[key]
            gameGraph.cameras=cameras;documentClose.close();if(!Native.GameDocuments.documents.length)page="scene";restoreDocumentView()
        }finally {switchingDocument=false;checkpointSession()}
    }
    function openGraphFile(ref,quiet){
        saveDocumentView();switchingDocument=true
        try {if(Native.GameDocuments.openFile(ref)){page="graph";restoreDocumentView();return true}if(!quiet)feedbackToast.show("Не удалось открыть Blueprint");return false}
        finally {switchingDocument=false;checkpointSession()}
    }
    function createGraphDocument(name,rotationExample){
        saveDocumentView();switchingDocument=true
        try {const folder=Native.Projects.active&&root.projectResources?Native.Folders.folder:"";if(!(rotationExample?Native.GameDocuments.createRotation(name,folder):Native.GameDocuments.create(name,folder)))return false;page="graph";restoreDocumentView();return true}
        finally {switchingDocument=false;checkpointSession()}
    }
    function menuEntries(level){
        if(level==="file")return [{id:"menu.root",label:"Меню",icon:"caret-right"},{id:"projects",label:"Проекты…",icon:"folder-open"},{id:"newProject",label:"Проект из текущей сцены…",icon:"folder-open"},{id:"newGraph",label:"Новый Blueprint",icon:"plus"},{id:"maps",label:"Открыть карту",icon:"folder-open"},{id:"save",label:"Сохранить",icon:"floppy-disk"},{id:"config",label:"Сохранить настройки сцены",icon:"gear-six"}].concat(page==="graph"?[{id:"closeDocument",label:"Закрыть документ",icon:"plus"}]:[])
        if(level==="view")return [{id:"menu.root",label:"Меню",icon:"caret-right"},{id:"menu.panels",label:"Панели",icon:"stack"},{id:"layout.reset",label:"Сбросить раскладку",icon:"arrow-clockwise"},{id:"hud",label:hudVisible?"Скрыть показатели":"Показатели рендера",icon:"sliders-horizontal"},{id:"focus",label:"Скрыть панели",icon:"arrows-out"}]
        if(level==="panels")return [{id:"menu.root",label:"Меню",icon:"caret-right"}].concat(panels.map(id=>({id:"panel."+id,label:panelDefinitions[id].title,icon:activePanel===id?"check":panelDefinitions[id].icon})))
        if(level==="world")return [{id:"menu.root",label:"Меню",icon:"caret-right"}].concat(root.worldGroups.map(label=>({id:"world."+label,label:label,icon:["Свет","Окружение","Небо","Солнце и Луна","Облака","Погода","Ветер"].includes(label)?"sun":"sliders-horizontal"})))
        if(level==="advanced")return [{id:"menu.root",label:"Меню",icon:"caret-right"},{id:"licenses",label:"Лицензии",icon:"stack"},{id:"diagnostics",label:"Экспорт диагностики",icon:"folder-open"}]
        return [{id:"menu.file",label:"Файл",icon:"folder-open"},{id:"menu.view",label:"Вид",icon:"eye"},{id:"menu.world",label:"Мир",icon:"sun"},{id:"settings",label:"Оформление",icon:"gear-six"},{id:"menu.advanced",label:"Дополнительно",icon:"dots-three"}]
    }
    function menuAction(id){
        if(id.startsWith("menu.")){appMenu.level=id.substring(5);appMenu.openAtPoint(workspace,8,header.height);return}
        if(id.startsWith("panel.")){togglePanel(id.substring(6));return}
        if(id.startsWith("world.")){page="scene";worldGroup=id.substring(6);sceneDock="world";command("world.inspect");return}
        if(id==="layout.reset"){workspaceFocus=false;sceneDock="";graphDock="";panelFraction=.4;landscapeFraction=.44;return}
        if(id==="newGraph"){createGraph.open();return}
        if(id==="newProject"){createProject.open();return}
        if(id==="projects"){Native.Projects.refreshProjects();projectHome.open();return}
        if(id==="closeDocument"){requestCloseDocument(Native.GameDocuments.activeRef);return}
        if(id==="save"){saveDocument();return}
        if(id==="maps"){page="scene";mapsMode=true;sceneDock="assets"}
        else if(id==="config")command("config.save")
        else if(id==="hud")hudVisible=!hudVisible
        else if(id==="settings")openSettings()
        else if(id==="focus")workspaceFocus=true
        else if(id==="licenses"){licenseDialog.document=Native.Preferences.licenses();if(licenseDialog.document)licenseDialog.open();else feedbackToast.show("Не удалось открыть лицензии")}
        else if(id==="diagnostics")command("diagnostics.export")
    }
    function openFunction(name){if(!graphOwner)return;if(!openFunctions.includes(name))openFunctions=openFunctions.concat([name]);root.graphOwner.selectFunction(name);checkpointSession()}
    function functionTitle(name){for(let row of root.graphSnapshot.events||[])if(row.function===name)return row.label||row.name;return name}
    function primaryEvent(name){return (root.graphSnapshot.events||[]).some(e=>e.name==="BeginPlay"&&e.function===name)}
    function closeFunction(name){let next=openFunctions.filter(f=>f!==name);if(!next.length)return;openFunctions=next;if(root.graphSnapshot.activeFunction===name)root.graphOwner.selectFunction(next[0]);checkpointSession()}
    function command(op,args) {
        let request=Object.assign({},args||{});request.op=op;request.revision=snapshot.revision||"-1"
        request.requestId="qt-"+Date.now()+"-"+(++requestSerial)
        request.documentId=snapshot.documentId||"";request.entityId=snapshot.selectedId||"";request.ownerEpoch=snapshot.ownerEpoch||""
        commandRequested(JSON.stringify(request))
        return request.requestId
    }
    function requestAssets(){command("asset.list",{type:assetType,query:query,cursor:"NONE",generation:"0"})}
    function assetTypeTitle(type){return ({MODEL:"Модель",GLB:"Модель",MATERIAL:"Материал",TEXTURE:"Текстура",IBL:"Освещение",VFX:"VFX",ANIMATION:"Анимация",SCENE:"Сцена",OTHER:"Файл"})[type]||"Ресурс"}
    function resourceOrigin(){return projectResources?"project":filesMode?"files":"library"}
    function projectResourceRows(){
        const folder=Native.Folders.folder||"",q=root.query.toLowerCase()
        const sourceRows=Array.from(Native.GameDocuments.resources)
        const refs=sourceRows.map(r=>r.ref)
        let rows=Array.from(Native.Folders.rows).filter(r=>r.directory||!refs.includes(r.path)).map(r=>Object.assign({},r,{fileResource:true,hasContents:r.hasContents||r.directory&&refs.some(ref=>ref.startsWith(r.path+"/"))}))
        rows=rows.concat(sourceRows.filter(r=>(r.ref.includes("/")?r.ref.substring(0,r.ref.lastIndexOf("/")):"")===folder))
        if(!folder)rows=rows.concat(Array.from(Native.Projects.maps).map(r=>({ref:r.id,name:r.label,mapResource:true,type:"SCENE",safe:true})))
        return rows.filter(r=>String(r.name||"").toLowerCase().includes(q))
    }
    function resourceKey(row,origin){return origin+":"+Native.Folders.scope+":"+String(row.ref||row.path||row.id||"")}
    function activateResource(row,origin){
        if(origin!==resourceOrigin())return
        resourceSelectionKey=resourceKey(row,origin)
        if(origin==="project"){
            if(row.mapResource){root.page="scene";root.sceneDock="";return}
            if(row.fileResource){if(Native.Folders.activate(row.path)){root.query="";if(!row.directory){root.fileDetails=true;assetDetails.open()}}return}
            root.openGraphFile(row.ref,false)
        }
        else if(origin==="files"){
            if(Native.Folders.activate(row.path)&&!row.directory){
                if(!(row.name.toLowerCase().endsWith(".json")&&root.openGraphFile(row.path,true))){root.fileDetails=true;assetDetails.open()}
            }
            if(row.directory)root.query=""
        }else {root.requestedAssetId=row.id;root.command("asset.inspect",{assetId:row.id})}
    }
    function resourceMenu(row,origin,anchor){
        resourceSelectionKey=resourceKey(row,origin)
        resourceContext={row:Object.assign({},row),origin:origin,scope:Native.Folders.scope}
        resourceActions.openAt(anchor)
    }
    function resourceAction(action){
        let context=resourceContext,row=context.row||{}
        if(context.scope!==Native.Folders.scope||context.origin!==resourceOrigin())return
        if(action==="open"){activateResource(row,context.origin);return}
        if(action==="copy"){Native.Folders.copyPath(row.path);return}
        if(action==="rename"){folders.openFolder(row.path,row.name,row.folderColor||"#247581");return}
        if(action==="trash"){folders.openDelete(row.path,row.name);return}
        if(action==="color"){
            const scope=context.scope,path=row.path
            workspaceColor.edit(row.folderColor||"#247581",false,function(value){
                if(scope!==Native.Folders.scope)return {accepted:false,message:"Проект изменился. Выберите папку снова"}
                return Native.Folders.setFolderColor(path,value)
            },"Цвет вставки папки")
        }
    }
    function togglePanel(id){if(page==="graph")graphDock=graphDock===id?"":id;else sceneDock=sceneDock===id?"":id;if(id==="assets"&&!filesMode&&!projectResources)requestAssets();if(id==="world")command("world.inspect");viewportDelay.restart()}
    function openMap(id){pendingMapId=id;if(snapshot.dirty)mapSwitch.open();else command("map.open",{id:id,discardChanges:false})}
    function openAssets(){page="scene";togglePanel("assets")}
    function saveDocument(){
        if(page==="settings")return Native.Preferences.save()
        if(Native.Projects.active)return Native.Projects.save(projectContext())
        if(page==="graph"){if(!graphOwner)return false;let accepted=root.graphOwner.action("save");if(accepted)Native.Folders.refresh();return accepted}
        if(!sceneEditable){feedbackToast.show("Для этой сцены сохранение изменений недоступно");return false}
        command("save");return true
    }
    function projectContext(){return {editableScene:sceneEditable,sceneKind:snapshot.sceneKind||"resident",ownerEpoch:snapshot.ownerEpoch||"",revision:snapshot.revision||"-1",documentId:snapshot.documentId||"",documentName:sceneTitle}}
    SolumDialog {
        id:projectSettings;objectName:"editor.projectSettingsDialog";theme:skin;modal:true;preferredWidth:380;padding:14
        property string selectedMap:""
        onVisibleChanged:root.invalidateViewport()
        onOpened:{projectTitle.text=Native.Projects.title;selectedMap=Native.Projects.mainMapId}
        background:Rectangle{color:skin.surface;border.color:skin.line;radius:skin.radius}
        contentItem:ColumnLayout{
            spacing:12
            Text{text:"Настройки проекта";color:skin.text;font.pixelSize:skin.fontSize+2;font.weight:Font.DemiBold}
            ValueField{id:projectTitle;objectName:"project.settings.name";theme:skin;Layout.fillWidth:true;horizontalAlignment:Text.AlignLeft;maximumLength:256}
            PropertyRow{theme:skin;Layout.fillWidth:true;descriptor:({id:"project.mainMap",label:"Стартовая карта",type:"enum",choices:Native.Projects.maps});value:projectSettings.selectedMap;onCommit:v=>projectSettings.selectedMap=v}
            Text{text:"Открывается вместе с проектом";color:skin.muted;font.pixelSize:skin.fontSize-1;Layout.fillWidth:true;wrapMode:Text.WordWrap}
        }
        footer:RowLayout{
            SolumButton{theme:skin;text:"Отмена";enabled:!Native.Projects.busy;onClicked:projectSettings.close()}
            Item{Layout.fillWidth:true}
            SolumButton{objectName:"project.settings.save";theme:skin;text:"Сохранить";enabled:!Native.Projects.busy&&projectTitle.text.trim().length>0&&projectSettings.selectedMap!=="";onClicked:Native.Projects.save(Object.assign(root.projectContext(),{projectDisplayName:projectTitle.text,projectMainMap:projectSettings.selectedMap}))}
        }
    }
    function requestProjectOpen(row){
        pendingProject={key:row.key,manifestHash:row.manifestHash,title:row.title};projectHome.close()
        if(snapshot.dirty||Native.GameDocuments.documents.some(d=>d.dirty))projectSwitch.open()
        else beginProjectOpen("clean")
    }
    function beginProjectOpen(disposition){
        projectSwitch.close()
        if(!Native.Projects.openProject(pendingProject.key||"",pendingProject.manifestHash||"",projectContext(),disposition))
            feedbackToast.show("Не удалось открыть проект. Текущие изменения оставлены.")
    }
    function openSettings(){settingsReturn=page;page="settings"}
    function navigateBack(){
        if(Native.Projects.busy)return
        if(projectSettings.visible){projectSettings.close();return}
        if(projectSwitch.visible){projectSwitch.close();return}
        if(projectHome.visible){if(root.snapshot.sceneKind!=="cold")projectHome.close();return}
        if(scenePlaying){command("scene.play.stop");return}
        if(playing||scenePreviewId){stopScenePreview();return}
        if(objectPreview.visible){objectPreview.close();return}
        if(documentClose.visible){documentClose.close();return}
        if(createProject.visible){createProject.close();return}
        if(createGraph.visible){createGraph.close();return}
        if(mapSwitch.visible){mapSwitch.close();return}
        if(resourceCreate.visible){resourceCreate.close();return}
        if(licenseDialog.visible){licenseDialog.close();return}
        if(memberDelete.visible){memberDelete.close();return}
        if(referenceResults.visible){referenceResults.close();return}
        if(memberActions.visible){memberActions.close();return}
        if(workspaceColor.visible){workspaceColor.close();return}
        if(assetDetails.visible){assetDetails.close();return}
        if(assetFilter.visible){assetFilter.close();return}
        if(fileSort.visible){fileSort.close();return}
        if(resourceActions.visible){resourceActions.close();return}
        if(variableDialog.visible){variableDialog.close();return}
        if(eventDialog.visible){eventDialog.close();return}
        if(appMenu.visible){appMenu.close();return}
        if(workspaceFocus){workspaceFocus=false;return}
        if(page==="settings"){page=settingsReturn;return}
        if(page==="graph"&&gameGraph.handleBack())return
        if(activePanel){if(page==="graph")graphDock="";else sceneDock="";return}
        if(page!=="scene")page="scene"
    }
    function invalidateViewport(){
        // Close the old touch aperture immediately; publish new geometry after polish.
        if(lastViewport.active){lastViewport=Object.assign({},lastViewport,{active:false});command("ui.viewport",{active:false})}
        if(!dockDragging)viewportDelay.restart()
    }
    function publishViewport(){
        if(page!=="scene"||modalBlocked||!Boolean(snapshot.sceneReady)){lastViewport=Object.assign({},lastViewport,{active:false});command("ui.viewport",{active:false});return}
        if(root.width<=0||root.height<=0||viewport.width<=0||viewport.height<=0)return
        let p=viewport.mapToItem(root,0,0),rail=root.workspaceFocus?0:48,topTools=root.workspaceFocus?skin.target:0,availableWidth=viewport.width-rail,availableHeight=viewport.height-topTools
        if(dock.visible){if(wide)availableWidth=Math.max(0,dock.x-viewport.x-rail);else availableHeight=Math.max(0,dock.y-viewport.y-topTools)}
        // Surface size stays fixed while panels move. Only the camera-input aperture changes.
        lastViewport=({x:p.x/root.width,y:p.y/root.height,width:viewport.width*uiScale/root.width,height:viewport.height*uiScale/root.height,
            inputX:(p.x+rail*uiScale)/root.width,inputY:(p.y+topTools*uiScale)/root.height,inputWidth:Math.max(0,availableWidth)*uiScale/root.width,inputHeight:availableHeight*uiScale/root.height,
            active:true,qmlWidth:root.width,qmlHeight:root.height,qtDpr:Screen.devicePixelRatio,uiScale:uiScale})
        command("ui.viewport",lastViewport)
    }
    onSnapshotJsonChanged: {try{let next=JSON.parse(snapshotJson);if(next&&typeof next==="object"&&!Array.isArray(next)){
        let readyChanged=Boolean(snapshot.sceneReady)!==Boolean(next.sceneReady)
        snapshot=next
        if((next.worldSchema||[]).length&&!worldGroups.includes(worldGroup))worldGroup=worldGroups[0]
        Native.Projects.observeScene(next.ownerEpoch||"")
        Native.Projects.consume(next.projectSceneJson||"{}",next.commandResult||({}))
        if(readyChanged)invalidateViewport()
        if(requestedAssetId&&next.inspectedAsset&&next.inspectedAsset.id===requestedAssetId){fileDetails=false;assetDetails.open()}
        let result=next.commandResult||({});if(result.serial&&result.serial!==lastCommandSerial){lastCommandSerial=result.serial;if(!result.accepted||result.op==="save"||result.op==="diagnostics.export")feedbackToast.show(result.message||result.reason)
            if(result.op==="asset.import.complete"&&result.accepted){filesMode=false;mapsMode=false;requestAssets();feedbackToast.show(result.message)}
            if(result.op==="graph.preview.begin"&&result.requestId===previewBeginRequest){previewBeginRequest="";if(result.accepted&&previewOwner===graphOwner&&graphOwner.startObjectPreview(objectPreview.output)){page="scene";sceneDock=""}else stopScenePreview()}
            if(result.op==="graph.preview.step"&&!result.accepted)stopScenePreview()
            if(saveThenOpenMap&&result.op==="save"){saveThenOpenMap=false;if(result.accepted){mapSwitch.close();command("map.open",{id:pendingMapId,discardChanges:false})}}}
    }}catch(error){}}
    onTelemetryJsonChanged: {try{let next=JSON.parse(telemetryJson);if(next&&typeof next==="object"&&!Array.isArray(next))telemetry=next}catch(error){}}
    onHudVisibleChanged: command("telemetry.visible",{visible:hudVisible})
    Connections {target:Native.Projects
        function onCommandRequested(json){root.commandRequested(json)}
        function onFinished(saved,message){feedbackToast.show(message);if(saved){Native.Folders.refresh();if(projectSettings.visible)projectSettings.close()}
            if(root.saveThenOpenProject){root.saveThenOpenProject=false;if(saved)root.beginProjectOpen("clean")}
            if(root.projectClosePending){root.projectClosePending=false;if(saved){
                root.closeDocumentNow("save")
            }}
            if(root.saveThenOpenMap&&Native.Projects.active){root.saveThenOpenMap=false;if(saved){mapSwitch.close();root.command("map.open",{id:root.pendingMapId,discardChanges:false})}}
        }
        function onOpened(accepted,message){feedbackToast.show(message);if(!accepted&&root.snapshot.sceneKind==="cold")projectHome.open();if(accepted){
            root.switchingDocument=true;root.documentViews=({});gameGraph.cameras=({});gameGraph.selectedNode=""
            root.page="scene";root.sceneDock="";root.graphDock="";root.query="";root.objectQuery="";root.filesMode=false;root.mapsMode=false;root.projectResources=true
            root.requestedAssetId="";root.fileDetails=false;assetDetails.close();root.switchingDocument=false;root.checkpointSession()
        }}
    }
    onBackSerialChanged: navigateBack()
    onHostResumeSerialChanged: {invalidateViewport();loadingBackdropRequested(loadingRequested)}
    onLoadingRequestedChanged: loadingBackdropRequested(loadingRequested)
    onModalBlockedChanged: publishViewport()
    onPageChanged: {feedbackToast.close();invalidateViewport();checkpointSession()}
    onSceneDockChanged: {invalidateViewport();checkpointSession()}
    onGraphDockChanged: checkpointSession()
    property var cachedFunctionIds: ({})
    onGraphOwnerChanged: {
        // The owner notification may precede dependent QML binding evaluation.
        let model=graphOwner?graphOwner.snapshot:({})
        if(graphOwner){cachedFunctionIds=Object.assign({},model.functionIds||{});if(!restoringSession)openFunctions=[model.activeFunction||"begin"]}
        else {cachedFunctionIds=({});openFunctions=[];if(page==="graph")page="scene"}
        if(variableDialog)variableDialog.close();if(eventDialog)eventDialog.close();if(memberActions)memberActions.close();if(memberDelete)memberDelete.close();if(objectPreview)objectPreview.close()
    }
    onPanelFractionChanged: checkpointSession()
    onLandscapeFractionChanged: checkpointSession()
    onQueryChanged: checkpointSession()
    onObjectQueryChanged: checkpointSession()
    onAssetTypeChanged: checkpointSession()
    onFilesModeChanged: checkpointSession()
    onShowFolderTreeChanged: checkpointSession()
    onWorkspaceFocusChanged: {invalidateViewport();checkpointSession()}
    onWideChanged: invalidateViewport()
    onUiScaleChanged: invalidateViewport()
    onWidthChanged: invalidateViewport()
    onHeightChanged: invalidateViewport()
    Window.onWindowChanged: if(Window.window)Window.window.color="transparent"
    Component.onCompleted: {if(Window.window)Window.window.color="transparent";restoreSession();viewportDelay.restart();if(Native.Projects.takeHomeRequest())projectHome.open()}
    Theme { id: baseTheme; preferences: Native.Preferences; popupParent: workspace; popupScale: root.uiScale; colorPicker: workspaceColor }
    ScopedTheme { id: skin; base: baseTheme; componentType: "panel"; elementId: "editor.shell" }
    ResourcePresentation { id: resourcePresentation }
    ColorEditor { id: workspaceColor; objectName: "editorColor"; theme: skin }
    SolumToast { id: feedbackToast;theme: skin }
    FolderActions { id: folders; theme: skin; fileSource: Native.Folders; onActiveChanged: viewportDelay.restart() }
    Item {
        id: workspace; width: root.width/root.uiScale; height: root.height/root.uiScale; scale: root.uiScale; transformOrigin: Item.TopLeft
        enabled:!Native.Projects.busy
        Rectangle {
            id: header; width: parent.width; height: root.workspaceFocus?0:root.wide?42:46; visible: !root.workspaceFocus; color: skin.surface
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; spacing: 3
                SolumButton { objectName:"editor.scenePlay";theme:skin;iconOnly:true;iconName:root.scenePlaying?"square":"play";text:root.scenePlaying?"Стоп":"Играть";visible:root.page==="scene"&&Boolean(root.snapshot.sceneReady);enabled:root.scenePlaying||(!root.modalBlocked&&root.snapshot.canPlay===true);onClicked:root.command(root.scenePlaying?"scene.play.stop":"scene.play.start") }
                SolumButton { objectName:"editor.projectSettings";theme:skin;iconOnly:true;iconName:"gear-six";text:"Настройки проекта";visible:Native.Projects.active&&root.page==="scene";enabled:!Native.Projects.busy&&!root.playing;onClicked:projectSettings.open() }
                SolumButton { theme: skin; iconOnly: true; iconName: root.page==="settings"?"caret-right":"dots-three"; iconRotation: root.page==="settings"?180:0; text: root.page==="settings"?"Назад":"Меню"; onClicked: {if(root.page==="settings")root.navigateBack();else{appMenu.level="root";appMenu.openAt(this)}} }
                Text { visible: !root.wide||root.page==="settings";Layout.fillWidth: true; text: root.page==="settings"?"Настройки":root.documentTitle+((root.page==="graph"?root.graphSnapshot.dirty:root.snapshot.dirty)?" *":""); color: skin.text; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight }
                Flickable { visible:root.wide&&root.page!=="settings";Layout.fillWidth:true;Layout.preferredHeight:header.height;contentWidth:wideDocuments.implicitWidth;contentHeight:height;clip:true;boundsBehavior:Flickable.StopAtBounds
                    Row { id:wideDocuments;height:parent.height
                        Repeater { model:root.documentTypes
                            Row { required property var modelData;height:header.height
                                SolumButton { theme:skin;variant:"document";height:header.height;text:parent.modelData.title+(parent.modelData.dirty?" *":"");iconName:parent.modelData.icon;selected:root.page===parent.modelData.kind&&(parent.modelData.kind!=="graph"||Native.GameDocuments.activeRef===parent.modelData.ref);onClicked:root.selectDocument(parent.modelData) }
                                SolumButton { visible:parent.modelData.kind==="graph";theme:skin;iconOnly:true;iconName:"plus";iconRotation:45;height:header.height;text:"Закрыть документ";onClicked:root.requestCloseDocument(parent.modelData.ref) }
                            }
                        }
                    }
                }
                SolumButton { objectName: "editor.undo"; visible: root.page!=="settings"; theme: skin; iconOnly: true; iconName: "arrow-u-up-left"; text: "Отменить"; enabled: root.page==="graph"?((root.graphSnapshot.state||({})).undo_depth||0)>0:root.sceneEditable&&(root.snapshot.undoCount||0)>0; onClicked: {if(root.page==="graph")root.graphOwner.action("undo");else root.command("undo")} }
                SolumButton { objectName: "editor.redo"; visible: root.page!=="settings"; theme: skin; iconOnly: true; iconName: "arrow-u-up-right"; text: "Повторить"; enabled: root.page==="graph"?((root.graphSnapshot.state||({})).redo_depth||0)>0:root.sceneEditable&&(root.snapshot.redoCount||0)>0; onClicked: {if(root.page==="graph")root.graphOwner.action("redo");else root.command("redo")} }
                SolumButton { objectName:"editor.play";theme:skin;iconName:"play";text:root.scenePreviewId?"Стоп":"Превью";visible:root.page==="graph"||Boolean(root.scenePreviewId);enabled:Boolean(root.scenePreviewId)||Boolean(root.graphOwner)&&root.sceneEditable&&Boolean(root.snapshot.selectedId)&&root.snapshot.selectedId!=="NONE";onClicked:{if(root.scenePreviewId)root.stopScenePreview();else if(root.graphOwner&&root.graphOwner.preparePreviewInstance())objectPreview.open()} }
                SolumButton { objectName: "editor.save"; theme: skin; iconOnly: true; iconName: "floppy-disk"; text: "Сохранить"; enabled: !root.playing&&(root.page==="settings"||root.page==="graph"&&Boolean(root.graphOwner&&root.graphOwner.ready)||root.page==="scene"&&(root.sceneEditable||Native.Projects.active)); onClicked: {if(root.page==="settings")Native.Preferences.save();else root.saveDocument()} }
            }
        }
        Rectangle {
            id: documents; y: header.height; width: parent.width; height: !root.wide&&!root.workspaceFocus&&root.page!=="settings"?38:0; visible: height>0
            color: skin.surface
            Flickable { anchors.fill:parent;anchors.leftMargin:8;clip:true;contentWidth:documentChips.implicitWidth;contentHeight:height;boundsBehavior:Flickable.StopAtBounds
            Row { id:documentChips;height:parent.height; spacing: 2
            Repeater {
                model: root.documentTypes
                Row { required property var modelData;height:documents.height
                    SolumButton { objectName:"tab:"+parent.modelData.id;theme:skin;variant:"document";height:documents.height;iconName:parent.modelData.icon;text:parent.modelData.title+(parent.modelData.dirty?" *":"");selected:root.page===parent.modelData.kind&&(parent.modelData.kind!=="graph"||Native.GameDocuments.activeRef===parent.modelData.ref);onClicked:root.selectDocument(parent.modelData) }
                    SolumButton { visible:parent.modelData.kind==="graph";theme:skin;iconOnly:true;iconName:"plus";iconRotation:45;height:documents.height;text:"Закрыть документ";onClicked:root.requestCloseDocument(parent.modelData.ref) }
                }
            }
            }
            }
        }
        Item {
            id: body; x: root.wide&&!root.workspaceFocus&&root.page!=="settings"?46:0; y: header.height+documents.height; width: parent.width-x; height: parent.height-y-(root.wide?0:navigation.height)
            Item { id: viewport; objectName: "editor.viewport"; anchors.fill: parent; visible: root.page==="scene"; onWidthChanged: root.invalidateViewport(); onHeightChanged: root.invalidateViewport() }
            Rectangle { anchors.fill: parent; color: skin.bg; visible: root.page!=="scene" }
            Column {
                visible: root.page==="scene"&&!root.workspaceFocus; x: 8; y: 12; width: 36; spacing: 2
                Repeater {
                    model: [{id:"MOVE",icon:"arrows-out-cardinal",title:"Перемещение"},{id:"ROTATE",icon:"arrow-clockwise",title:"Поворот"},{id:"SCALE",icon:"arrows-out",title:"Масштаб"}]
                    SolumButton { required property var modelData; width: 36; theme: skin; iconOnly: true; iconName: modelData.icon; text: modelData.title; selected: root.snapshot.gizmoMode===modelData.id; onClicked: root.command("gizmo.mode",{mode:modelData.id}) }
                }
            }
            Flickable { id:functionTabs;visible:root.page==="graph";width:parent.width;height:visible?32:0;clip:true;contentWidth:functionChips.implicitWidth;contentHeight:height;boundsBehavior:Flickable.StopAtBounds
                Row { id:functionChips;height:parent.height;spacing:2
                    Repeater { model:root.openFunctions
                        Row { required property string modelData;height:32
                            SolumButton { theme:skin;variant:"document";height:32;text:root.functionTitle(parent.modelData);selected:root.graphSnapshot.activeFunction===parent.modelData;onClicked:root.openFunction(parent.modelData) }
                            SolumButton { visible:root.openFunctions.length>1&&!root.primaryEvent(parent.modelData);theme:skin;iconOnly:true;iconName:"plus";iconRotation:45;height:32;text:"Закрыть вкладку функции";onClicked:root.closeFunction(parent.modelData) }
                        }
                    }
                }
            }
            GraphView { id: gameGraph; visible: root.page==="graph"; anchors.fill: parent; anchors.topMargin:functionTabs.height; theme: skin; owner: root.graphOwner;documentKey:Native.GameDocuments.activeRef;embedded: true; focusMode: root.workspaceFocus; externalSave:Native.Projects.active; onSaveRequested:root.saveDocument()
                onZoomChanged: sessionViewDelay.restart(); onPanXChanged: sessionViewDelay.restart(); onPanYChanged: sessionViewDelay.restart(); onSelectedNodeChanged: root.checkpointSession() }
            Rectangle {
                id: dock; objectName: "editor.panelDock"
                visible: !root.workspaceFocus&&Boolean(root.activePanel)&&root.page!=="settings"
                x: root.wide?Math.max(48,parent.width-width):0; y: root.wide?0:parent.height-height
                width: root.wide?Math.min(380,parent.width*root.landscapeFraction):parent.width; height: root.wide?parent.height:Math.min(parent.height*.9,Math.max(114,parent.height*root.panelFraction))
                color: skin.surface; border.color: skin.line; radius: root.wide?0:8
                onXChanged: root.invalidateViewport(); onYChanged: root.invalidateViewport(); onVisibleChanged: root.invalidateViewport()
                Rectangle { width: 38; height: 3; radius: 2; color: skin.line; anchors.horizontalCenter: parent.horizontalCenter; y: 6; visible: !root.wide }
                MouseArea { objectName: "editor.dockGrip"; x: 0; y: 0; z: 2; width: parent.width-44; height: 48; enabled: !root.wide; preventStealing: true
                    property real origin: 0; property real start: 0; property real startedAt: 0
                    onPressed: mouse=>{origin=mapToItem(body,mouse.x,mouse.y).y;start=root.panelFraction;startedAt=Date.now();root.dockDragging=true;viewportDelay.stop();root.invalidateViewport()}
                    onPositionChanged: mouse=>{if(pressed)root.panelFraction=Math.max(.15,Math.min(.88,start+(origin-mapToItem(body,mouse.x,mouse.y).y)/body.height))}
                    onReleased: {let values=[.18,.4,.65,.88],delta=root.panelFraction-start;let wanted=Date.now()-startedAt<230&&Math.abs(delta)>.04?root.panelFraction+(delta>0?.15:-.15):root.panelFraction;root.panelFraction=values.reduce((a,b)=>Math.abs(a-wanted)<Math.abs(b-wanted)?a:b);root.dockDragging=false;root.invalidateViewport()}
                    onCanceled: {root.dockDragging=false;root.invalidateViewport()}
                }
                ColumnLayout {
                    anchors.fill: parent; anchors.topMargin: root.wide?0:14; spacing: 0
                    RowLayout {
                        Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 8; Layout.preferredHeight: 34
                        SolumIcon { theme: skin; name: (root.panelDefinitions[root.activePanel]||{icon:"stack"}).icon; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
                        Text { Layout.fillWidth: true; text: (root.panelDefinitions[root.activePanel]||{title:""}).title; color: skin.text; font.pixelSize: skin.fontSize; font.weight: Font.DemiBold }
                        SolumButton { theme: skin; iconOnly: true; iconName: "caret-down"; text: "Свернуть панель"; onClicked: root.togglePanel(root.activePanel) }
                    }
                    Loader { id: panelLoader; Layout.fillWidth: true; Layout.fillHeight: true
                        sourceComponent: root.activePanel==="objects"?objectTree:root.activePanel==="assets"?assetBrowser:root.activePanel==="structure"?blueprintStructure:root.activePanel==="properties"?objectInspector:root.activePanel==="world"?worldInspector:null }
                }
            }
            Loader { anchors.fill: parent; active: root.page==="settings"; sourceComponent: settingsPage }
        }
        Rectangle {
            id: navigation; x: 0; y: root.wide?header.height+documents.height:parent.height-height; width: root.wide?46:parent.width; height: root.page==="settings"||root.workspaceFocus?0:root.wide?parent.height-y:46; visible: height>0; color: skin.surface
            GridLayout { anchors.top: parent.top; width: parent.width; columns: root.wide?1:root.panels.length; rowSpacing: 4; columnSpacing: 2
                Repeater { model: root.panels
                    SolumButton { required property string modelData; objectName: "panel:"+modelData; Layout.fillWidth: true; Layout.preferredHeight: root.wide?42:46; theme: skin; variant: "tab"; iconOnly: root.wide; iconName: root.panelDefinitions[modelData].icon; text: root.panelDefinitions[modelData].title; selected: root.activePanel===modelData; onClicked: root.togglePanel(modelData) }
                }
            }
        }
        SolumButton { visible: root.workspaceFocus; anchors.top: parent.top; anchors.right: parent.right; theme: skin; text: "Панели"; onClicked: root.workspaceFocus=false }
        Rectangle { visible: root.hudVisible&&root.page==="scene";anchors.right: parent.right;anchors.rightMargin: 8;y:header.height+documents.height+8;width: hudLabel.implicitWidth+16;height: hudLabel.implicitHeight+12;color: skin.surface;radius: skin.radius
            Text { id: hudLabel;anchors.centerIn: parent;color: skin.text;font.pixelSize: 11;text:(typeof root.telemetry.fps==="number"?root.telemetry.fps.toFixed(1):"—")+" FPS  ·  "+(typeof root.telemetry.renderCpuMs==="number"?root.telemetry.renderCpuMs.toFixed(1)+" ms CPU":"—")+"  ·  "+(root.telemetry.backendActual||"—") }
        }
        LoadingScreen {
            id: loadingPage; objectName: "editor.loadingScreen"; anchors.fill: parent; z: 50; theme: skin
            opacity: root.loadingRequested ? 1 : 0; visible: opacity>0
            showPoster: !root.loadingVideoReady
            Behavior on opacity { NumberAnimation { duration: 180 } }
            property string lastTitle: "Загрузка"
            readonly property string actualTitle: Native.Projects.busy ? (Native.Projects.message || "Работа с проектом") : (root.mapLoading.stage || "Загрузка сцены")
            onActualTitleChanged: if(root.loadingRequested)lastTitle=actualTitle
            onOpacityChanged: if(root.loadingRequested)lastTitle=actualTitle
            progress: {
                let p=root.mapLoading
                return !Native.Projects.busy && Number.isFinite(p.total) && p.total>0 && Number.isFinite(p.done)
                    ? Math.max(0,Math.min(1,p.done/p.total)) : -1
            }
            // Map loads report real engine stages (FilamentGlbPreviewActivity.openMeadowMapAsync);
            // anything else (project work, Laboratory) keeps the single actual-status row.
            readonly property string loadStage: root.mapLoading.stage||""
            readonly property string loadTarget: root.mapLoading.target||""
            readonly property var meadowStages: ["Чтение карты","Завершение прошлого кадра","Сборка геометрии","Загрузка текстур","Подготовка травы","Первый кадр"]
            readonly property int mapStageIndex: Native.Projects.busy || loadTarget!=="MEADOW" ? -1 : meadowStages.indexOf(loadStage)
            heading: !root.loadingRequested ? "Загрузка ресурсов" : Native.Projects.busy ? "Проект" : loadTarget==="MEADOW" ? "Карта · Meadow" : loadTarget==="GAMEPLAY_LAB" ? "Карта · Laboratory" : "Загрузка ресурсов"
            rows: mapStageIndex<0
                ? [{title:lastTitle,state:!root.loadingRequested && loadStage==="Готово" ? "done" : "active"}]
                : meadowStages.map((title,i)=>({title:title,state:i<mapStageIndex?"done":i===mapStageIndex?"active":"pending"}))
            NumberAnimation on spinnerAngle { from: 0; to: 360; duration: 1700; loops: Animation.Infinite; running: loadingPage.visible }
            MouseArea { anchors.fill: parent }
        }
    }
    SolumDialog { id:documentClose;objectName:"editor.documentClose";modal:true;theme: skin; preferredWidth: 350;padding:14
        background:Rectangle{color:skin.surface;border.color:skin.line;radius:skin.radius}
        contentItem:Text{text:"Сохранить изменения перед закрытием документа?";color:skin.text;font.pixelSize:skin.fontSize;wrapMode:Text.WordWrap}
        footer:ColumnLayout{
            SolumButton{theme:skin;Layout.fillWidth:true;text:"Сохранить";onClicked:root.finishCloseDocument("save")}
            SolumButton{theme:skin;Layout.fillWidth:true;text:"Не сохранять";onClicked:root.finishCloseDocument("discard")}
            SolumButton{theme:skin;Layout.fillWidth:true;text:"Отмена";onClicked:documentClose.close()}
        }
    }
    Popup {
        id:createProject;objectName:"editor.createProject";parent:Overlay.overlay
        x:0;y:0;width:root.width/root.uiScale;height:root.height/root.uiScale
        scale:root.uiScale;transformOrigin:Item.TopLeft;padding:0;modal:true;focus:true
        closePolicy:Popup.NoAutoClose
        enter:Transition{}
        exit:Transition{}
        onOpened:{createPage.feedback="";if(!(createPage.selectedKind===0?createPage.allowEmpty:createPage.allowScene))createPage.selectedKind=createPage.allowEmpty?0:1}
        onClosed:if(!Native.Projects.busy){root.saveThenOpenProject=false;if(root.snapshot.sceneKind==="cold")projectHome.open()}
        contentItem:Launcher.ProjectCreatePresentation {
            id:createPage;theme:skin;runtimeMode:true;projectName:""
            logoSource:"qrc:/qt/qml/Solum/EditorProbe/assets/brand/solum-lockup-teal.png"
            busy:Native.Projects.busy
            allowEmpty:["cold","empty","meadow"].includes(root.snapshot.sceneKind)
            allowScene:root.sceneEditable
            sceneImage:"qrc:/qt/qml/Solum/EditorProbe/assets/brand/project-alpine-concept.png"
            onBackRequested:createProject.close()
            onCreateRequested:(name,kind)=>{
                if(Native.Projects.busy)return
                const accepted=kind==="empty"
                    ?Native.Projects.createMapProject(name,createPage.startMapProfile,root.projectContext())
                    :Native.Projects.createFromScene(name,root.projectContext())
                if(accepted){createProject.close();createPage.projectName=""}
                else createPage.feedback=Native.Projects.message||"Не удалось создать проект. Изменения сохранены в текущей сессии."
            }
        }
        onVisibleChanged:root.invalidateViewport()
    }
    SolumDialog { id:createGraph;objectName:"editor.createGraph";modal:true;theme: skin; preferredWidth: 350;padding:14
        property string feedback:""
        property bool rotationExample:false
        onOpened:{newGraphName.text="";feedback="";newGraphName.forceActiveFocus()}
        background:Rectangle{color:skin.surface;border.color:skin.line;radius:skin.radius}
        contentItem:ColumnLayout{
            Text{text:"Новый Blueprint";color:skin.text;font.pixelSize:skin.fontSize}
            ValueField{id:newGraphName;theme:skin;Layout.fillWidth:true;placeholderText:"Название";horizontalAlignment:Text.AlignLeft;maximumLength:64}
            PropertyRow{theme:skin;Layout.fillWidth:true;descriptor:({id:"newGraph.example",label:"Основа",type:"enum",choices:[{id:"empty",label:"Пустой Blueprint"},{id:"rotation",label:"Вращение объекта"}]});value:createGraph.rotationExample?"rotation":"empty";onCommit:v=>createGraph.rotationExample=v==="rotation"}
            Text{visible:text!=="";text:createGraph.feedback;color:skin.muted;Layout.fillWidth:true;wrapMode:Text.WordWrap;font.pixelSize:skin.fontSize}
        }
        footer:RowLayout{
            SolumButton{theme:skin;text:"Отмена";onClicked:createGraph.close()}
            Item{Layout.fillWidth:true}
            SolumButton{theme:skin;text:"Создать";onClicked:{if(root.createGraphDocument(newGraphName.text,createGraph.rotationExample))createGraph.close();else createGraph.feedback="Не удалось создать документ. Проверьте имя и открытые файлы"}}
        }
    }
    Popup {
        id:projectHome;objectName:"editor.projectHome";parent:Overlay.overlay
        x:0;y:0;width:root.width/root.uiScale;height:root.height/root.uiScale
        scale:root.uiScale;transformOrigin:Item.TopLeft;padding:0;modal:true;focus:true
        closePolicy:root.snapshot.sceneKind==="cold"?Popup.NoAutoClose:Popup.CloseOnEscape
        enter:Transition{}
        exit:Transition{}
        contentItem:Launcher.ProjectHomePresentation {
            id:projectPage;theme:skin;runtimeMode:true
            logoSource:"qrc:/qt/qml/Solum/EditorProbe/assets/brand/solum-lockup-teal.png"
            busy:Native.Projects.busy;canCreate:root.sceneEditable||["cold","empty","meadow"].includes(root.snapshot.sceneKind)
            canReturn:Boolean(root.snapshot.sceneReady)
            hasMore:Native.Projects.hasMoreProjects
            projectCount:Native.Projects.projectCount;checkpointBytes:Native.Projects.checkpointBytes
            listMessage:Native.Projects.listReason==="PROJECT_LIST_READY"?""
                :Native.Projects.listReason==="PROJECT_LIST_GENERATION_STALE"?"Список изменился. Обновите его."
                :Native.Projects.projectListTruncated?"Показана часть проектов":"Не удалось прочитать список проектов."
            projects:Array.from(Native.Projects.projects).map(row=>Object.assign({},row,{
                date:row.modifiedMs>0?Qt.formatDateTime(new Date(Number(row.modifiedMs)),"d MMM, hh:mm"):"—",
                size:projectPage.dataSize(Number(row.checkpointBytes)),type:row.mainMapName||"3D",
                // Stable template illustration, NOT an unproven map thumbnail.
                image:"qrc:/qt/qml/Solum/EditorProbe/assets/brand/project-alpine-concept.png",
                openable:row.metadataValid&&row.version===2
            }))
            onNewProjectRequested:{projectHome.close();createProject.open()}
            onContinueRequested:row=>root.requestProjectOpen(row)
            onRefreshRequested:Native.Projects.refreshProjects()
            onMoreRequested:Native.Projects.moreProjects()
            onReturnRequested:projectHome.close()
        }
        onVisibleChanged:root.invalidateViewport()
    }
    SolumDialog {id:projectSwitch;objectName:"editor.projectSwitch";theme: skin; modal:true;preferredWidth:350;padding:14;
        background:Rectangle{color:skin.surface;border.color:skin.line;radius:skin.radius}
        contentItem:ColumnLayout{spacing:10
            Text{text:"Сохранить изменения перед открытием проекта?";color:skin.text;font.pixelSize:skin.fontSize;Layout.fillWidth:true;wrapMode:Text.WordWrap}
            SolumButton{theme:skin;Layout.fillWidth:true;text:Native.Projects.active?"Сохранить и открыть":"Сохранить как проект…";onClicked:{root.saveThenOpenProject=true;projectSwitch.close();if(Native.Projects.active){if(!Native.Projects.save(root.projectContext()))root.saveThenOpenProject=false}else createProject.open()}}
            SolumButton{theme:skin;objectName:"project.discardAndOpen";Layout.fillWidth:true;text:"Не сохранять и открыть";onClicked:root.beginProjectOpen("discard")}
            SolumButton{theme:skin;Layout.fillWidth:true;text:"Отмена";onClicked:projectSwitch.close()}
        }
    }
    Rectangle {id:projectWait;objectName:"project.wait";anchors.fill:parent;z:1000;visible:Native.Projects.busy;color:"#99000000"
        MouseArea{anchors.fill:parent}
        Rectangle{anchors.centerIn:parent;width:Math.min(parent.width-24,330);height:waitContent.implicitHeight+28;color:skin.surface;radius:skin.radius;border.color:skin.line
            ColumnLayout{id:waitContent;anchors.centerIn:parent;width:parent.width-28;spacing:10
                Text{text:Native.Projects.message||"Открытие проекта…";color:skin.text;Layout.fillWidth:true;wrapMode:Text.WordWrap;font.pixelSize:skin.fontSize}
                SolumButton{theme:skin;Layout.fillWidth:true;text:"Повторить восстановление";visible:Native.Projects.phase==="open.recovery"||Native.Projects.phase==="open.observe";onClicked:{if(!Native.Projects.retryOpenRollback())Native.Projects.cancel("PROJECT_OPEN_OBSERVATION_RETRY")}}
                SolumButton{theme:skin;Layout.fillWidth:true;text:"Отмена";visible:Native.Projects.phase!=="open.recovery"&&Native.Projects.phase!=="open.observe";onClicked:Native.Projects.cancel("PROJECT_USER_CANCELLED")}
            }
        }
    }
    Component { id: worldInspector
        ColumnLayout { spacing: 4
            RowLayout { Layout.fillWidth:true;Layout.leftMargin:8;Layout.rightMargin:8
                PropertyRow { Layout.fillWidth:true;theme:skin;descriptor:({id:"world.section",label:"Раздел",type:"enum",choices:root.worldGroups.map(s=>({id:s,label:s}))});value:root.worldGroup;onCommit:v=>root.worldGroup=v }
                SolumButton { theme:skin;iconOnly:true;iconName:"arrow-clockwise";text:"Обновить";onClicked:root.command("world.inspect") }
            }
            ScrollView { id: worldScroll; Layout.fillWidth:true;Layout.fillHeight:true;contentWidth:availableWidth;clip:true
                ColumnLayout { width:worldScroll.availableWidth;spacing:8
                    Text {
                        visible:!(root.snapshot.worldSchema||[]).some(r=>r.group===root.worldGroup)
                        text:root.worldGroup==="Orrery"?"Откройте Meadow, чтобы настроить небо и время суток.":"В этом разделе пока нет доступных настроек."
                        color:skin.muted;font.pixelSize:skin.fontSize;wrapMode:Text.WordWrap; Layout.fillWidth:true;Layout.margins:12
                    }
                    PropertyInspector { objectName:"world.properties"; Layout.fillWidth:true;Layout.margins:12;theme:skin;schema:(root.snapshot.worldSchema||[]).filter(r=>r.group===root.worldGroup);values:root.snapshot.worldValues||({});deferNumberGesture:true
                        onCommit:(id,value)=>root.command("world.set",{id:id,value:value}) }
                    Repeater { model:(root.snapshot.worldSchema||[]).filter(r=>r.group===root.worldGroup&&root.snapshot.worldActual&&root.snapshot.worldActual[r.id]!==undefined&&root.snapshot.worldActual[r.id]!==root.snapshot.worldValues[r.id])
                        Text { required property var modelData;Layout.fillWidth:true;Layout.margins:12;text:modelData.label+": применено "+root.snapshot.worldActual[modelData.id];color:skin.muted;font.pixelSize:11;wrapMode:Text.WordWrap }
                    }
                    RowLayout { visible:root.worldGroup==="VFX";Layout.margins:12
                        SolumButton { theme:skin;text:"Повторить";onClicked:root.command("vfx.preview") }
                        SolumButton { theme:skin;text:"Остановить";onClicked:root.command("vfx.stop") }
                    }
                    SolumButton { visible:root.worldGroup==="Камера";Layout.margins:12;theme:skin;text:"Общий вид";onClicked:root.command("camera.frame") }
                }
            }
        }
    }
    SolumDialog { id:mapSwitch;objectName:"editor.mapSwitch";modal:true;theme: skin; preferredWidth: 360;padding:14
        onClosed:root.saveThenOpenMap=false
        background:Rectangle{color:skin.surface;border.color:skin.line;radius:skin.radius}
        contentItem:Text{text:"Сохранить изменения сцены перед открытием карты?";color:skin.text;wrapMode:Text.WordWrap;font.pixelSize:skin.fontSize}
        footer:ColumnLayout{
            SolumButton{theme:skin;Layout.fillWidth:true;text:"Сохранить и открыть";enabled:!root.saveThenOpenMap;onClicked:{root.saveThenOpenMap=true;if(Native.Projects.active){if(!Native.Projects.save(root.projectContext()))root.saveThenOpenMap=false}else root.command("save")}}
            SolumButton{theme:skin;Layout.fillWidth:true;text:"Не сохранять";onClicked:{mapSwitch.close();root.command("map.open",{id:root.pendingMapId,discardChanges:true})}}
            SolumButton{theme:skin;Layout.fillWidth:true;text:"Отмена";onClicked:mapSwitch.close()}
        }
    }
    Component {
        id: objectTree
        ColumnLayout {
            spacing: 6
            SolumSearchField { Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12; theme: skin; placeholderText: "Найти объект"; text: root.objectQuery; onTextEdited: root.objectQuery=text }
            ListView { Layout.fillWidth: true; Layout.fillHeight: true; clip: true; reuseItems: true; cacheBuffer: 0; model: (root.snapshot.objects||[]).filter(o=>o.name.toLowerCase().indexOf(root.objectQuery.toLowerCase())>=0)
                delegate: SolumButton { required property var modelData; width: ListView.view.width; theme: skin; variant: "tab";leftAligned: true; iconName: "cube"; text: modelData.name; selected: root.snapshot.selectedId===modelData.id; onClicked: root.command("select",{id:modelData.id}) }
                ScrollBar.vertical: ScrollBar {}
            }
        }
    }
    Component {
        id: objectInspector
        ScrollView { contentWidth: availableWidth; clip: true
            ColumnLayout { width: parent.width; spacing: 8
                Text { Layout.fillWidth: true; Layout.margins: 12; text: root.page==="graph"?(gameGraph.chosen.caption||gameGraph.label(gameGraph.chosen.kind||"")):root.snapshot.selectedName||""; color: skin.text; font.pixelSize: 14; font.weight: Font.DemiBold }
                PropertyInspector { Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12; theme: skin; deferNumberGesture: true
                    schema: root.page==="graph"?gameGraph.chosen.property_schema||[]:root.snapshot.properties||[]
                    values: root.page==="graph"?gameGraph.chosen.property_values||({}):root.snapshot.values||({})
                    onCommit: (id,value)=>{if(root.page==="graph"){if(id.startsWith(gameGraph.selectedNode+":")&&(gameGraph.chosen.property_schema||[]).some(field=>field.id===id)){if(!root.graphOwner.setNodeProperty(gameGraph.selectedNode,id.substring(id.indexOf(":")+1),value))feedbackToast.show((root.graphOwner?root.graphOwner.message:""))}}else root.command("transform",{field:id,value:value})}
                }
                Flow { visible:root.page==="scene"&&Boolean(root.snapshot.selectedId);Layout.fillWidth:true;Layout.margins:12;spacing:4
                    Repeater { model:[{id:"focus_fixture",title:"Фокус"},{id:"trigger",title:"Активировать"},{id:"lock",title:"Блокировка"},{id:"hide",title:"Видимость"},{id:"reset_object",title:"Сброс трансформации"}]
                        SolumButton { required property var modelData;theme:skin;text:modelData.title;onClicked:root.command("scene.action",{action:modelData.id}) }
                    }
                    SolumButton { theme:skin;text:root.snapshot.gizmoSpace==="LOCAL"?"Локальные оси":"Мировые оси";onClicked:root.command("scene.space.cycle") }
                    SolumButton { theme:skin;text:"Шаг: "+(root.snapshot.gizmoSnap||0);onClicked:root.command("scene.snap.cycle") }
                }
            }
        }
    }
    Component {
        id: blueprintStructure
        // One virtualized scroll owner: a small dock cannot starve the function list.
        ListView {
            clip: true; reuseItems: true; cacheBuffer: 0
            model: [{kind:"heading",title:"Переменные · "+(root.graphSnapshot.variables||[]).length}].concat((root.graphSnapshot.variables||[]).map(v=>({kind:"variable",entry:v})),[{kind:"variableAdd"},{kind:"heading",title:"События · "+(root.graphSnapshot.events||[]).length},{kind:"eventAdd"}],(root.graphSnapshot.events||[]).map(e=>({kind:"event",title:e.label,entry:e})),[{kind:"heading",title:"Функции · "+(root.graphSnapshot.structureFunctions||[]).length},{kind:"functionAdd"}],(root.graphSnapshot.structureFunctions||[]).map(f=>({kind:"function",title:f})),(root.graphOwner?root.graphOwner.reason:"")?[{kind:"error",title:(root.graphOwner?root.graphOwner.message:"")}]:[])
            delegate: Item {
                id: structureRow; required property var modelData
                readonly property var entry: modelData.entry||({name:"",type:""})
                width: ListView.view.width; height: modelData.kind==="error"?errorLabel.implicitHeight+16:38
                SectionHeader { visible: structureRow.modelData.kind==="heading"; width: parent.width; height: parent.height; theme: skin; title: structureRow.modelData.title||""; collapsible: false }
                RowLayout { visible: structureRow.modelData.kind==="variable"; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
                    SolumButton { Layout.fillWidth: true; theme: skin; variant: "ghost";leftAligned: true; text: structureRow.entry.name; iconName: "sliders-horizontal"; onClicked: variableDialog.editVariable(structureRow.entry) }
                    Text { text: structureRow.entry.type||""; color: skin.muted; font.pixelSize: 11 }
                    SolumButton { theme: skin; iconOnly: true; iconName: "plus"; text: "Получить "+structureRow.entry.name; onClicked: root.graphOwner.addNode("Read",90,90,structureRow.entry.name) }
                    SolumButton { theme: skin; iconOnly: true; iconName: "pencil-simple"; text: "Задать "+structureRow.entry.name; onClicked: root.graphOwner.addNode("Write",90,90,structureRow.entry.name) }
                }
                SolumButton { visible: structureRow.modelData.kind==="variableAdd"; x: 8; theme: skin; text: "Переменная +"; onClicked: variableDialog.editVariable(null) }
                RowLayout { visible: structureRow.modelData.kind==="functionAdd"||structureRow.modelData.kind==="eventAdd"; anchors.fill: parent; anchors.leftMargin: 8
                    SolumButton { theme: skin; text: structureRow.modelData.kind==="eventAdd"?"Событие +":"Функция +"; onClicked: eventDialog.createMember(structureRow.modelData.kind==="functionAdd") }
                    SolumButton { theme: skin; iconOnly: true; iconName: "check"; text: "Проверить"; onClicked: root.graphOwner.action("preview") }
                    Item { Layout.fillWidth: true }
                }
                RowLayout { visible: structureRow.modelData.kind==="function"||structureRow.modelData.kind==="event"; anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
                    SolumButton { Layout.fillWidth: true; theme: skin; text: structureRow.modelData.title||""; iconName: structureRow.modelData.kind==="event"?"play":"bezier-curve"; variant: "tab";leftAligned: true;selected: root.graphSnapshot.activeFunction===(structureRow.modelData.kind==="event"?structureRow.entry.function:structureRow.modelData.title); onClicked: root.openFunction(structureRow.modelData.kind==="event"?structureRow.entry.function:structureRow.modelData.title) }
                    SolumButton { visible: structureRow.modelData.kind!=="event"||structureRow.entry.name!=="BeginPlay"; theme: skin; iconOnly: true; iconName: "dots-three"; text: "Действия"; onClicked: {memberActions.entry=structureRow.modelData;memberActions.openAt(this)} }
                }
                Text { id: errorLabel; visible: structureRow.modelData.kind==="error"; x: 12; y: 8; width: parent.width-24; text: structureRow.modelData.title||""; color: "#e78b9b"; wrapMode: Text.WordWrap; font.pixelSize: skin.fontSize }
            }
            ScrollBar.vertical: ScrollBar {}
        }
    }
    Component {
        id: assetBrowser
        ColumnLayout {
            spacing: 6
            RowLayout { Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12
                SolumSegments { theme: skin;Layout.fillWidth: true;entries:Native.Projects.active?[{id:"project",label:"Проект"},{id:"library",label:"Библиотека"},{id:"maps",label:"Карты"}]:[{id:"library",label:"Библиотека"},{id:"files",label:"Файлы"},{id:"maps",label:"Карты"}];selectedId: root.mapsMode?"maps":root.projectResources?"project":root.filesMode?"files":"library";onSelected: id=>{root.mapsMode=id==="maps";root.filesMode=id==="files";root.projectResources=id==="project";if(root.filesMode||root.projectResources)Native.Folders.setQuery(root.query);else if(!root.mapsMode)root.requestAssets()} }
                Item { Layout.fillWidth: true }
                SolumButton { objectName:"assets.importModel";theme:skin;visible:!root.filesMode&&!root.mapsMode&&!root.projectResources;iconOnly:true;iconName:"plus";text:"Импорт модели GLB/GLTF до 64 МБ";enabled:!root.playing;onClicked:root.command("asset.import.model") }
                SolumButton { theme: skin; visible:!root.projectResources;iconOnly: true; iconName: "sliders-horizontal"; text: "Фильтр ресурсов"; selected: root.filesMode?Native.Folders.filter!=="all":root.assetType!=="ALL"; onClicked: assetFilter.openAt(this) }
                SolumButton { theme: skin; visible: root.filesMode; iconOnly: true; iconName: "stack"; text: "Сортировка"; onClicked: fileSort.openAt(this) }
            }
            RowLayout { visible: root.filesMode||root.projectResources; Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12
                SolumButton { objectName:"resources.folderTreeToggle";theme: skin; visible: !root.wide; iconOnly: true; iconName: "folder-open"; text: "Дерево папок"; selected: root.showFolderTree; onClicked: root.showFolderTree=!root.showFolderTree }
                SolumButton { theme: skin; iconOnly: true; iconName: "caret-right"; iconRotation: 180; text: "На уровень выше"; enabled: Native.Folders.folder!==""; onClicked: {if(Native.Folders.up())root.query=""} }
                Text { text: Native.Folders.folder||"Ресурсы проекта"; color: skin.muted; font.pixelSize: skin.fontSize-1; Layout.fillWidth: true; elide: Text.ElideLeft }
                SolumButton { objectName:"resources.create";theme:skin;iconOnly:true;iconName:"plus";text:"Создать ресурс";onClicked:resourceCreate.openAt(this) }
                SolumButton { theme: skin; visible: Native.Folders.canRestore; iconOnly: true; iconName: "arrow-u-up-left"; text: "Вернуть папку"; onClicked: Native.Folders.restoreLastFolder() }
            }
            SolumSearchField { objectName: "assets.search"; theme: skin; Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12; placeholderText: "Найти ресурс"; text: root.query
                onTextEdited: {root.query=text;if(root.filesMode||root.projectResources)Native.Folders.setQuery(text);else searchDelay.restart()} }
            ColumnLayout { visible:root.mapsMode;Layout.fillWidth:true;Layout.fillHeight:true;spacing:4
                Repeater { model: [{id:"GAMEPLAY_LAB",title:"Laboratory"},{id:"MEADOW",title:"Meadow"}]
                    SolumButton{required property var modelData;theme:skin;variant:"tab";leftAligned:true;iconName:"cube";Layout.fillWidth:true;text:modelData.title;selected:root.snapshot.mapActive===(modelData.id==="MEADOW"?"SOURCE":modelData.id);onClicked:root.openMap(modelData.id)}
                }
                Item{Layout.fillHeight:true}
            }
            RowLayout { visible:!root.mapsMode;Layout.fillWidth: true; Layout.fillHeight: true; spacing: 4
              ListView { id: folderTree; objectName: "editor.folderTree"; visible: (root.filesMode||root.projectResources)&&(root.wide||root.showFolderTree); Layout.preferredWidth: root.wide?112:0;Layout.fillWidth: !root.wide;Layout.fillHeight: true;clip: true;reuseItems: true;cacheBuffer: 0;model: Native.Folders.treeRows
                delegate: RowLayout { required property var modelData; width: ListView.view.width; height: 34; spacing: 0
                    Item { Layout.preferredWidth: Math.min(48,parent.modelData.depth*10) }
                    SolumButton { theme: skin; iconOnly: true; iconName: "caret-right"; iconRotation: parent.modelData.expanded?90:0; text: "Раскрыть папку"; opacity: parent.modelData.hasChildren?1:0;enabled: parent.modelData.hasChildren; Layout.preferredWidth: 24; onClicked: Native.Folders.toggleTree(parent.modelData.path) }
                    SolumIcon {theme:skin;Layout.preferredWidth:18;Layout.preferredHeight:18;Layout.maximumWidth:18;Layout.maximumHeight:18;ink:parent.modelData.folderColor||skin.accent;name:(skin.folderStyle==="faceted"?"folder-faceted-":skin.folderStyle==="layered"?"folder-layered-":"folder-premium-")+(parent.modelData.expanded?"open":"empty")}
                    SolumButton { theme: skin; variant: "tab";leftAligned: true; Layout.fillWidth: true; text: parent.modelData.path===""&&Native.Projects.active?Native.Projects.title:parent.modelData.name; selected: Native.Folders.folder===parent.modelData.path; onClicked: {let path=parent.modelData.path;if(Native.Folders.navigate(path)){root.query="";if(!root.wide)root.showFolderTree=false}} }
                }
                ScrollBar.vertical: ScrollBar {}
                SolumEmptyState { parent: assetGrid;anchors.fill: parent;theme: skin;visible: assetGrid.count===0&&(root.projectResources||root.filesMode||Boolean(root.snapshot.assetPageReady))
                    title: root.projectResources?(root.query?"Ничего не найдено":"Нет Blueprint"):root.filesMode?(root.query||Native.Folders.filter!=="all"?"Ничего не найдено":"Папка пуста"):root.query||root.assetType!=="ALL"?"Ничего не найдено":"Нет добавленных ресурсов"
                    description: !root.projectResources&&!root.filesMode&&!root.query&&root.assetType==="ALL"?"Библиотека содержит ресурсы, добавленные в проект":""
                    actionText: root.projectResources?(root.query?"Сбросить фильтр":"Новый Blueprint"):root.filesMode?(root.query||Native.Folders.filter!=="all"?"Сбросить фильтр":"Новая папка"):root.query||root.assetType!=="ALL"?"Сбросить фильтр":"Файлы проекта"
                    onAction: {if(root.projectResources){if(root.query)root.query="";else createGraph.open()}else if(root.filesMode){if(root.query||Native.Folders.filter!=="all"){root.query="";Native.Folders.setQuery("");Native.Folders.setFilter("all")}else folders.openCreate()}else if(root.query||root.assetType!=="ALL"){root.query="";root.assetType="ALL";root.requestAssets()}else{root.filesMode=true;Native.Folders.setQuery(root.query)}}
                }
              }
              GridView { id: assetGrid; objectName: "editor.assetsDock"; visible: !(root.filesMode||root.projectResources)||root.wide||!root.showFolderTree;Layout.fillWidth: true; Layout.fillHeight: true; clip: true; reuseItems: true; cacheBuffer: 0
                cellWidth: Math.max(88,Math.floor(width/Math.max(1,Math.floor(width/root.resourceTileWidth))));cellHeight: 130
                model: root.projectResources?root.projectResourceRows():root.filesMode?Native.Folders.rows:root.snapshot.assets||[]
                MouseArea {
                    parent:assetGrid.contentItem;z:-1;width:assetGrid.width;height:Math.max(assetGrid.height,assetGrid.contentHeight)
                    acceptedButtons:Qt.LeftButton|Qt.RightButton
                    property string pressedScope:""
                    enabled:(root.filesMode||root.projectResources)&&!Native.Projects.busy&&!root.playing
                    onPressed:pressedScope=Native.Folders.scope
                    onPressAndHold:mouse=>{if(pressedScope===Native.Folders.scope)resourceCreate.openAtPoint(assetGrid,mouse.x,mouse.y-assetGrid.contentY)}
                    onClicked:mouse=>{if(mouse.button===Qt.RightButton&&pressedScope===Native.Folders.scope)resourceCreate.openAtPoint(assetGrid,mouse.x,mouse.y-assetGrid.contentY);else root.resourceSelectionKey=""}
                }
                delegate: ResourceTile {
                    required property var modelData
                    readonly property string origin: root.resourceOrigin()
                    readonly property var presentation: resourcePresentation.describe(modelData,origin)
                    objectName:origin==="project"?"project.source:"+(modelData.ref||modelData.path||""):"resource."+origin+":"+(modelData.path||modelData.id||"")
                    width:assetGrid.cellWidth-6;height:assetGrid.cellHeight-6;theme:skin
                    label:modelData.name||"";typeLabel:presentation.tag;iconName:presentation.icon;typeColor:presentation.color
                    folder:Boolean(modelData.directory);hasContents:Boolean(modelData.hasContents);folderColor:modelData.folderColor||"#247581"
                    safe:modelData.safe!==false;previewUrl:origin==="files"||modelData.fileResource?modelData.previewUrl||"":""
                    selected:root.resourceSelectionKey===root.resourceKey(modelData,origin)
                    onActivated:root.activateResource(modelData,origin)
                    onContextRequested:root.resourceMenu(modelData,origin,this)
                }
                ScrollBar.vertical: ScrollBar {}
              }
            }
            SolumButton { visible: !root.filesMode&&!root.projectResources&&Boolean(root.snapshot.assetCursor)&&root.snapshot.assetCursor!=="NONE"; Layout.alignment: Qt.AlignHCenter; theme: skin; text: "Следующая страница"; onClicked: root.command("asset.list",{type:root.assetType,query:root.query,cursor:root.snapshot.assetCursor,generation:root.snapshot.assetGeneration}) }
            RowLayout { visible:!root.mapsMode;Layout.fillWidth:true;Layout.leftMargin:12;Layout.rightMargin:12
                Text { Layout.fillWidth:true;text:root.filesMode&&Native.Folders.truncated?"Показана часть папки · "+assetGrid.count:"Показано: "+assetGrid.count;color:skin.muted;font.pixelSize:11;elide:Text.ElideRight }
                SolumSlider { objectName:"resources.tileSize";theme:skin;Layout.preferredWidth:76;from:88;to:156;stepSize:4;value:root.resourceTileWidth;onMoved:root.resourceTileWidth=value }
            }
            Text { visible: root.filesMode&&Native.Folders.state!=="READY"&&Native.Folders.state!=="EMPTY"; text: Native.Folders.message; Layout.fillWidth: true; Layout.margins: 12; color: skin.muted; wrapMode: Text.WordWrap }
        }
    }
    Component {
        id: settingsPage
        ScrollView { contentWidth: availableWidth; clip: true
            ColumnLayout { width: parent.width; spacing: 10
                SectionHeader { Layout.fillWidth: true; title: "Оформление"; theme: skin; collapsible: false }
                SettingsPanel { Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12; theme: skin; preferences: Native.Preferences; advanced: false }
                SolumButton { theme: skin; text: "Расширенные настройки"; selected: root.advanced; Layout.leftMargin: 12; onClicked: root.advanced=!root.advanced }
                SettingsPanel { visible: root.advanced; Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12; theme: skin; preferences: Native.Preferences; advanced: true }
                SectionHeader { visible: root.advanced; Layout.fillWidth: true; title: "Стиль компонентов"; theme: skin; collapsible: false }
                StyleEditor { visible: root.advanced; Layout.fillWidth: true; Layout.leftMargin: 12; Layout.rightMargin: 12; theme: skin; preferences: Native.Preferences
                    elementChoices: [{id:"editor.shell",label:"Оболочка редактора"},{id:"editor.save",label:"Сохранение документа"},{id:"editor.undo",label:"Кнопка отмены"},{id:"graphAdd",label:"Поиск и добавление ноды"},{id:"assets.search",label:"Поиск ресурсов"}] }
                Text { visible: Native.Preferences.reason!==""; text: Native.Preferences.message; Layout.fillWidth: true; Layout.margins: 12; color: "#e78b9b"; wrapMode: Text.WordWrap }
            }
        }
    }
    ActionMenu { id: appMenu; theme: skin; controlPrefix: "editor.menu"; onVisibleChanged: viewportDelay.restart()
        property string level:"root"
        entries:root.menuEntries(level)
        onActionTriggered:id=>root.menuAction(id)
    }
    SolumDialog { id: licenseDialog;objectName: "licenseDialog";property string document: "";modal: true;theme: skin; preferredWidth: 380;preferredHeight: 520;padding: 12
        background: Rectangle { color: skin.surface;border.color: skin.line;radius: 8 }
        contentItem: ScrollView { contentWidth: availableWidth;clip: true;TextArea { text: licenseDialog.document;readOnly: true;selectByMouse: true;textFormat: TextEdit.PlainText;wrapMode: TextEdit.Wrap;color: skin.text;font.pixelSize: 12;background: null } }
        footer: SolumButton { theme: skin;text: "Закрыть";onClicked: licenseDialog.close() }
    }
    Timer { id: viewportDelay; interval: 30; onTriggered: root.publishViewport() }
    Timer { id: sessionViewDelay;interval:120;onTriggered:root.checkpointSession() }
    Connections { target: root.graphOwner
        function onPreviewValue(value){root.previewDeltaRequested(value)}
        function onPreviewFinished(){root.stopScenePreview()}
        function onChanged(){let names=root.graphSnapshot.functions||[],active=root.graphSnapshot.activeFunction,ids=root.graphSnapshot.functionIds||{},byId={};for(let name of Object.keys(ids))byId[ids[name]]=name
            let tabs=root.openFunctions.map(name=>byId[root.cachedFunctionIds[name]]||name).filter(name=>names.includes(name));root.openFunctions=tabs.filter((name,index)=>tabs.indexOf(name)===index);root.cachedFunctionIds=Object.assign({},ids)
            if(active&&!root.openFunctions.includes(active))root.openFunctions=root.openFunctions.concat([active]);root.checkpointSession();if((root.graphOwner?root.graphOwner.reason:"")&&!root.modalBlocked)feedbackToast.show((root.graphOwner?root.graphOwner.message:""))}
    }
    SolumDialog {
        id:objectPreview;objectName:"editor.objectPreview";modal:true;theme: skin;
        preferredWidth: 350;padding:14
        property string output:"";property string mode:"ROTATE";property string axis:"Y";property string feedback:""
        readonly property var outputs:(root.graphSnapshot.variables||[]).filter(v=>v.public&&v.type==="float").map(v=>({id:v.name,label:v.name}))
        onOpened:{output=outputs.length?outputs[0].id:"";feedback=""}onVisibleChanged:root.invalidateViewport()
        background:Rectangle{color:skin.surface;radius:skin.radius;border.color:skin.line}
        header:Text{text:"Превью на выбранном объекте";color:skin.text;font.pixelSize:15;padding:14;wrapMode:Text.WordWrap}
        contentItem:ScrollView{contentWidth:availableWidth;implicitHeight:previewForm.implicitHeight;clip:true
            ColumnLayout{id:previewForm;width:parent.width
                Text{text:"Числовой выход графа задаёт изменение от исходного состояния. Стоп вернёт сцену обратно.";color:skin.muted;font.pixelSize:12;wrapMode:Text.WordWrap;Layout.fillWidth:true}
                PropertyRow{theme:skin;Layout.fillWidth:true;descriptor:({id:"preview.output",label:"Выход графа",type:"enum",choices:objectPreview.outputs});value:objectPreview.output;onCommit:v=>objectPreview.output=v}
                PropertyRow{theme:skin;Layout.fillWidth:true;descriptor:({id:"preview.mode",label:"Изменение",type:"enum",choices:[{id:"MOVE",label:"Положение"},{id:"ROTATE",label:"Поворот"},{id:"SCALE",label:"Масштаб"}]});value:objectPreview.mode;onCommit:v=>objectPreview.mode=v}
                PropertyRow{theme:skin;Layout.fillWidth:true;descriptor:({id:"preview.axis",label:"Ось",type:"enum",choices:[{id:"X",label:"X"},{id:"Y",label:"Y"},{id:"Z",label:"Z"}]});value:objectPreview.axis;onCommit:v=>objectPreview.axis=v}
                Repeater{model:(root.graphOwner?root.graphOwner.previewProperties:[])
                    ColumnLayout{required property var modelData;Layout.fillWidth:true
                        Text{text:parent.modelData.name+(parent.modelData.overridden?" *":"");color:skin.text;font.pixelSize:skin.fontSize}
                        RowLayout{Layout.fillWidth:true
                            ValueField{id:parameterValue;objectName:"preview.parameter:"+parent.parent.modelData.name;theme:skin;Layout.fillWidth:true;text:typeof parent.parent.modelData.value==="string"?parent.parent.modelData.value:JSON.stringify(parent.parent.modelData.value);horizontalAlignment:Text.AlignLeft}
                            SolumButton{objectName:"preview.apply:"+parent.parent.modelData.name;theme:skin;text:"Применить";onClicked:{let name=parent.parent.modelData.name,value=parameterValue.text;if(!root.graphOwner.configurePreviewInstance(name,value))objectPreview.feedback=(root.graphOwner?root.graphOwner.message:"")}}
                            SolumButton{theme:skin;text:"Сброс";enabled:parent.parent.modelData.overridden;onClicked:root.graphOwner.configurePreviewInstance(parent.parent.modelData.name,"",true)}
                        }
                    }
                }
                Text{Layout.fillWidth:true;visible:text!=="";text:objectPreview.feedback||(!objectPreview.outputs.length?"Нужен публичный параметр типа «Дробное число»":"");color:skin.muted;wrapMode:Text.WordWrap;font.pixelSize:12}
            }
        }
        footer:RowLayout{SolumButton{theme:skin;text:"Отмена";onClicked:objectPreview.close()}Item{Layout.fillWidth:true}SolumButton{objectName:"preview.start";theme:skin;text:"Запустить";enabled:Boolean(objectPreview.output);onClicked:root.submitScenePreview()}}
    }
    Connections { target: Native.Preferences;function onChanged(){if(Native.Preferences.reason&&!root.modalBlocked)feedbackToast.show(Native.Preferences.message)} }
    Timer { id: searchDelay; interval: 150; onTriggered: root.requestAssets() }
    ActionMenu { id: assetFilter; theme: skin; onVisibleChanged: viewportDelay.restart()
        entries: root.filesMode?[{id:"all",label:"Все файлы"},{id:"models",label:"Модели"},{id:"images",label:"Изображения"},{id:"folders",label:"Папки"}]:[{id:"ALL",label:"Все ресурсы"},{id:"MODEL",label:"Модели"},{id:"MATERIAL",label:"Материалы"},{id:"TEXTURE",label:"Текстуры"},{id:"ANIMATION",label:"Анимации"},{id:"VFX",label:"VFX"},{id:"SCENE",label:"Сцены"},{id:"IBL",label:"Освещение"}]
        onActionTriggered: id=>{if(root.filesMode)Native.Folders.setFilter(id);else{root.assetType=id;root.requestAssets()}} }
    ActionMenu { id: fileSort; theme: skin; entries: [{id:"name",label:"По имени"},{id:"recent",label:"Сначала новые"},{id:"size",label:"По размеру"}];onActionTriggered: id=>Native.Folders.setSort(id) }
    ActionMenu { id:resourceCreate;controlPrefix:"resource.create";theme:skin
        entries:[{id:"folder",label:"Папка",icon:"folder-open",enabled:Native.Folders.writable}]
            .concat(Native.Projects.active?[{id:"blueprint",label:"Blueprint",icon:"bezier-curve",enabled:!root.playing}]:[])
            // UE "Add" lists every asset type; here only real factories are enabled. Pending types are
            // one honest unavailable row, never empty files (spec §04.5 unavailable-with-reason).
            .concat([{id:"import",label:"Импорт модели (GLB/GLTF)",icon:"cube",enabled:!root.playing},
                     {id:"pending",label:"Материал · VFX · Данные · Виджет · Звук",icon:"stack",enabled:false,reason:"Скоро: у этих типов ещё нет фабрики и сохранения в проекте"}])
        onActionTriggered:id=>{if(id==="folder")folders.openCreate();else if(id==="blueprint")createGraph.open();else if(id==="import")root.command("asset.import.model")}
    }
    ActionMenu { id:resourceActions;controlPrefix:"resource.actions";theme:skin
        entries:{let row=root.resourceContext.row||{},file=root.resourceContext.origin==="files"||root.resourceContext.origin==="project"&&row.fileResource,mutable=Boolean(row.editable)&&row.safe!==false
            let result=[{id:"open",label:row.directory?"Открыть папку":root.resourceContext.origin==="library"?"Сведения о ресурсе":"Открыть",icon:"folder-open",enabled:row.safe!==false}]
            if(file&&row.directory)result=result.concat([{id:"rename",label:"Переименовать",icon:"pencil-simple",enabled:mutable},{id:"color",label:"Цвет папки",icon:"palette",enabled:mutable}])
            if(file)result.push({id:"copy",label:"Скопировать путь",icon:"stack",enabled:row.safe!==false})
            if(file&&row.directory)result.push({id:"trash",label:"В корзину",icon:"trash",destructive:true,enabled:mutable})
            return result}
        onActionTriggered:id=>root.resourceAction(id)
    }
    Connections {target:Native.Folders;function onScopeChanged(){resourceCreate.close();createGraph.close();resourceActions.close();root.resourceContext=({});root.resourceSelectionKey="";workspaceColor.close()}}
    ActionMenu { id: memberActions; theme: skin; property var entry: ({})
        entries: [{id:"details",label:"Параметры",icon:"sliders-horizontal"},{id:"rename",label:"Переименовать",icon:"pencil-simple"},{id:"references",label:"Где используется",icon:"magnifying-glass"},{id:"remove",label:entry.kind==="event"?"Удалить обработчик":"Удалить функцию",icon:"trash",destructive:true}]
        onActionTriggered: id=>{if(id==="details")eventDialog.editDetails(entry.kind==="event"?entry.entry.function:entry.title);else if(id==="rename")eventDialog.renameMember(entry);else if(id==="references")referenceResults.showUses("function",entry.kind==="event"?entry.entry.function:entry.title);else{memberDelete.target=entry.kind==="event"?entry.entry.function:entry.title;memberDelete.feedback="";memberDelete.open()}} }
    SolumDialog {
        id:referenceResults;objectName:"graph.references";modal:true;property var rows:[];property string docRef:"";property string subject:""
        function showUses(kind,name){docRef=Native.GameDocuments.activeRef;subject=name;rows=Array.from(root.graphOwner.references(kind,name));open()}
        theme: skin; preferredWidth: 360;preferredHeight: 420;padding:12
        background:Rectangle{color:skin.surface;border.color:skin.line;radius:8}
        header:Text{text:"Где используется · "+referenceResults.subject;color:skin.text;padding:14;font.pixelSize:15;elide:Text.ElideRight}
        contentItem:ListView{
            clip:true;model:referenceResults.rows;ScrollBar.vertical:ScrollBar{}
            delegate:SolumButton{required property var modelData;objectName:"graph.reference:"+modelData.graphId+":"+modelData.nodeId;width:ListView.view.width;theme:skin;text:modelData.label;iconName:"bezier-curve";leftAligned:true;variant:"tab"
                onClicked:{let row=modelData;if(Native.GameDocuments.activeRef!==referenceResults.docRef||(root.graphSnapshot.functionIds||{})[row.function]!==row.graphId)return;root.openFunction(row.function);if((root.graphSnapshot.nodes||[]).some(n=>n.id===row.nodeId)){gameGraph.selectedNode=row.nodeId;gameGraph.selectedNodes=[row.nodeId];Qt.callLater(gameGraph.frameSelected)}referenceResults.close()}}
            Text{visible:referenceResults.rows.length===0;text:"Использований нет";color:skin.muted;font.pixelSize:skin.fontSize}
        }
        footer:SolumButton{theme:skin;text:"Закрыть";onClicked:referenceResults.close()}
    }
    SolumDialog { id: memberDelete; objectName:"graph.memberDelete"; property string target: ""; property string feedback: ""; modal: true; theme: skin; preferredWidth: 340; padding: 14
        background: Rectangle { color: skin.surface; border.color: skin.line; radius: 8 }
        contentItem: Text { text: "Удалить «"+memberDelete.target+"»?"+(memberDelete.feedback?"\n"+memberDelete.feedback:""); color: skin.text; wrapMode: Text.WordWrap; font.pixelSize: 13 }
        footer: RowLayout { SolumButton { theme: skin; text: "Отмена"; onClicked: memberDelete.close() } Item { Layout.fillWidth: true } SolumButton { theme: skin; text: "Удалить"; onClicked: {if(root.graphOwner.removeFunction(memberDelete.target))memberDelete.close();else memberDelete.feedback=(root.graphOwner?root.graphOwner.message:"")} } }
    }
    SolumDialog {
        id: assetDetails; objectName: "assetDetails"; modal: true; theme: skin;  preferredWidth: 360; preferredHeight: 440;
        readonly property var entry: root.fileDetails?Native.Folders.selected:root.snapshot.inspectedAsset||({})
        onVisibleChanged: viewportDelay.restart(); onClosed: root.requestedAssetId=""
        background: Rectangle { color: skin.surface; border.color: skin.line; radius: 8 }
        header: Text { text: assetDetails.entry.name||""; color: skin.text; padding: 14; font.pixelSize: 15; elide: Text.ElideRight }
        contentItem: ScrollView { contentWidth: availableWidth; clip: true
            ColumnLayout { width: parent.width; spacing: 10
                Image { visible: root.fileDetails&&Boolean(assetDetails.entry.previewUrl); source: visible?assetDetails.entry.previewUrl:""; Layout.fillWidth: true; Layout.preferredHeight: visible?180:0; sourceSize: Qt.size(512,512); fillMode: Image.PreserveAspectFit; asynchronous: true }
                Repeater { model: root.fileDetails?[{label:"Путь",value:assetDetails.entry.path},{label:"Размер",value:assetDetails.entry.bytes}]:[{label:"Тип",value:assetDetails.entry.type},{label:"AssetID",value:assetDetails.entry.id},{label:"Источник",value:assetDetails.entry.source},{label:"Размер",value:assetDetails.entry.bytes},{label:"Зависимости",value:(assetDetails.entry.dependencies||[]).join("\n")}]
                    ColumnLayout { required property var modelData; Layout.fillWidth: true; visible: modelData.value!==undefined&&String(modelData.value)!==""
                        Text { text: parent.modelData.label; color: skin.muted; font.pixelSize: 11 }
                        TextEdit { text: String(parent.modelData.value||"");textFormat: TextEdit.PlainText; readOnly: true; selectByMouse: true; color: skin.text; font.pixelSize: 12; wrapMode: TextEdit.WrapAnywhere; Layout.fillWidth: true }
                    }
                }
            }
        }
        footer: SolumButton { theme: skin; text: "Закрыть"; onClicked: assetDetails.close() }
    }
    SolumDialog {
        id: variableDialog; objectName: "variableDialog"; modal: true; theme: skin;
        preferredWidth: 352;    padding: 14
        property string previous: ""; property string kind: "float"; property bool publicAccess: false; property bool exposed: false; property string feedback: ""
        property var structuredInitial: [0,0,0]
        function changeKind(v){kind=v;structuredInitial=v==="transform"?[0,0,0,0,0,0,1,1,1,1]:[0,0,0];variableInitial.text=v==="bool"?"false":v==="string"?"":"0"}
        function editVariable(v){previous=v?v.name:"";variableName.text=previous;changeKind(v?v.type:"float");if(v){if(["vector","transform"].includes(v.type))structuredInitial=Array.from(v.initial);else variableInitial.text=String(v.initial)}publicAccess=v?Boolean(v.public):false;exposed=v?Boolean(v.exposed):false;feedback="";open()}
        onVisibleChanged: viewportDelay.restart()
        background: Rectangle { color: skin.surface; border.color: skin.line; radius: 8 }
        header: Text { text: variableDialog.previous?"Переменная":"Новая переменная"; color: skin.text; padding: 14; font.pixelSize: 15 }
        contentItem: ScrollView { contentWidth: availableWidth; implicitHeight: variableForm.implicitHeight; clip: true
          ColumnLayout { id: variableForm; width: parent.width
            ValueField { id: variableName; objectName: "variable.name"; theme: skin; Layout.fillWidth: true; horizontalAlignment: Text.AlignLeft; placeholderText: "Название"; maximumLength: 64 }
            PropertyRow { theme: skin; Layout.fillWidth: true; descriptor: ({id:"variable.type",label:"Тип",type:"enum",choices:[{id:"float",label:"Дробное число"},{id:"int",label:"Целое число"},{id:"bool",label:"Логическое"},{id:"string",label:"Строка"},{id:"vector",label:"Вектор"},{id:"transform",label:"Трансформация"}]});value: variableDialog.kind; onCommit: v=>variableDialog.changeKind(v) }
            Text { text: "Начальное значение"; color: skin.muted; font.pixelSize: 12 }
            ValueField { id: variableInitial; objectName: "variable.initial"; theme: skin; Layout.fillWidth: true; horizontalAlignment: Text.AlignLeft; visible: ["float","int","string"].includes(variableDialog.kind);maximumLength:variableDialog.kind==="string"?4096:64 }
            Repeater { model:variableDialog.kind==="vector"?["X","Y","Z"]:variableDialog.kind==="transform"?["Положение X","Положение Y","Положение Z","Кватернион X","Кватернион Y","Кватернион Z","Кватернион W","Масштаб X","Масштаб Y","Масштаб Z"]:[]
                RowLayout { required property int index;required property string modelData;Layout.fillWidth:true
                    Text{text:parent.modelData;color:skin.muted;font.pixelSize:skin.fontSize;Layout.fillWidth:true}
                    NumberEditor{theme:skin;Layout.preferredWidth:110;value:variableDialog.structuredInitial[parent.index]||0;minimum:-1000000;maximum:1000000;step:.01;propertyKey:String(parent.index);deferGesture:true
                        onEditRequested:(key,value)=>{let next=variableDialog.structuredInitial.slice();next[Number(key)]=value;variableDialog.structuredInitial=next}}
                }
            }
            PropertyRow { visible: variableDialog.kind==="bool"; theme: skin; Layout.fillWidth: true; descriptor: ({id:"variable.boolean",label:"Значение",type:"bool",presentations:["check"]});value: variableInitial.text==="true";onCommit: v=>variableInitial.text=v?"true":"false" }
            PropertyRow { theme: skin; Layout.fillWidth: true; descriptor: ({id:"variable.public",label:"Доступ из других графов",type:"bool",presentations:["check"]});value: variableDialog.publicAccess;onCommit: v=>variableDialog.publicAccess=v }
            PropertyRow { theme: skin; Layout.fillWidth: true; descriptor: ({id:"variable.exposed",label:"Показывать в свойствах объекта",type:"bool",presentations:["check"]});value: variableDialog.exposed;onCommit: v=>variableDialog.exposed=v }
            SolumButton { theme: skin; visible: variableDialog.previous!==""; text: "Где используется"; iconName:"magnifying-glass"; onClicked:{let name=variableDialog.previous;variableDialog.close();referenceResults.showUses("variable",name)} }
            Text { visible: text!==""; text: variableDialog.feedback; color: "#e78b9b"; Layout.fillWidth: true; wrapMode: Text.WordWrap }
          }
        }
        footer: RowLayout {
            SolumButton { theme: skin; visible: variableDialog.previous!==""; text: "Удалить"; onClicked: {if(root.graphOwner.removeVariable(variableDialog.previous))variableDialog.close();else variableDialog.feedback=(root.graphOwner?root.graphOwner.message:"")} }
            Item { Layout.fillWidth: true }
            SolumButton { theme: skin; text: "Отмена"; onClicked: variableDialog.close() }
            SolumButton { theme: skin; objectName: "variable.save"; text: "Сохранить"; enabled: /^[A-Za-z_][A-Za-z0-9_]{0,63}$/.test(variableName.text); onClicked: {let initial=["vector","transform"].includes(variableDialog.kind)?JSON.stringify(variableDialog.structuredInitial):variableInitial.text;if(root.graphOwner.setVariable(variableDialog.previous,variableName.text,variableDialog.kind,initial,variableDialog.publicAccess,variableDialog.exposed))variableDialog.close();else variableDialog.feedback=(root.graphOwner?root.graphOwner.message:"")} }
        }
    }
    SolumDialog {
        id: eventDialog; objectName: "eventDialog"; modal: true; property bool creatingFunction: false; property string feedback: ""; property string previous: ""
        property var inputTypes: []; property string resultType: "";property bool editingDetails:false;property var capturedDetails:({});property bool publicAccess:false
        readonly property bool fixedSignature:editingDetails&&Boolean(capturedDetails.fixedSignature)
        readonly property var typeChoices: [{id:"float",label:"Дробное число"},{id:"int",label:"Целое число"},{id:"bool",label:"Логическое"},{id:"string",label:"Строка"},{id:"vector",label:"Вектор"},{id:"transform",label:"Трансформация"}]
        function createMember(asFunction){editingDetails=false;creatingFunction=asFunction;previous="";eventName.text="";inputTypes=[];resultType="";open()}
        function renameMember(row){editingDetails=false;creatingFunction=row.kind==="function";previous=creatingFunction?row.title:row.entry.name;eventName.text=previous;open()}
        function editDetails(name){let info=root.graphOwner.functionDetails(name);if(!info.graphId)return;capturedDetails=info;editingDetails=true;creatingFunction=Array.from(info.events).length===0;previous=info.name;eventName.text=previous;inputTypes=Array.from(info.inputs);resultType=info.output;publicAccess=Boolean(info.public);open()}
        theme: skin;  preferredWidth: 340;    padding: 14
        onVisibleChanged: viewportDelay.restart(); onOpened: feedback=""
        background: Rectangle { color: skin.surface; border.color: skin.line; radius: 8 }
        header: Text { text: eventDialog.editingDetails?eventDialog.creatingFunction?"Параметры функции":"Параметры обработчика":eventDialog.previous?"Переименовать":eventDialog.creatingFunction?"Новая функция":"Новое событие"; color: skin.text; padding: 14; font.pixelSize: 15 }
        contentItem: ScrollView { contentWidth: availableWidth; implicitHeight: functionForm.implicitHeight; clip:true
          ColumnLayout { id:functionForm; width: parent.width
            ValueField { id: eventName; objectName:"function.name"; Layout.fillWidth: true; theme: skin; horizontalAlignment: Text.AlignLeft; placeholderText: "Название"; maximumLength: 64;readOnly:eventDialog.editingDetails&&eventDialog.previous==="begin" }
            Repeater { model:eventDialog.previous&&!eventDialog.editingDetails?[]:eventDialog.inputTypes
                RowLayout { required property int index;required property string modelData;Layout.fillWidth:true
                    PropertyRow { Layout.fillWidth:true;theme:skin;descriptor:({id:"function.input."+parent.index,label:"Аргумент "+(parent.index+1),type:"enum",choices:eventDialog.typeChoices,readOnly:eventDialog.fixedSignature,readOnlyReason:"Сигнатура события задана движком"});value:parent.modelData;onCommit:v=>{let inputs=eventDialog.inputTypes.slice();inputs[parent.index]=v;eventDialog.inputTypes=inputs} }
                    SolumButton { visible:!eventDialog.fixedSignature&&(!eventDialog.editingDetails||parent.index===eventDialog.inputTypes.length-1);theme:skin;iconName:"plus";iconOnly:true;iconRotation:45;text:"Удалить аргумент";onClicked:{let inputs=eventDialog.inputTypes.slice();inputs.splice(parent.index,1);eventDialog.inputTypes=inputs} }
                }
            }
            SolumButton { objectName:"function.addInput";visible:(!eventDialog.previous||eventDialog.editingDetails)&&!eventDialog.fixedSignature;theme:skin;text:"Добавить аргумент";iconName:"plus";enabled:eventDialog.inputTypes.length<16;onClicked:eventDialog.inputTypes=eventDialog.inputTypes.concat(["float"]) }
            PropertyRow { visible:eventDialog.creatingFunction&&(!eventDialog.previous||eventDialog.editingDetails);theme:skin;Layout.fillWidth:true;descriptor:({id:"function.result",label:"Результат",type:"enum",choices:[{id:"",label:"Без результата"}].concat(eventDialog.typeChoices)});value:eventDialog.resultType;onCommit:v=>eventDialog.resultType=v }
            PropertyRow { visible:eventDialog.editingDetails;theme:skin;Layout.fillWidth:true;descriptor:({id:"function.public",label:"Public · вызов из другого Blueprint",type:"bool",presentations:["check"]});value:eventDialog.publicAccess;onCommit:v=>eventDialog.publicAccess=v }
            Text { visible: text!==""; text: eventDialog.feedback; color: "#e78b9b"; Layout.fillWidth: true; wrapMode: Text.WordWrap }
          }
        }
        footer: RowLayout {
            SolumButton { theme: skin; text: "Отмена"; onClicked: eventDialog.close() }
            SolumButton { objectName: "eventCreate"; theme: skin; text: eventDialog.previous?"Сохранить":"Создать"; enabled: /^[A-Za-z_][A-Za-z0-9_]{0,63}$/.test(eventName.text); onClicked: {let info=eventDialog.capturedDetails;let ok=eventDialog.editingDetails?root.graphOwner.setFunction(eventDialog.previous,info.graphId,info.revision,eventName.text,eventDialog.inputTypes,eventDialog.resultType,eventDialog.publicAccess):eventDialog.previous?(eventDialog.creatingFunction?root.graphOwner.renameFunction(eventDialog.previous,eventName.text):root.graphOwner.renameEvent(eventDialog.previous,eventName.text)):root.graphOwner.addEvent(eventName.text,!eventDialog.creatingFunction,eventDialog.inputTypes,eventDialog.creatingFunction?eventDialog.resultType:"");if(ok){eventName.text="";eventDialog.close()}else eventDialog.feedback=(root.graphOwner?root.graphOwner.message:"")} }
        }
    }
}
