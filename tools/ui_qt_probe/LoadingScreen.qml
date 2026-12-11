import QtQuick

// Presentation only: the loader, not this component, owns progress and row states.
Item {
    id: loading
    property url logoSource: Qt.resolvedUrl("assets/brand/solum-lockup-teal.png")
    property bool showPoster: true
    required property QtObject theme
    property var rows: []
    property string heading: "Загрузка ресурсов"
    property real progress: -1
    property real spinnerAngle: 0
    readonly property bool wide: width > height
    property color accent: "#61c9cd"
    Image { anchors.fill: parent; source: loading.visible && loading.showPoster ? Qt.resolvedUrl("assets/brand/project-alpine-concept.png") : ""; fillMode: Image.PreserveAspectCrop; visible: loading.showPoster; asynchronous: true }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "#5006141d" }
            GradientStop { position: .36; color: "#1c06141d" }
            GradientStop { position: .64; color: "#9c06141d" }
            GradientStop { position: 1; color: "#f2061018" }
        }
    }
    Image {
        x: loading.wide ? parent.width*.09 : (parent.width-width)/2
        y: loading.wide ? parent.height*.20 : parent.height*.22
        width: loading.wide ? parent.width*.32 : parent.width*.72
        height: width*2/3
        source: loading.visible ? loading.logoSource : ""; sourceSize: Qt.size(1200,800)
        fillMode: Image.PreserveAspectFit; smooth: true
    }
    Column {
        id: progressGroup
        x: loading.wide ? parent.width*.52 : 35
        y: loading.wide ? parent.height*.26 : parent.height*.64
        width: loading.wide ? parent.width*.40 : parent.width-70
        spacing: 0
        Item {
            width: parent.width; height: 29
            Text { width: parent.width-48; elide: Text.ElideRight; text: loading.progress>=1 ? "Всё готово" : loading.heading; color: "#c3dadd"; font.pixelSize: 12; font.weight: Font.Medium }
            Text { anchors.right: parent.right; text: loading.progress < 0 ? "" : Math.round(loading.progress*100)+"%"; color: loading.accent; font.pixelSize: 12 }
            Rectangle { y: 23; width: parent.width; height: 3; radius: 1.5; color: "#0b232c"; border.width: .5; border.color: "#37525b" }
            Rectangle {
                y: 23; width: parent.width*Math.max(0, Math.min(1,loading.progress)); height: 3; radius: 1.5
                gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#298d9d" } GradientStop { position: 1; color: "#8ae4df" } }
                Rectangle { anchors.right: parent.right; width: 2; height: 3; radius: 1; color: "#c4fffb"; visible: parent.width>2 }
            }
            Item {
                y: 23; width: parent.width; height: 3; clip: true; visible: loading.progress<0
                Rectangle {
                    width: parent.width*.28; height: 3; radius: 1.5
                    x: (parent.width+width)*((loading.spinnerAngle%360)/360)-width
                    gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#00298d9d" } GradientStop { position: .6; color: "#8ae4df" } GradientStop { position: 1; color: "#00298d9d" } }
                }
            }
        }
        Repeater {
            model: loading.rows
            delegate: Item {
                required property var modelData
                width: progressGroup.width; height: 28
                opacity: modelData.opacity === undefined ? 1 : modelData.opacity
                SolumIcon {
                    theme: loading.theme
                    name: modelData.state==="done" ? "status-complete" : modelData.state==="active" ? "status-loading" : "status-pending"
                    ink: modelData.state==="pending" ? "#3d5963" : loading.accent
                    x: 1; y: 7; width: 14; height: 14; sourceSize: Qt.size(112,112)
                    rotation: modelData.state==="active" ? loading.spinnerAngle : 0
                }
                Text { x: 25; y: 7; width: parent.width-63; text: modelData.title; textFormat: Text.PlainText; color: modelData.state==="active" ? "#e1eef0" : "#91abb3"; font.pixelSize: 11; elide: Text.ElideRight }
                Text { anchors.right: parent.right; y: 8; text: modelData.state==="done" ? "Готово" : ""; color: "#5b939b"; font.pixelSize: 9 }
                Rectangle { x: 25; y: 27; width: parent.width-25; height: .5; color: "#28434c"; opacity: .5 }
            }
        }
    }
    Text { anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 23; text: "SOLUM ENGINE"; color: "#527681"; font.pixelSize: 8; font.letterSpacing: 1.8 }
}
