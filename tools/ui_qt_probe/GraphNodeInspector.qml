import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: nodePanel
    required property QtObject theme
    required property QtObject owner
    readonly property var documentSnapshot: owner?owner.snapshot:({})
    readonly property bool ownerBusy: !owner||owner.busy
    readonly property string ownerMessage: owner?owner.message:""
    property string nodeId: ""
    property string contextTitle: ""
    property int keyIndex: 0
    readonly property var node: {for(let n of nodePanel.documentSnapshot.nodes || [])if(n.id===nodeId)return n;return ({})}
    readonly property bool editing: nodePanel.documentSnapshot.domain==="GAME"||Boolean(nodePanel.documentSnapshot.draft&&nodePanel.documentSnapshot.draft.active)
    readonly property var schema: {
        let fields=node.property_schema || []
        if(node.kind==="Curve"&&node.params&&keyIndex<node.params.x.length){
            fields=fields.concat([{id:nodeId+":x."+keyIndex,field:"x."+keyIndex,label:"Время ключа",type:"number",min:0,max:1,presentations:["number"],readOnly:keyIndex===0||keyIndex===node.params.x.length-1,readOnlyReason:"Первая и последняя точки закреплены по времени"},
                {id:nodeId+":y."+keyIndex,field:"y."+keyIndex,label:"Значение ключа",type:"number",min:0,max:1,presentations:["number"]}])
        }
        return fields.map(f=>Object.assign({},f,{readOnly:Boolean(f.readOnly)||!editing||nodePanel.ownerBusy,readOnlyReason:f.readOnlyReason || (!editing?"Сначала откройте черновик":"Дождитесь проверки значения")}))
    }
    readonly property var values: {
        let v=Object.assign({},node.property_values || {})
        if(node.kind==="Curve"&&node.params&&keyIndex<node.params.x.length){v[nodeId+":x."+keyIndex]=node.params.x[keyIndex];v[nodeId+":y."+keyIndex]=node.params.y[keyIndex]}
        return v
    }
    parent: theme.popupParent || Overlay.overlay; scale: theme.popupScale; objectName: "graphNodeInspector"
    transformOrigin: Popup.TopLeft
    width: Math.min(460,parent ? parent.width-24 : 460); height: Math.min(680,parent ? parent.height-24 : 680)
    x: parent ? Math.round((parent.width-width)/2) : 0; y: parent ? Math.round((parent.height-height)/2) : 0
    modal: true; focus: true; padding: 10;closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    enter: Transition {}
    exit: Transition {}
    function showNode(id){if(!owner)return;nodeId=id;contextTitle=String(nodePanel.documentSnapshot.title||"");keyIndex=0;open()}
    onOwnerChanged:{nodeId="";contextTitle="";if(opened)close()}
    Connections { target: nodePanel.owner; function onChanged(){if(nodePanel.opened&&String(nodePanel.documentSnapshot.title||"")!==nodePanel.contextTitle)nodePanel.close()} }
    background: Rectangle { color: nodePanel.theme.surface; radius: nodePanel.theme.radius; border.color: nodePanel.theme.line }
    contentItem: ColumnLayout {
        spacing: 8
        RowLayout {
            Layout.fillWidth: true
            Text { text: nodePanel.nodeId+" · "+(nodePanel.node.kind || "Нет ноды"); color: nodePanel.theme.text; font.pixelSize: nodePanel.theme.fontSize; Layout.fillWidth: true; elide: Text.ElideRight }
            SolumButton { objectName: "graphInspectorClose"; theme: nodePanel.theme; text: "Закрыть"; onClicked: nodePanel.close() }
        }
        SolumButton { objectName: "graphInspectorEdit"; visible: !nodePanel.editing; theme: nodePanel.theme; text: "Редактировать в черновике"; enabled: !nodePanel.ownerBusy; onClicked: nodePanel.owner.action("draft.begin"); Layout.fillWidth: true }
        Rectangle {
            visible: nodePanel.node.kind==="Color"; Layout.fillWidth: true; Layout.preferredHeight: 54
            color: "transparent"
            Checkerboard { anchors.fill: parent; cellSize: 8 }
            Rectangle { anchors.fill: parent; color: nodePanel.node.params&&nodePanel.node.params.rgba?Qt.rgba(nodePanel.node.params.rgba[0],nodePanel.node.params.rgba[1],nodePanel.node.params.rgba[2],nodePanel.node.params.rgba[3]):"transparent" }
        }
        Canvas {
            id: curvePreview; visible: nodePanel.node.kind==="Curve"; Layout.fillWidth: true; Layout.preferredHeight: 84
            onPaint: {
                let c=getContext("2d");c.reset();c.clearRect(0,0,width,height)
                if(!nodePanel.node.params||nodePanel.node.kind!=="Curve")return
                let p=nodePanel.node.params;c.strokeStyle=nodePanel.theme.accent;c.lineWidth=2;c.beginPath()
                for(let i=0;i<p.x.length;i++){let x=6+p.x[i]*(width-12),y=height-6-p.y[i]*(height-12);if(i===0)c.moveTo(x,y);else c.lineTo(x,y)}c.stroke()
            }
            Connections { target: nodePanel.owner; function onChanged(){curvePreview.requestPaint()} }
        }
        RowLayout {
            visible: nodePanel.node.kind==="Curve"; Layout.fillWidth: true
            SolumButton { objectName: "curveKeyPrev"; theme: nodePanel.theme; text: "‹"; enabled: nodePanel.keyIndex>0; onClicked: nodePanel.keyIndex-- }
            Text { Layout.fillWidth: true; text: "Ключ "+(nodePanel.keyIndex+1)+" / "+(nodePanel.node.params&&nodePanel.node.params.x?nodePanel.node.params.x.length:0); color: nodePanel.theme.text; font.pixelSize: nodePanel.theme.fontSize }
            SolumButton { objectName: "curveKeyNext"; theme: nodePanel.theme; text: "›"; enabled: nodePanel.node.params&&nodePanel.node.params.x?nodePanel.keyIndex<nodePanel.node.params.x.length-1:false; onClicked: nodePanel.keyIndex++ }
            SolumButton { objectName: "curveKeyAdd"; theme: nodePanel.theme; text: "+"; enabled: nodePanel.editing&&!nodePanel.ownerBusy; onClicked: nodePanel.owner.curve(nodePanel.nodeId,"add",-1) }
            SolumButton { objectName: "curveKeyRemove"; theme: nodePanel.theme; text: "−"; enabled: nodePanel.editing&&!nodePanel.ownerBusy&&nodePanel.keyIndex>0&&nodePanel.node.params&&nodePanel.keyIndex<nodePanel.node.params.x.length-1; onClicked: {let i=nodePanel.keyIndex;nodePanel.keyIndex=0;nodePanel.owner.curve(nodePanel.nodeId,"remove",i)} }
        }
        ScrollView {
            Layout.fillWidth: true; Layout.fillHeight: true; contentWidth: availableWidth; clip: true
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            PropertyInspector {
                width: parent.width; theme: nodePanel.theme; schema: nodePanel.schema; values: nodePanel.values; deferNumberGesture: true
                onCommit: (id,value)=>{if(!nodePanel.owner||String(nodePanel.documentSnapshot.title||"")!==nodePanel.contextTitle)return;let split=id.indexOf(":");if(id.substring(0,split)===nodePanel.nodeId)nodePanel.owner.setNodeProperty(nodePanel.nodeId,id.substring(split+1),value)}
            }
        }
        Text { Layout.fillWidth: true; text: nodePanel.ownerMessage; color: nodePanel.theme.muted; font.pixelSize: nodePanel.theme.fontSize-1; wrapMode: Text.WordWrap }
    }
}
