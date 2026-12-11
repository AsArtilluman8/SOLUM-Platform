import QtQuick

Item {
    id: editor
    required property QtObject theme
    property QtObject curveSource: typeof probe!=="undefined" ? probe : null
    readonly property var keys: curveSource ? curveSource.keys : []
    onKeysChanged: { if (graph) graph.requestPaint() }
    property bool interactive: true
    property bool compact: false
    objectName: interactive ? "curveEditor" : "curveThumbnail"
    property int dragPresses: 0
    property int dragMoves: 0
    Canvas {
        id: graph
        anchors.fill: parent
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections { target: editor.curveSource; ignoreUnknownSignals: true; function onChanged() { graph.requestPaint() } }
        onPaint: {
            var c=getContext("2d");c.clearRect(0,0,width,height)
            c.fillStyle=editor.theme.field;c.fillRect(0,0,width,height)
            c.strokeStyle=editor.theme.line;c.lineWidth=1
            for(var i=0;i<=5 && !editor.compact;i++) {
                var x=16+(width-32)*i/5,y=16+(height-32)*i/5
                c.beginPath();c.moveTo(x,16);c.lineTo(x,height-16);c.stroke()
                c.beginPath();c.moveTo(16,y);c.lineTo(width-16,y);c.stroke()
            }
            c.strokeStyle=editor.theme.accent;c.lineWidth=2;c.beginPath()
            var points=editor.keys
            for(var k=0;k<points.length;k++) {
                var px=16+points[k].t*(width-32),py=16+(1-points[k].v)*(height-32)
                if(k===0)c.moveTo(px,py);else c.lineTo(px,py)
            }
            c.stroke()
        }
    }
    Repeater {
        model: editor.interactive ? editor.keys.length : 0
        Item {
            id: key
            required property int index
            objectName: "curveKey"+index
            x: 16+editor.keys[index].t*(editor.width-32)-24
            y: 16+(1-editor.keys[index].v)*(editor.height-32)-24
            width: 48; height: 48
            Rectangle { anchors.centerIn: parent; width: 14; height: 14; radius: 7; color: editor.theme.surface; border.color: editor.theme.accent; border.width: 2 }
            MouseArea {
                anchors.fill: parent; preventStealing: true
                onPressed: editor.dragPresses++
                onPositionChanged: mouse=> {
                    if(!pressed)return
                    editor.dragMoves++
                    var p=mapToItem(editor,mouse.x,mouse.y)
                    if(editor.curveSource && editor.width>32 && editor.height>32)
                        editor.curveSource.moveKey(key.index,(p.x-16)/(editor.width-32),1-(p.y-16)/(editor.height-32))
                }
            }
        }
    }
}
