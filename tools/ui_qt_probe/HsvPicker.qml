import QtQuick

Item {
    id: picker
    required property QtObject theme
    property QtObject colorSource: typeof probe!=="undefined" ? probe : null
    readonly property color currentColor: colorSource ? colorSource.color : "#000000"
    readonly property real hue: currentColor.hsvHue < 0 ? 0 : currentColor.hsvHue
    Rectangle {
        id: sv
        width: parent.width-40; height: parent.height; radius: 10
        color: Qt.hsva(picker.hue,1,1,1); clip: true
        Rectangle { anchors.fill: parent; gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "white" } GradientStop { position: 1; color: "transparent" } } }
        Rectangle { anchors.fill: parent; gradient: Gradient { GradientStop { position: 0; color: "transparent" } GradientStop { position: 1; color: "black" } } }
        Rectangle { x: picker.currentColor.hsvSaturation*(sv.width-16); y: (1-picker.currentColor.hsvValue)*(sv.height-16); width: 16; height: 16; radius: 8; color: "transparent"; border.width: 2; border.color: "white" }
        MouseArea { anchors.fill: parent; enabled: picker.colorSource!==null; function apply(mouse) { picker.colorSource.setHsv(picker.hue,Math.max(0,Math.min(1,mouse.x/width)),1-Math.max(0,Math.min(1,mouse.y/height))) } onPressed: mouse=>apply(mouse); onPositionChanged: mouse=>{ if(pressed) apply(mouse) } }
    }
    Rectangle {
        x: parent.width-24; width: 24; height: parent.height; radius: 8
        gradient: Gradient {
            GradientStop { position: 0; color: "#ff0000" }
            GradientStop { position: 0.17; color: "#ffff00" }
            GradientStop { position: 0.33; color: "#00ff00" }
            GradientStop { position: 0.5; color: "#00ffff" }
            GradientStop { position: 0.67; color: "#0000ff" }
            GradientStop { position: 0.83; color: "#ff00ff" }
            GradientStop { position: 1; color: "#ff0000" }
        }
        MouseArea { anchors.fill: parent; anchors.leftMargin: -12; enabled: picker.colorSource!==null; function apply(mouse) { let hue=Math.max(0,Math.min(1,mouse.y/height));picker.colorSource.setHsv(hue,picker.currentColor.hsvSaturation,picker.currentColor.hsvValue) } onPressed: mouse=>apply(mouse); onPositionChanged: mouse=>{ if(pressed) apply(mouse) } }
    }
}
