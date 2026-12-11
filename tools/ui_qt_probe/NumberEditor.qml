import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

FocusScope {
    id: editor
    required property QtObject theme
    required property string propertyKey
    required property real value
    property real minimum: 0
    property real maximum: 1
    property real step: 0.01
    // Optional descriptor-owned units/second; zero selects a local, range-bounded
    // default. A broad validity range (e.g. +/-1e6) is NOT a useful scrub rate.
    property real scrubRate: 0
    property real sensitivity: 1
    property string controlIdentity: propertyKey
    property string fieldObjectName: "number-field:"+controlIdentity
    property string controlPrefix: ""
    property bool deferGesture: false
    property bool showStepper: false
    readonly property real displayValue: dragging&&deferGesture?bounded(accumulated):value
    readonly property real increment: step>0 ? step : 0.01
    property bool dragging: false
    property real displacement: 0
    property real originValue: 0
    property real accumulated: 0
    property real lastTime: 0
    property real originX: 0
    property string capturedKey: ""
    readonly property real span: Math.max(0,maximum-minimum)
    readonly property real baseRate: scrubRate>0 ? scrubRate
        : Math.max(step>0?step*5:0,Math.min(span*.08,Math.pow(Math.max(1,Math.abs(originValue)),.65)*.6))
    readonly property real speed: Math.abs(displacement)<=10 || span===0 ? 0
        : (displacement<0?-1:1)*baseRate*Math.max(.05,Math.min(8,sensitivity))
          *Math.min(4,Math.pow((Math.abs(displacement)-10)/80,1.5))
    signal editRequested(string capturedProperty,real nextValue)
    signal gestureStarted(string capturedProperty,real originalValue)
    signal gestureFinished(string capturedProperty,bool cancelled)
    implicitWidth: 240
    implicitHeight: theme.target
    function bounded(v) {
        let next=Math.max(minimum,Math.min(maximum,v))
        if(step>0) next=minimum+Math.round((next-minimum)/step)*step
        return Math.max(minimum,Math.min(maximum,next))
    }
    function send(v,key) { if(enabled && key===propertyKey && isFinite(v) && !(dragging&&deferGesture)) editRequested(key,bounded(v)) }
    function finish(cancelled) {
        if(!dragging)return
        dragging=false
        if(deferGesture)send(cancelled?originValue:accumulated,capturedKey)
        else if(cancelled) send(originValue,capturedKey)
        gestureFinished(capturedKey,cancelled)
    }
    onVisibleChanged: if(!visible) finish(true)
    onEnabledChanged: if(!enabled) finish(true)
    onPropertyKeyChanged: finish(false)
    Keys.onEscapePressed: event=> { if(dragging) { finish(true); event.accepted=true } }
    RowLayout {
        anchors.fill: parent; spacing: 3
        Rectangle {
            id: grip
            objectName: editor.controlPrefix+"number-drag:"+editor.controlIdentity
            Layout.preferredWidth: 24; Layout.preferredHeight: editor.theme.target
            radius: editor.theme.radius
            color: editor.dragging ? editor.theme.selection : editor.theme.field
            border.color: editor.dragging ? editor.theme.accent : editor.theme.line
            border.width: 0
            SolumIcon {
                anchors.centerIn: parent; theme: editor.theme; name: "arrows-horizontal"
                accented: editor.dragging; width: 20; height: 20
            }
            ToolTip.visible: editor.dragging
            ToolTip.text: "Темп: "+editor.speed.toFixed(2)+" / с"
            MouseArea {
                anchors.fill: parent; preventStealing: true
                onPressed: mouse=> {
                    editor.forceActiveFocus()
                    editor.originX=mapToItem(null,mouse.x,mouse.y).x
                    editor.originValue=editor.value;editor.accumulated=editor.value
                    editor.capturedKey=editor.propertyKey
                    editor.displacement=0;editor.lastTime=Date.now();editor.dragging=true
                    editor.gestureStarted(editor.capturedKey,editor.originValue)
                }
                onPositionChanged: mouse=> { if(pressed) editor.displacement=mapToItem(null,mouse.x,mouse.y).x-editor.originX }
                onReleased: editor.finish(false)
                onCanceled: editor.finish(true)
            }
        }
        SolumButton {
            visible: editor.showStepper
            objectName: editor.controlPrefix+"number-minus:"+editor.controlIdentity
            theme: editor.theme; text: "Уменьшить"; iconName: "caret-right"; iconRotation: 180; iconOnly: true
            autoRepeat: true
            onClicked: editor.send(editor.value-editor.increment,editor.propertyKey)
        }
        ValueField {
            id: field
            property string capturedFieldKey: ""
            onActiveFocusChanged: if(activeFocus)capturedFieldKey=editor.propertyKey
            theme: editor.theme; Layout.fillWidth: true; Layout.preferredWidth: 72; Layout.minimumWidth: 44
            objectName: editor.fieldObjectName
            inputMethodHints: Qt.ImhFormattedNumbersOnly
            Binding { target: field; property: "text"; value: String(Number(editor.displayValue.toFixed(4))); when: !field.activeFocus }
            onEditingFinished: {
                let next=Number(text.replace(",","."))
                if(capturedFieldKey===editor.propertyKey)editor.editRequested(capturedFieldKey,next)
                focus=false
            }
        }
        SolumButton {
            visible: editor.showStepper
            objectName: editor.controlPrefix+"number-plus:"+editor.controlIdentity
            theme: editor.theme; text: "Увеличить"; iconName: "caret-right"; iconOnly: true
            autoRepeat: true
            onClicked: editor.send(editor.value+editor.increment,editor.propertyKey)
        }

    }
    Timer {
        interval: 40; repeat: true
        running: editor.dragging && editor.speed!==0
        onRunningChanged: if(running) editor.lastTime=Date.now()
        onTriggered: {
            if(editor.capturedKey!==editor.propertyKey) { editor.finish(false);return }
            let now=Date.now(),dt=Math.max(0,Math.min(0.1,(now-editor.lastTime)/1000))
            editor.lastTime=now
            editor.accumulated=Math.max(editor.minimum,Math.min(editor.maximum,editor.accumulated+editor.speed*dt))
            editor.send(editor.accumulated,editor.capturedKey)
        }
    }
}
