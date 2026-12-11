import QtQuick
import QtQuick.Layouts

RowLayout {
    id: header
    required property QtObject theme
    required property QtObject windowState
    required property string title
    property string subtitle: ""
    property string iconName: "sliders-horizontal"
    signal optionsRequested(var anchor)
    spacing: 6
    SolumIcon {
        visible: !header.windowState.collapsed || header.windowState.effectiveDock==="bottom"
        theme: header.theme; name: header.iconName; accented: true
        Layout.preferredWidth: header.theme.iconSize; Layout.preferredHeight: header.theme.iconSize
    }
    Item {
        id: titleArea
        objectName: "panelTitleGrab"
        visible: !header.windowState.collapsed || header.windowState.effectiveDock==="bottom"
        Layout.fillWidth: true; clip: true
        implicitHeight: titleLabels.implicitHeight
        Column {
        id: titleLabels
        width: parent.width
        Text { width: parent.width; elide: Text.ElideRight; text: header.title; color: header.theme.text; font.pixelSize: header.theme.fontSize; font.weight: Math.min(600,header.theme.fontWeight+100) }
        Text { visible: header.subtitle!==""; width: parent.width; elide: Text.ElideRight; text: header.subtitle; color: header.theme.muted; font.pixelSize: Math.max(11,header.theme.fontSize-2) }
        }
        MouseArea {
            anchors.fill: parent; preventStealing: true
            property real startX: 0
            property real startY: 0
            property string orientation: ""
            onPressed: mouse=> {
                let p=mapToItem(null,mouse.x,mouse.y)
                startX=p.x;startY=p.y;orientation=header.windowState.orientation
                header.forceActiveFocus()
            }
            onReleased: mouse=> {
                let p=mapToItem(null,mouse.x,mouse.y)
                if(orientation===header.windowState.orientation && Math.hypot(p.x-startX,p.y-startY)>24) header.windowState.dockAt(p.x,p.y)
            }
        }
    }
    SolumButton { objectName: "windowOptions"; visible: !header.windowState.collapsed; theme: header.theme; text: "Размещение и вид панели"; iconName: "gear-six"; iconOnly: true; onClicked: header.optionsRequested(this) }
    SolumButton {
        objectName: "collapsePanel"; theme: header.theme
        text: header.windowState.collapsed ? "Развернуть" : "Свернуть"
        iconName: "caret-right"; iconOnly: true
        iconRotation: header.windowState.effectiveDock==="bottom" ? (header.windowState.collapsed ? -90 : 90) : header.windowState.effectiveDock==="left" ? (header.windowState.collapsed ? 0 : 180) : (header.windowState.collapsed ? 180 : 0)
        onClicked: header.windowState.setValue("collapsed",!header.windowState.collapsed)
    }
}
