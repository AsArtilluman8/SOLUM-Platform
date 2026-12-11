import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Modal color gestures are outside the inspector Flickable; Apply commits once.
SolumDialog {
    id: editor
    property bool alphaAllowed: true
    property color original: "white"
    property color draft: original
    property string feedback: ""
    property var receiver: null
    property string parameterTitle: "Цвет"
    property real selectedHue: 0
    property real selectedSaturation: 0
    property real selectedValue: 1
    property real selectedAlpha: 1
    property bool composing: false
    signal colorCommitted(color value)
    preferredWidth: 332; preferredHeight: 440; padding: 16
    function syncColor(){selectedHue=Math.max(0,draft.hsvHue);selectedSaturation=draft.hsvSaturation;selectedValue=draft.hsvValue;selectedAlpha=draft.a}
    function compose(){feedback="";composing=true;draft=Qt.hsva(selectedHue,selectedSaturation,selectedValue,selectedAlpha);composing=false}
    function controlHs(h,s){selectedHue=Math.max(0,Math.min(1,h));selectedSaturation=Math.max(0,Math.min(1,s));compose()}
    function controlValue(v){selectedValue=Math.max(0,Math.min(1,v));compose()}
    function begin(value){original=value;draft=value;syncColor();feedback="";open()}
    function edit(value,allowAlpha,callback,label){alphaAllowed=allowAlpha;receiver=callback;parameterTitle=label||"Цвет";begin(value)}
    onClosed: receiver=null
    onDraftChanged: {feedback="";if(!composing)syncColor()}
    function acceptHex(text){
        let pattern=alphaAllowed?/^#([a-fA-F0-9]{6}|[a-fA-F0-9]{8})$/:/^#[a-fA-F0-9]{6}$/
        if(pattern.test(text)){draft=text;feedback="";return true}
        feedback=alphaAllowed?"Введите #RRGGBB или #AARRGGBB":"Введите #RRGGBB";return false
    }
    function hex(c){return (alphaAllowed&&c.a<1?"#"+Math.round(c.a*255).toString(16).padStart(2,"0"):"#")+[c.r,c.g,c.b].map(x=>Math.round(x*255).toString(16).padStart(2,"0")).join("").toUpperCase()}
    background: Rectangle { color: editor.theme.surface; border.color: editor.theme.line; radius: 8 }
    header: Text { text: editor.parameterTitle; color: editor.theme.text; padding: 16; font.pixelSize: 15 }
    contentItem: ScrollView {
      contentWidth: availableWidth; implicitHeight: colorForm.implicitHeight; clip: true
      ColumnLayout {
        id: colorForm; width: parent.width; spacing: 10
        RowLayout {
            Layout.fillWidth: true; spacing: 16
            Item {
                id: wheel; Layout.fillWidth: true; Layout.preferredHeight: Math.max(96,Math.min(width,editor.height-205))
                Canvas {
                    objectName: "colorWheel"
                    anchors.fill: parent
                    // A hidden popup may acquire/change its Canvas size before a
                    // paintable surface exists. Repaint on actual admission,
                    // visibility and size changes, not on every frame.
                    onAvailableChanged: if(available&&visible)requestPaint()
                    onVisibleChanged: if(available&&visible)requestPaint()
                    onWidthChanged: if(available&&visible)requestPaint()
                    onHeightChanged: if(available&&visible)requestPaint()
                    onPaint: {
                        // Qt's native conical gradient avoids wedge seams and a JS pixel loop.
                        // Context2D.createConicalGradient is part of the shipped Qt Canvas API.
                        let c=getContext("2d"),r=Math.min(width,height)/2
                        c.clearRect(0,0,width,height)
                        let hue=c.createConicalGradient(r,r,0)
                        for(let i=0;i<=6;i++)hue.addColorStop(i/6,Qt.hsva(1-i/6,1,1,1))
                        c.fillStyle=hue;c.beginPath();c.arc(r,r,r-2,0,Math.PI*2);c.fill()
                        let saturation=c.createRadialGradient(r,r,0,r,r,r-2)
                        saturation.addColorStop(0,"white");saturation.addColorStop(1,"transparent")
                        c.fillStyle=saturation;c.fill()
                    }
                }
                Rectangle { width: 14; height: 14; radius: 7; color: "transparent"; border.color: "white"; border.width: 2
                    x: Math.min(wheel.width,wheel.height)/2+Math.cos(editor.selectedHue*Math.PI*2)*editor.selectedSaturation*(Math.min(wheel.width,wheel.height)/2-2)-7
                    y: Math.min(wheel.height,wheel.width)/2+Math.sin(editor.selectedHue*Math.PI*2)*editor.selectedSaturation*(Math.min(wheel.width,wheel.height)/2-2)-7
                }
                MouseArea { anchors.fill: parent; preventStealing: true
                    function sample(m){let r=Math.min(width,height)/2,x=m.x-r,y=m.y-r;editor.controlHs((Math.atan2(y,x)/(2*Math.PI)+1)%1,Math.min(1,Math.hypot(x,y)/(r-2)))}
                    onPressed: m=>sample(m);onPositionChanged: m=>{if(pressed)sample(m)}
                }
            }
            Rectangle {
                Layout.preferredWidth: 26; Layout.fillHeight: true
                gradient: Gradient { GradientStop { position: 0; color: Qt.hsva(editor.selectedHue,editor.selectedSaturation,1,1) } GradientStop { position: 1; color: "black" } }
                Rectangle { x: -3; y: (1-editor.selectedValue)*(parent.height-4); width: parent.width+6; height: 4; color: "transparent"; border.color: "white" }
                MouseArea { anchors.fill: parent; anchors.leftMargin: -6; anchors.rightMargin: -6; preventStealing: true
                    function sample(m){editor.controlValue(1-Math.max(0,Math.min(1,m.y/height)))}
                    onPressed: m=>sample(m);onPositionChanged: m=>{if(pressed)sample(m)}
                }
            }
        }
        AlphaSlider { visible: editor.alphaAllowed; Layout.fillWidth: true; theme: editor.theme; sampleColor: editor.draft; value: editor.selectedAlpha; onMoved: {editor.selectedAlpha=value;editor.compose()} }
        RowLayout {
            ColorSwatch { theme: editor.theme; sampleColor: editor.original; Layout.preferredWidth: 34; Layout.preferredHeight: 34 }
            ColorSwatch { theme: editor.theme; sampleColor: editor.draft; Layout.preferredWidth: 34; Layout.preferredHeight: 34 }
            ValueField { id: hexField; objectName: "color.hex"; theme: editor.theme; Layout.fillWidth: true; maximumLength: 9
                Binding { target: hexField; property: "text"; when: !hexField.activeFocus; value: editor.hex(editor.draft) }
                onEditingFinished: {
                    editor.acceptHex(text)
                    focus=false
                }
            }
        }
        Text { visible: text!==""; text: editor.feedback; color: "#e78b9b"; font.pixelSize: 12;Layout.fillWidth: true;wrapMode: Text.WordWrap }
    }
    }
    footer: RowLayout {
        SolumButton { theme: editor.theme; text: "Отмена"; onClicked: editor.close() }
        Item { Layout.fillWidth: true }
        SolumButton { objectName: "color.apply"; theme: editor.theme; text: "Применить"; enabled: editor.feedback===""; onClicked: {
            if(hexField.activeFocus&&!editor.acceptHex(hexField.text))return
            let result=typeof editor.receiver==="function"?editor.receiver(editor.hex(editor.draft)):true
            if(result===false||result&&result.accepted===false){editor.draft=editor.original;editor.feedback=result&&result.message?result.message:"Цвет не применён";return}
            editor.colorCommitted(editor.draft);editor.close()
        } }
    }
}
