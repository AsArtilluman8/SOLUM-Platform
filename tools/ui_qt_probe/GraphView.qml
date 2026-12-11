import QtQuick
import QtQuick.Layouts

Item {
    id: graphView
    objectName: "graphView"
    required property QtObject theme
    required property QtObject owner
    readonly property var documentSnapshot: owner?owner.snapshot:({})
    readonly property bool ownerBusy: !owner||owner.busy
    readonly property string ownerMessage: owner?owner.message:""
    property bool focusMode: false
    property bool embedded: false
    property bool externalSave: false
    signal saveRequested()
    property string documentKey: ""
    property real zoom: 1
    property real panX: 20
    property real panY: 20
    property string selectedNode: ""
    property var selectedNodes: []
    property bool selectionMode: false
    property string paletteAnchor: ""
    property bool nodeDragging: false
    property bool trashHovered: false
    property var selectedWire: null
    property bool marqueeActive: false
    property rect marqueeRect: Qt.rect(0,0,0,0)
    function selectionIds(){return selectedNodes.length?Array.from(selectedNodes):(selectedNode?[selectedNode]:[])}
    function isSelected(id){return selectionIds().includes(id)}
    function deleteSelection(){let ids=selectionIds();if(immediate&&ids.length)return owner.removeNodes(ids);if(selectedNode)return owner.removeNode(selectedNode);return false}
    function selectConnected(){
        let found=selectionIds().slice(),changed=true
        while(changed){changed=false;for(let link of links){let a=link.from.split(":")[0],b=link.to.split(":")[0];if(found.includes(a)&&!found.includes(b)){found.push(b);changed=true}if(found.includes(b)&&!found.includes(a)){found.push(a);changed=true}}}
        selectedNodes=found
    }
    function pasteSelection(){
        if(!owner)return
        let previous=nodes.map(n=>n.id)
        if(owner.pasteNodes((surface.width/2-panX)/zoom,(surface.height/2-panY)/zoom)){
            selectedNodes=nodes.filter(n=>!previous.includes(n.id)).map(n=>n.id)
            if(selectedNodes.length)selectedNode=selectedNodes[0]
        }
    }
    property string pendingPin: ""
    property bool wireDragging: false
    property point wirePointer: Qt.point(0,0)
    property var localPositions: ({})
    property bool initialized: false
    property bool selectAdded: false
    property bool frameAdded: true
    property bool numberGesture: false
    property QtObject numberOwner: null
    property real stagedNumber: 0
    property string stagedNode: ""
    property var palettePoint: ({x:0,y:0,worldX:0,worldY:0})
    property bool paletteWaiting: false
    property string activeGraphKey: ""
    property var cameras: ({})
    property var inspectedLinks: []
    readonly property bool paletteOpen: palette.opened
    readonly property bool immediate: graphView.documentSnapshot.domain==="GAME"
    readonly property bool editing: immediate||Boolean(graphView.documentSnapshot.draft && graphView.documentSnapshot.draft.active)
    readonly property var nodes: graphView.documentSnapshot.nodes || []
    readonly property var links: graphView.documentSnapshot.links || []
    readonly property var state: graphView.documentSnapshot.state || ({})
    readonly property var chosen: {for(let n of nodes)if(n.id===selectedNode)return n;return ({})}
    GraphNodeInspector { id: nodeInspector; theme: graphView.theme; owner: graphView.owner }
    function label(kind) {return (graphView.documentSnapshot.labels || {})[kind] || ({Root:"Исходный эффект",Emitter:"Слой",Number:"Число",Size:"Размер",Position:"Положение",Output:"Результат",Color:"Цвет",Curve:"Кривая",Opacity:"Прозрачность",Renderer:"Отрисовка",Space:"Пространство",Spawn:"Рождение частиц"})[kind] || "Без названия"}
    function showPaletteAt(x,y,exact){openPaletteAt(x,y,exact,"")}
    function openPaletteAt(x,y,exact,anchor) {
        paletteAnchor=anchor||""
        if(graphView.ownerBusy||numberGesture)return
        let wx=(x-panX)/zoom,wy=(y-panY)/zoom
        if(!exact){let bottom=0;for(let n of nodes)bottom=Math.max(bottom,nodePosition(n)[1]+nodeHeight(n));wy=bottom+40}
        palettePoint=({x:x,y:y,worldX:wx,worldY:wy,exact:exact})
        if(!editing){paletteWaiting=true;owner.action("draft.begin")}
        else palette.openAtPoint(surface,x,y)
    }
    function pinColor(types) {
        if(types.indexOf("exec")>=0)return "#eef1f6"
        if(types.indexOf("bool")>=0)return "#f2b148"
        if(types.indexOf("int")>=0)return "#36c4bb"
        if(types.indexOf("string")>=0)return "#e68ad4"
        if(types.indexOf("vector")>=0)return "#c9d95a"
        return types.indexOf("float")>=0||types.indexOf("number")>=0||types.indexOf("curve")>=0?"#6fd58a":types.indexOf("color")>=0?"#e0b765":"#929eff"
    }
    function nodePosition(node) {return localPositions[node.id] || [node.x,node.y]}
    function handleBack(){
        if(nodeInspector.opened){nodeInspector.close();return true}
        if(palette.opened){palette.close();return true}
        if(pinMenu.opened){pinMenu.close();return true}
        if(unitMenu.opened){unitMenu.close();return true}
        if(selectionMenu.opened){selectionMenu.close();return true}
        if(nodeDragging){graphInput.cancelGesture();return true}
        if(pendingPin){pendingPin="";wireDragging=false;wires.requestPaint();return true}
        return false
    }
    function nodeHeight(node) {let rows=1;for(let p of node.pins)rows=Math.max(rows,p.row+1);return 67+rows*29}
    function pinPoint(pinId) {
        for(let node of nodes)for(let pin of node.pins)if(pin.id===pinId){let xy=nodePosition(node);return {x:xy[0]+(pin.output?190:0),y:xy[1]+62+pin.row*29,pin:pin}}
        return null
    }
    function choosePin(pin) {
        if(graphView.ownerBusy)return
        graphView.forceActiveFocus()
        let previous=pendingPin?pinPoint(pendingPin):null
        if(previous&&previous.pin.output!==pin.output){
            if(!editing)owner.action("draft.begin")
            if(owner.link(previous.pin.output?pendingPin:pin.id,previous.pin.output?pin.id:pendingPin))pendingPin=""
        }else pendingPin=pendingPin===pin.id?"":pin.id
        wires.requestPaint()
    }
    function pinAt(x,y,opposite) {
        let closest=null,best=22,front=nodeAt(x,y),blocker=front?nodes.findIndex(n=>n.id===front.id):-1
        // Same stacking order as the Repeater: an opaque foreground node must not
        // expose a hidden background pin through its body. Visible pins keep 22dp hits.
        for(let i=nodes.length-1;i>=Math.max(0,blocker);i--){let n=nodes[i];for(let p of n.pins){
            if(opposite!==undefined&&p.output===opposite)continue
            let position=nodePosition(n),qx=(position[0]+(p.output?190:0))*zoom+panX,qy=(position[1]+62+p.row*29)*zoom+panY
            let d=Math.hypot(qx-x,qy-y)
            if(d<best){best=d;closest={node:n,pin:p}}
        }}
        return closest
    }
    function nodeAt(x,y) {
        let wx=(x-panX)/zoom,wy=(y-panY)/zoom
        for(let i=nodes.length-1;i>=0;i--){let n=nodes[i],p=nodePosition(n);if(wx>=p[0]&&wx<=p[0]+190&&wy>=p[1]&&wy<=p[1]+nodeHeight(n))return n}
        return null
    }
    // Drawing and hit-testing consume one view-only path, never two routing models.
    function wireGeometry(link){
        let a=pinPoint(link.from),b=pinPoint(link.to);if(!a||!b)return null
        let count=0;for(let edge of links)if(edge.from===link.from)++count
        let branch=count>1?28:0,ax=a.x+branch,d=Math.max(40,Math.abs(b.x-ax)*.45),segments=[]
        if(branch)segments.push(["L",ax,a.y])
        let blocked=false,minY=Math.min(a.y,b.y),maxBottom=a.y
        for(let n of nodes){let p=nodePosition(n);minY=Math.min(minY,p[1]);if(p[0]>ax&&p[0]+190<b.x&&Math.max(a.y,b.y)>=p[1]&&Math.min(a.y,b.y)<=p[1]+nodeHeight(n)){blocked=true;maxBottom=Math.max(maxBottom,p[1]+nodeHeight(n))}}
        if(blocked){
            let bx=b.x-24,lane=a.y>b.y+60?maxBottom+28:minY-28
            if(lane!==a.y)segments.push(["C",ax+16,a.y,ax+16,lane,ax+32,lane])
            segments.push(["L",bx-16,lane]);let sign=b.y>lane?1:-1
            segments.push(["Q",bx,lane,bx,lane+16*sign],["L",bx,b.y-16*sign],["Q",bx,b.y,bx+16,b.y],["L",b.x,b.y])
        }else segments.push(["C",ax+d,a.y,b.x-d,b.y,b.x,b.y])
        return {start:a,segments:segments,branch:branch?{x:ax,y:a.y}:null}
    }
    function wireAt(x,y){
        if(nodeAt(x,y))return null
        let wx=(x-panX)/zoom,wy=(y-panY)/zoom,best=8/zoom,result=null
        for(let link of links){let path=wireGeometry(link);if(!path)continue;let previous={x:path.start.x,y:path.start.y}
            for(let seg of path.segments){let origin=previous,steps=seg[0]==="L"?1:32
                for(let i=1;i<=steps;++i){let t=i/steps,u=1-t,p
                    if(seg[0]==="L")p={x:seg[1],y:seg[2]}
                    else if(seg[0]==="Q")p={x:u*u*origin.x+2*u*t*seg[1]+t*t*seg[3],y:u*u*origin.y+2*u*t*seg[2]+t*t*seg[4]}
                    else p={x:u*u*u*origin.x+3*u*u*t*seg[1]+3*u*t*t*seg[3]+t*t*t*seg[5],y:u*u*u*origin.y+3*u*u*t*seg[2]+3*u*t*t*seg[4]+t*t*t*seg[6]}
                    let dx=p.x-previous.x,dy=p.y-previous.y,length=dx*dx+dy*dy,q=length?Math.max(0,Math.min(1,((wx-previous.x)*dx+(wy-previous.y)*dy)/length)):0
                    let distance=Math.hypot(wx-previous.x-q*dx,wy-previous.y-q*dy)
                    if(distance<best){best=distance;result=link}previous=p
                }
            }
        }return result
    }
    function finishWire(x,y) {
        let start=pinPoint(pendingPin),closest=start?pinAt(x,y,start.pin.output):null
        wireDragging=false
        if(closest)choosePin(closest.pin)
        else if(immediate&&start){
            let boundary=nodeAt(x,y)
            if(boundary&&(boundary.entryRole||boundary.kind==="Return")){
                if(owner.extendBoundary(pendingPin,boundary.id))pendingPin=""
            }else if(!boundary)openPaletteAt(x,y,true,pendingPin)
        }
        wires.requestPaint()
    }
    function fitGraph() {
        if(!nodes.length||surface.width<40||surface.height<40)return
        let maxX=-100000,maxY=-100000,minX=100000,minY=100000
        for(let n of nodes){let p=nodePosition(n);minX=Math.min(minX,p[0]);minY=Math.min(minY,p[1]-32);maxX=Math.max(maxX,p[0]+205);maxY=Math.max(maxY,p[1]+nodeHeight(n))}
        maxY+=56 // Reserve the view-only routing corridor below low nodes.
        zoom=Math.max(.25,Math.min(1,(surface.width-40)/(maxX-minX),(surface.height-40)/(maxY-minY)))
        panX=(surface.width-(maxX-minX)*zoom)/2-minX*zoom;panY=(surface.height-(maxY-minY)*zoom)/2-minY*zoom;initialized=true;wires.requestPaint()
    }
    function zoomAt(factor,x,y) {
        let wx=(x-panX)/zoom,wy=(y-panY)/zoom
        zoom=Math.max(.25,Math.min(2.5,zoom*factor));panX=x-wx*zoom;panY=y-wy*zoom;wires.requestPaint()
    }
    function frameSelected() {
        for(let n of nodes)if(n.id===selectedNode){let p=nodePosition(n);zoom=1;panX=surface.width/2-p[0]-95;panY=surface.height/2-p[1]-nodeHeight(n)/2;wires.requestPaint()}
    }
    function syncGraphKey(){
        let key=documentKey+"::"+String(graphView.documentSnapshot.graphId||graphView.documentSnapshot.title||"")
        if(!activeGraphKey)activeGraphKey=key
        else if(key!==activeGraphKey){
            let views=Object.assign({},cameras);views[activeGraphKey]=[zoom,panX,panY];cameras=views;activeGraphKey=key
            pendingPin="";wireDragging=false;selectedNode="";selectedNodes=[];paletteAnchor="";selectedWire=null
            if(views[key]){zoom=views[key][0];panX=views[key][1];panY=views[key][2];initialized=true}else initialized=false
        }
        if(visible&&!initialized&&nodes.length)initialFit.restart()
        if(wires.available)wires.requestPaint()
    }
    onOwnerChanged: {
        numberOwner=null;numberGesture=false;stagedNode="";selectedNode="";selectedNodes=[];pendingPin="";wireDragging=false;paletteAnchor=""
        if(graphInput)graphInput.cancelGesture()
        if(nodeInspector)nodeInspector.close()
        if(palette)palette.close()
        if(initialized)Qt.callLater(syncGraphKey)
    }
    onDocumentKeyChanged: if(initialized)Qt.callLater(syncGraphKey)
    onVisibleChanged: {if(!visible)graphInput.cancelGesture();if(visible&&!initialized&&nodes.length)initialFit.restart();if(visible&&wires.available)wires.requestPaint()}
    Timer { id: initialFit; interval: 30; onTriggered: if(graphView.visible&&!graphView.initialized&&surface.width>=40&&surface.height>=40&&graphView.nodes.length){
        // Start readable at the entry, not a miniature overview. Fit remains explicit.
        let n=graphView.nodes[0],p=graphView.nodePosition(n)
        graphView.selectedNode=n.id;graphView.zoom=1;graphView.panX=24-p[0];graphView.panY=40-p[1]
        graphView.initialized=true;wires.requestPaint()
    } }
    Connections {
        target: graphView.owner
        function onChanged(){
            graphView.syncGraphKey()
            if(!graphView.ownerBusy)graphView.localPositions=({})
            if(graphView.selectedWire&&!graphView.links.some(l=>l.from===graphView.selectedWire.from&&l.to===graphView.selectedWire.to))graphView.selectedWire=null
            graphView.selectedNodes=Array.from(graphView.selectedNodes).filter(id=>graphView.nodes.some(n=>n.id===id))
            if(!graphView.ownerBusy&&graphView.selectAdded){graphView.selectAdded=false;if(graphView.nodes.length){graphView.selectedNode=graphView.nodes[graphView.nodes.length-1].id;if(graphView.immediate)graphView.selectedNodes=[graphView.selectedNode];if(graphView.frameAdded)Qt.callLater(graphView.frameSelected)}}
            if(!graphView.ownerBusy&&graphView.paletteWaiting){graphView.paletteWaiting=false;if(graphView.editing)palette.openAtPoint(surface,graphView.palettePoint.x,graphView.palettePoint.y)}
            if(graphView.nodes.length&&!graphView.initialized)initialFit.restart()
            wires.requestPaint()
        }
    }
    Rectangle {
        id: toolbar; visible: !graphView.focusMode; height: visible?(graphView.embedded?44:88):0
        anchors.left: parent.left; anchors.right: parent.right; color: graphView.theme.surface
        RowLayout {
            visible: !graphView.embedded
            x: 4; y: 4; width: parent.width-8; height: 36; spacing: 4
            Text { text: (graphView.documentSnapshot.title||"Граф")+(!graphView.immediate&&graphView.editing?" · черновик":""); color: graphView.theme.accent; font.pixelSize: graphView.theme.fontSize; Layout.fillWidth: true; elide: Text.ElideRight }
            SolumButton { objectName: "graphUndo"; theme: graphView.theme; text: "Отменить"; iconName: "arrow-u-up-left"; iconOnly: true; enabled: (graphView.immediate||!graphView.editing)&&!graphView.ownerBusy && (graphView.state.undo_depth || 0)>0; onClicked: graphView.owner.action("undo") }
            SolumButton { objectName: "graphRedo"; theme: graphView.theme; text: "Повторить"; iconName: "arrow-u-up-right"; iconOnly: true; enabled: (graphView.immediate||!graphView.editing)&&!graphView.ownerBusy && (graphView.state.redo_depth || 0)>0; onClicked: graphView.owner.action("redo") }
            SolumButton { objectName: "graphSave"; theme: graphView.theme; text: "Сохранить граф"; iconName: "check"; iconOnly: true; enabled: (graphView.immediate||!graphView.editing)&&!graphView.ownerBusy&&graphView.nodes.length>0; onClicked: {if(graphView.externalSave)graphView.saveRequested();else graphView.owner.action("save")} }
            SolumButton { objectName: "graphFit"; theme: graphView.theme; text: "Весь граф"; iconName: "arrows-out"; iconOnly: true; onClicked: graphView.fitGraph() }
        }
        RowLayout {
            x: 4; y: graphView.embedded?4:46; width: parent.width-8; height: 36; spacing: 4
            Item { Layout.fillWidth: true; visible: !graphView.embedded }
            SolumButton { objectName: "graphEdit"; visible: !graphView.editing; theme: graphView.theme; text: "Редактировать"; enabled: !graphView.ownerBusy; onClicked: graphView.owner.action("draft.begin") }
            SolumButton { objectName: "graphAdd"; visible: graphView.editing; Layout.fillWidth: graphView.embedded; theme: graphView.theme; text: graphView.embedded?"Найти или добавить ноду":"Нода"; iconName: graphView.embedded?"magnifying-glass":"plus"; enabled: !graphView.ownerBusy; onClicked: graphView.showPaletteAt(surface.width/2,surface.height/2,false) }
            SolumButton { visible: graphView.embedded; theme: graphView.theme; iconOnly: true; iconName: "arrows-out"; text: "Весь граф"; onClicked: graphView.fitGraph() }
            SolumButton { objectName: "graphSelectionMode"; visible: graphView.immediate; theme: graphView.theme; text: "Выделение"; iconName: "stack"; iconOnly: true; selected: graphView.selectionMode; onClicked: {graphView.selectionMode=!graphView.selectionMode;if(graphView.selectionMode){graphView.selectedNode="";graphView.selectedNodes=[]}} }
            SolumButton { objectName: "graphSelectionActions"; visible: graphView.immediate; theme: graphView.theme; text: "Выделенное"; iconName: "dots-three"; iconOnly: true; onClicked: selectionMenu.openAt(this) }
            SolumButton { objectName: "graphApply"; visible: graphView.editing&&!graphView.immediate; theme: graphView.theme; text: "Применить"; selected: true; enabled: !graphView.ownerBusy&&!graphView.numberGesture; onClicked: graphView.owner.action("draft.apply") }
            SolumButton { objectName: "graphDiscard"; visible: graphView.editing&&!graphView.immediate; theme: graphView.theme; text: "Отменить"; enabled: !graphView.ownerBusy&&!graphView.numberGesture; onClicked: graphView.owner.action("draft.cancel") }
        }
    }
    GraphPalette {
        id: palette; theme: graphView.theme; catalogue: graphView.paletteAnchor&&graphView.immediate?graphView.owner.connectionCatalogue(graphView.paletteAnchor):graphView.documentSnapshot.catalogue || []; nameForKind: graphView.label
        domainName: graphView.documentSnapshot.domain==="GAME"?"Blueprint":"VFX"
        onChosen: (kind,target)=>{
            graphView.selectAdded=true;graphView.frameAdded=!graphView.palettePoint.exact
            let ok=graphView.paletteAnchor&&graphView.immediate?
                graphView.owner.addConnectedNode(graphView.paletteAnchor,kind,graphView.palettePoint.worldX,graphView.palettePoint.worldY,target):
                graphView.immediate?graphView.owner.addNode(kind,graphView.palettePoint.worldX,graphView.palettePoint.worldY,target):
                graphView.owner.addNode(kind,graphView.palettePoint.worldX,graphView.palettePoint.worldY)
            if(ok)graphView.pendingPin="";else graphView.selectAdded=false
        }
        onClosed: {graphView.paletteAnchor="";graphView.pendingPin="";graphView.wireDragging=false;wires.requestPaint()}
    }
    ActionMenu {
        id: selectionMenu;theme: graphView.theme;controlPrefix:"graphSelection"
        entries:[{id:"connected",label:"Выделить связанные",icon:"stack"},{id:"copy",label:"Копировать",icon:"copy"},{id:"cut",label:"Вырезать",icon:"copy"},{id:"paste",label:"Вставить",icon:"copy"},{id:"duplicate",label:"Дублировать",icon:"copy"},{id:"delete",label:"Удалить выделенное",icon:"trash"}]
        onActionTriggered: action=>{
            if(action==="connected")graphView.selectConnected()
            else if(action==="copy")graphView.owner.copyNodes(graphView.selectionIds())
            else if(action==="cut"){if(graphView.owner.copyNodes(graphView.selectionIds()))graphView.deleteSelection()}
            else if(action==="paste")graphView.pasteSelection()
            else if(action==="duplicate")graphView.owner.duplicateNodes(graphView.selectionIds(),32,32)
            else if(action==="delete")graphView.deleteSelection()
        }
    }
    ActionMenu {
        id: pinMenu; theme: graphView.theme; controlPrefix: "graphPinActions"
        entries: graphView.inspectedLinks.map((l,i)=>({id:String(i),label:"Разъединить · "+l.from+" → "+l.to,icon:"trash"}))
        onActionTriggered: actionId=>{let l=graphView.inspectedLinks[Number(actionId)];if(l){if(!graphView.editing)graphView.owner.action("draft.begin");graphView.owner.unlink(l.from,l.to)}}
    }
    ActionMenu {
        id: unitMenu; theme: graphView.theme; controlPrefix: "graphUnit"
        entries: (graphView.documentSnapshot.units || []).map(u=>({id:u,label:u,icon:"sliders-horizontal"}))
        onActionTriggered: unit=>graphView.owner.unit(graphView.selectedNode,unit)
    }
    Item {
        id: surface; objectName: "graphSurface"
        anchors.top: toolbar.bottom; anchors.bottom: properties.top; anchors.left: parent.left; anchors.right: parent.right
        clip: true
        onWidthChanged: if(graphView.visible&&!graphView.initialized)initialFit.restart()
        onHeightChanged: if(graphView.visible&&!graphView.initialized)initialFit.restart()
        Timer {
            interval:16;repeat:true
            running:graphView.visible&&graphInput.pressed&&graphInput.moved&&!graphInput.cancelled&&(graphView.nodeDragging||graphView.wireDragging)
            onTriggered:{
                let x=graphInput.mouseX,y=graphInput.mouseY,margin=32
                let dx=x<margin?Math.max(-6,(x-margin)*.18):x>surface.width-margin?Math.min(6,(x-surface.width+margin)*.18):0
                let dy=y<margin?Math.max(-6,(y-margin)*.18):y>surface.height-margin?Math.min(6,(y-surface.height+margin)*.18):0
                if(dx||dy){
                    graphView.panX-=dx;graphView.panY-=dy
                    if(graphView.nodeDragging)graphInput.updateGroup(x,y)
                    if(graphView.wireDragging)graphView.wirePointer=Qt.point((x-graphView.panX)/graphView.zoom,(y-graphView.panY)/graphView.zoom)
                    wires.requestPaint()
                }
            }
        }
        PinchHandler {
            id: graphPinch; objectName: "graphPinch"; target: null
            minimumPointCount: 2; maximumPointCount: 2
            property real startZoom: 1
            property point worldAnchor: Qt.point(0,0)
            onActiveChanged: if(active){
                graphInput.cancelGesture()
                startZoom=graphView.zoom
                worldAnchor=Qt.point((centroid.position.x-graphView.panX)/startZoom,(centroid.position.y-graphView.panY)/startZoom)
                graphView.wireDragging=false
                graphView.pendingPin=""
            }
            function updateView(){if(active){
                graphView.zoom=Math.max(.25,Math.min(2.5,startZoom*activeScale))
                graphView.panX=centroid.position.x-worldAnchor.x*graphView.zoom
                graphView.panY=centroid.position.y-worldAnchor.y*graphView.zoom
                wires.requestPaint()
            }}
            onActiveScaleChanged: updateView()
            onActiveTranslationChanged: updateView()
        }
        MouseArea {
            id: graphInput; z: 20
            objectName: "graphBlankArea"; acceptedButtons: Qt.LeftButton | Qt.RightButton; pressAndHoldInterval: 450
            anchors.fill: parent
            property real sx: 0; property real sy: 0; property real px: 0; property real py: 0
            property bool held: false; property bool moved: false
            property var pressedPin: null
            property var pressedNode: null
            property var pressedLink: null
            property point nodeOrigin: Qt.point(0,0)
            property var groupOrigins: ({})
            property bool wasSelected: false
            property bool cancelled: false
            function cancelGesture(){cancelled=true;graphView.marqueeActive=false;graphView.nodeDragging=false;graphView.trashHovered=false;graphView.localPositions=({});graphView.wireDragging=false;graphView.pendingPin="";wires.requestPaint()}
            function updateGroup(x,y){
                    let positions={},dx=(x-sx+px-graphView.panX)/graphView.zoom,dy=(y-sy+py-graphView.panY)/graphView.zoom
                    for(let id of Object.keys(groupOrigins))positions[id]=[Math.max(-100000,Math.min(100000,groupOrigins[id][0]+dx)),Math.max(-100000,Math.min(100000,groupOrigins[id][1]+dy))]
                    graphView.localPositions=positions;graphView.nodeDragging=true
                    graphView.trashHovered=graphView.immediate&&x>=trashTarget.x&&x<=trashTarget.x+trashTarget.width&&y>=trashTarget.y&&y<=trashTarget.y+trashTarget.height
            }
            onPressed: mouse=>{
                if(graphPinch.active||graphView.ownerBusy){mouse.accepted=false;return}
                sx=mouse.x;sy=mouse.y;px=graphView.panX;py=graphView.panY;held=false;moved=false;cancelled=false
                graphView.forceActiveFocus();let hit=graphView.pinAt(sx,sy)
                pressedPin=hit?hit.pin:null;pressedNode=hit?hit.node:graphView.nodeAt(sx,sy);pressedLink=!pressedNode?graphView.wireAt(sx,sy):null
                if(pressedNode){
                    wasSelected=graphView.isSelected(pressedNode.id)
                    if(graphView.immediate){
                        if(graphView.selectionMode&&!wasSelected)graphView.selectedNodes=graphView.selectionIds().concat([pressedNode.id])
                        else if(!graphView.selectionMode&&!wasSelected)graphView.selectedNodes=[pressedNode.id]
                    }
                    graphView.selectedNode=pressedNode.id;let p=graphView.nodePosition(pressedNode);nodeOrigin=Qt.point(p[0],p[1])
                    let origins={};for(let n of graphView.nodes)if(graphView.isSelected(n.id)){let xy=graphView.nodePosition(n);origins[n.id]=[xy[0],xy[1]]}groupOrigins=origins
                }
                if(mouse.button===Qt.RightButton){held=true;graphView.showPaletteAt(sx,sy,true)}
            }
            onPositionChanged: mouse=>{
                if(!pressed||held||cancelled||graphPinch.active)return
                if(!moved&&Math.hypot(mouse.x-sx,mouse.y-sy)<Qt.styleHints.startDragDistance)return
                moved=true
                if(pressedPin){graphView.pendingPin=pressedPin.id;graphView.wireDragging=true;graphView.wirePointer=Qt.point((mouse.x-graphView.panX)/graphView.zoom,(mouse.y-graphView.panY)/graphView.zoom)}
                else if(pressedNode)updateGroup(mouse.x,mouse.y)
                else if(graphView.immediate&&graphView.selectionMode){
                    graphView.marqueeActive=true;let rect=Qt.rect(Math.min(sx,mouse.x),Math.min(sy,mouse.y),Math.abs(mouse.x-sx),Math.abs(mouse.y-sy));graphView.marqueeRect=rect
                    let ids=[];for(let n of graphView.nodes){let p=graphView.nodePosition(n),x=p[0]*graphView.zoom+graphView.panX,y=p[1]*graphView.zoom+graphView.panY;if(x>=rect.x&&y>=rect.y&&x+190*graphView.zoom<=rect.x+rect.width&&y+graphView.nodeHeight(n)*graphView.zoom<=rect.y+rect.height)ids.push(n.id)}graphView.selectedNodes=ids;graphView.selectedNode=ids.length?ids[0]:""
                }else{graphView.panX=px+mouse.x-sx;graphView.panY=py+mouse.y-sy}
                wires.requestPaint()
            }
            onReleased: mouse=>{
                if(cancelled||held||graphPinch.active)return
                if(pressedPin){if(moved)graphView.finishWire(mouse.x,mouse.y);else graphView.choosePin(pressedPin)}
                else if(pressedNode&&moved){
                    if(graphView.immediate){
                        if(graphView.trashHovered)graphView.deleteSelection()
                        else graphView.owner.moveNodes(Object.keys(graphView.localPositions).map(id=>({id:id,x:graphView.localPositions[id][0],y:graphView.localPositions[id][1]})))
                    }else{let p=graphView.localPositions[pressedNode.id];if(p)graphView.owner.move(pressedNode.id,p[0],p[1])}
                    graphView.localPositions=({})
                }
                else if(pressedNode&&!moved&&graphView.immediate&&graphView.selectionMode&&wasSelected){graphView.selectedNodes=graphView.selectionIds().filter(id=>id!==pressedNode.id);graphView.selectedNode=graphView.selectedNodes.length?graphView.selectedNodes[0]:""}
                else if(pressedLink&&!moved){graphView.selectedWire=pressedLink;graphView.inspectedLinks=[pressedLink];pinMenu.openAtPoint(surface,mouse.x,mouse.y)}
                else if(!pressedNode&&!moved){graphView.selectedWire=null;if(graphView.pendingPin)graphView.pendingPin="";else{graphView.selectedNode="";graphView.selectedNodes=[]}graphView.wireDragging=false}
                graphView.marqueeActive=false;graphView.nodeDragging=false;graphView.trashHovered=false
                wires.requestPaint()
            }
            onCanceled: cancelGesture()
            onPressAndHold: mouse=>{
                if(moved||cancelled)return
                held=true
                if(pressedPin){graphView.inspectedLinks=graphView.links.filter(l=>l.from===pressedPin.id||l.to===pressedPin.id);if(graphView.inspectedLinks.length)pinMenu.openAtPoint(surface,mouse.x,mouse.y)}
                else if(pressedNode)nodeInspector.showNode(pressedNode.id)
                else if(pressedLink){graphView.selectedWire=pressedLink;graphView.inspectedLinks=[pressedLink];pinMenu.openAtPoint(surface,mouse.x,mouse.y)}
                else graphView.showPaletteAt(mouse.x,mouse.y,true)
            }
            onWheel: wheel=>{graphView.zoomAt(wheel.angleDelta.y>0?1.1:1/1.1,wheel.x,wheel.y);wheel.accepted=true}
        }
        Rectangle {
            objectName:"graphMarquee";z:25;visible:graphView.marqueeActive
            x:graphView.marqueeRect.x;y:graphView.marqueeRect.y;width:graphView.marqueeRect.width;height:graphView.marqueeRect.height
            color:Qt.rgba(.5,.7,.8,.12);border.color:graphView.theme.accent;radius:2
        }
        Rectangle {
            id:trashTarget;objectName:"graphTrash";z:30;visible:graphView.immediate&&graphView.nodeDragging
            width:180;height:52;x:(parent.width-width)/2;y:parent.height-height-12;radius:12
            color:graphView.trashHovered?"#853e43":graphView.theme.surface;border.color:graphView.trashHovered?"#ff9898":graphView.theme.line
            Row {anchors.centerIn:parent;spacing:8
                SolumIcon {theme:graphView.theme;name:"trash";width:22;height:22}
                Text {text:"Удалить · "+graphView.selectionIds().length;color:graphView.theme.text;font.pixelSize:13}
            }
        }
        Canvas {
            id: wires; anchors.fill: parent
            objectName: "graph.wires"
            onAvailableChanged: if(available)requestPaint()
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            onPaint: {
                let ctx=getContext("2d");ctx.reset();ctx.clearRect(0,0,width,height)
                let step=32*graphView.zoom;ctx.strokeStyle="#243039";ctx.lineWidth=.6;ctx.beginPath()
                for(let x=graphView.panX%step;x<width;x+=step){ctx.moveTo(x,0);ctx.lineTo(x,height)}
                for(let y=graphView.panY%step;y<height;y+=step){ctx.moveTo(0,y);ctx.lineTo(width,y)}ctx.stroke()
                ctx.save();ctx.translate(graphView.panX,graphView.panY);ctx.scale(graphView.zoom,graphView.zoom)
                for(let link of graphView.links){
                    let path=graphView.wireGeometry(link);if(!path)continue
                    let selected=graphView.selectedWire&&graphView.selectedWire.from===link.from&&graphView.selectedWire.to===link.to
                    ctx.strokeStyle=selected?graphView.theme.accent:graphView.pinColor(path.start.pin.types);ctx.lineWidth=selected?4:2.3
                    ctx.beginPath();ctx.moveTo(path.start.x,path.start.y)
                    for(let seg of path.segments){
                        if(seg[0]==="L")ctx.lineTo(seg[1],seg[2])
                        else if(seg[0]==="Q")ctx.quadraticCurveTo(seg[1],seg[2],seg[3],seg[4])
                        else ctx.bezierCurveTo(seg[1],seg[2],seg[3],seg[4],seg[5],seg[6])
                    }ctx.stroke()
                    if(path.branch){ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();ctx.arc(path.branch.x,path.branch.y,3.5,0,Math.PI*2);ctx.fill()}
                }
                if(graphView.pendingPin&&graphView.wireDragging){
                    let a=graphView.pinPoint(graphView.pendingPin)
                    if(a){let b=graphView.wirePointer,d=Math.max(40,Math.abs(b.x-a.x)*.45)
                        ctx.strokeStyle=graphView.pinColor(a.pin.types);ctx.lineWidth=2.3
                        ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.bezierCurveTo(a.x+d,a.y,b.x-d,b.y,b.x,b.y);ctx.stroke()}
                }
                ctx.restore()
            }
        }
        Item {
            id: stage; x: graphView.panX; y: graphView.panY; scale: graphView.zoom; transformOrigin: Item.TopLeft
            Repeater {
                model: graphView.nodes
                Rectangle {
                    id: nodeBox
                    required property var modelData
                    x: graphView.nodePosition(modelData)[0]; y: graphView.nodePosition(modelData)[1]
                    width: 190; height: graphView.nodeHeight(modelData); radius: 7
                    property color typeInk: graphView.pinColor(modelData.pins.filter(p=>p.output&&p.types.indexOf("exec")<0).length?modelData.pins.filter(p=>p.output&&p.types.indexOf("exec")<0)[0].types:["exec"])
                    gradient: Gradient {
                        GradientStop { position: 0; color: Qt.tint("#2b373e",Qt.rgba(nodeBox.typeInk.r,nodeBox.typeInk.g,nodeBox.typeInk.b,.085)) }
                        GradientStop { position: .55; color: "#1a242b" }
                        GradientStop { position: 1; color: "#141d23" }
                    }
                    border.color: graphView.isSelected(modelData.id)?graphView.theme.accent:"#38484f"
                    Rectangle {
                        width: parent.width-2; height: 31; x: 1; y: 1; radius: 6
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position: 0; color: Qt.tint("#263036",Qt.rgba(nodeBox.typeInk.r,nodeBox.typeInk.g,nodeBox.typeInk.b,.36)) }
                            GradientStop { position: .42; color: Qt.tint("#263036",Qt.rgba(nodeBox.typeInk.r,nodeBox.typeInk.g,nodeBox.typeInk.b,.17)) }
                            GradientStop { position: 1; color: "#263036" }
                        }
                    }
                    Text { x: 12; y: 8; width: parent.width-24; elide: Text.ElideRight; text: nodeBox.modelData.caption||graphView.label(nodeBox.modelData.kind); font.pixelSize: 13; font.weight: Font.DemiBold; color: graphView.theme.text }
                    Text { x: 12; y: 36; width: parent.width-24; elide: Text.ElideRight
                        text: {let n=nodeBox.modelData,v=n.property_values||{};if(v[n.id+":literal"]!==undefined)return String(v[n.id+":literal"]);if(v[n.id+":name"]!==undefined)return v[n.id+":name"];return n.kind==="Number"?n.params.value+" · "+n.params.unit:n.entryRole==="event"||n.kind==="BeginPlay"?"Событие":n.entryRole==="function"?"Функция":""}
                        font.pixelSize: 11; color: graphView.theme.muted }
                    Repeater {
                        model: nodeBox.modelData.pins
                        Item {
                            id: pinRow
                            required property var modelData
                            x: modelData.output?95:0; y: 48+modelData.row*29; width: 95; height: 28
                            Rectangle {
                                objectName: "graphPinDot:"+pinRow.modelData.id
                                x: pinRow.modelData.output?89:-6; y: 8; width: 12; height: 12; radius: 6
                                color: pinRow.modelData.connected?graphView.pinColor(pinRow.modelData.types):graphView.theme.surface
                                border.color: graphView.pendingPin===pinRow.modelData.id?"white":graphView.pinColor(pinRow.modelData.types); border.width: 2
                            }
                            Text { x: pinRow.modelData.output?0:14; width: 80; anchors.verticalCenter: parent.verticalCenter; horizontalAlignment: pinRow.modelData.output?Text.AlignRight:Text.AlignLeft; rightPadding: pinRow.modelData.output?14:0; text: pinRow.modelData.label || pinRow.modelData.name || ""; elide: Text.ElideRight; font.pixelSize: 11; color: graphView.theme.text }
                        }
                    }
                }
            }
        }
    }
    Rectangle {
        id: properties; visible: !graphView.focusMode&&!graphView.embedded; height: visible?(graphView.editing?150:108):0
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        color: graphView.theme.surface
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 6; spacing: 3
            RowLayout {
                Layout.fillWidth: true
                Text { Layout.fillWidth: true; text: graphView.pendingPin?"Выберите вход для "+graphView.pendingPin:graphView.chosen.caption||graphView.label(graphView.chosen.kind || "Граф"); color: graphView.theme.text; font.pixelSize: graphView.theme.fontSize; elide: Text.ElideRight }
                SolumButton { objectName: "graphFrameSelected"; theme: graphView.theme; text: "К узлу"; onClicked: graphView.frameSelected() }
                SolumButton { objectName: "graphProperties"; theme: graphView.theme; text: "Изменить"; iconName: "sliders-horizontal"; enabled: Boolean(graphView.chosen.id)&&!graphView.numberGesture; onClicked: {if(!graphView.editing)graphView.owner.action("draft.begin");nodeInspector.showNode(graphView.selectedNode)} }
                SolumButton { objectName: "graphDelete"; visible: graphView.editing; theme: graphView.theme; text: "Удалить ноду"; iconName: "trash"; iconOnly: true; enabled: !graphView.ownerBusy&&Boolean(graphView.chosen.id)&&(!graphView.immediate||graphView.chosen.id!=="n0")&&graphView.chosen.kind!=="Root"&&graphView.chosen.kind!=="Output"; onClicked: graphView.deleteSelection() }
                NumberEditor {
                    visible: !graphView.immediate&&graphView.chosen.kind==="Number"; enabled: !graphView.ownerBusy||graphView.numberGesture
                    theme: graphView.theme; propertyKey: "node/"+(graphView.chosen.id || ""); controlIdentity: "graph.value"; controlPrefix: "graph:"
                    value: graphView.numberGesture&&graphView.stagedNode===graphView.chosen.id?graphView.stagedNumber:graphView.chosen.params?graphView.chosen.params.value || 0:0
                    minimum: 0; maximum: 100; step: .1; Layout.preferredWidth: 180
                    onGestureStarted: (key,value)=>{graphView.numberOwner=graphView.owner;graphView.stagedNode=key.substring(5);graphView.stagedNumber=value;graphView.numberGesture=true}
                    onEditRequested: (key,value)=>{if(key.indexOf("node/")===0){if(graphView.numberGesture&&graphView.stagedNode===key.substring(5))graphView.stagedNumber=value;else graphView.owner.number(key.substring(5),value)}}
                    onGestureFinished: (key,cancelled)=>{let id=graphView.stagedNode,value=graphView.stagedNumber,source=graphView.numberOwner;graphView.numberGesture=false;graphView.numberOwner=null;if(source&&source===graphView.owner)source.number(id,value)}
                }
            }
            SolumButton { visible: graphView.pendingPin!==""; theme: graphView.theme; text: "Отменить соединение"; onClicked: {graphView.pendingPin="";graphView.wireDragging=false;wires.requestPaint()} }
            SolumButton { objectName: "graphUnitChoice"; visible: !graphView.immediate&&graphView.editing&&(graphView.chosen.kind==="Number"||graphView.chosen.kind==="Curve"); theme: graphView.theme; text: "Единицы: "+(graphView.chosen.params?graphView.chosen.params.unit || "unitless":""); enabled: !graphView.ownerBusy; onClicked: unitMenu.openAt(this) }
            Text { Layout.fillWidth: true; text: graphView.ownerMessage; color: graphView.theme.muted; font.pixelSize: graphView.theme.fontSize-1; elide: Text.ElideRight }
            Text { visible: graphView.documentSnapshot.domain!=="GAME"; Layout.fillWidth: true; text: "VFX-граф"; color: graphView.theme.muted; font.pixelSize: graphView.theme.fontSize-2 }
        }
    }
    onSelectedWireChanged: wires.requestPaint()
    Keys.onEscapePressed: handleBack()
}
