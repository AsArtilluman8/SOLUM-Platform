import QtQuick
import QtQuick.Controls

// Reusable presentation only. Parent dispatches real registry/filesystem operations.
AbstractButton {
    id: tile
    required property QtObject theme
    property string label: ""
    property string typeLabel: ""
    property string iconName: "stack"
    property color typeColor: "#7fbdc8"
    property color folderColor: "#247581"
    property bool folder: false
    property bool hasContents: false
    property bool folderOpen: false
    readonly property string folderStyle: theme.folderStyle || "framed"
    readonly property string folderIconName: (folderStyle==="faceted"?"folder-faceted-":folderStyle==="layered"?"folder-layered-":"folder-premium-")+(folderOpen?"open":hasContents?"contents":"empty")
    property bool selected: false
    property url previewUrl: ""
    property bool safe: true
    signal activated()
    signal contextRequested()
    implicitWidth: 108
    implicitHeight: 122
    Accessible.name: label + (typeLabel ? ", " + typeLabel : "")
    Accessible.role: Accessible.Button
    onClicked: activated()
    onPressAndHold: contextRequested()
    background: Rectangle {
        color: tile.down ? tile.theme.selection : tile.theme.field
        radius: tile.theme.radius
        border.width: tile.selected || tile.activeFocus ? 1.5 : 1
        border.color: tile.selected || tile.activeFocus ? tile.theme.accent : tile.theme.line
        opacity: tile.safe ? 1 : .5
    }
    contentItem: Item {
        Image {
            id: thumbnail
            x: 8; y: 7; width: parent.width-16; height: 60
            source: tile.visible ? tile.previewUrl : ""
            sourceSize: Qt.size(144, 96)
            asynchronous: true
            fillMode: Image.PreserveAspectFit
            visible: status===Image.Ready
        }
        SolumIcon {
            theme: tile.theme; name: tile.folder ? tile.folderIconName : tile.iconName
            x: (parent.width-width)/2; y: tile.folder ? 17 : 16
            width: tile.folder ? 68 : 38; height: tile.folder ? 54 : 38
            sourceSize: Qt.size(192,168)
            ink: tile.folder ? tile.folderColor : tile.typeColor
            visible: !thumbnail.visible
        }
        Text {
            x: 7; y: 69; width: parent.width-14; height: 30
            text: tile.label; textFormat: Text.PlainText
            color: tile.theme.text; font.pixelSize: Math.max(12,tile.theme.fontSize-1)
            wrapMode: Text.WrapAnywhere; maximumLineCount: 2; elide: Text.ElideRight
        }
        Rectangle {
            x: 7; y: 103; height: 15; width: Math.min(parent.width-14,badge.implicitWidth+8)
            radius: 3; color: tile.theme.surface; border.color: tile.folder ? tile.theme.line : tile.typeColor
            Text { id: badge; x: 4; anchors.verticalCenter: parent.verticalCenter; width: parent.width-8
                text: tile.typeLabel; textFormat: Text.PlainText; elide: Text.ElideRight
                font.pixelSize: 10; color: tile.folder ? tile.theme.muted : tile.typeColor }
        }
        SolumButton {
            objectName: tile.objectName+":options"
            anchors.top: parent.top; anchors.right: parent.right
            width: 44; height: 44; theme: tile.theme
            iconOnly: true; iconName: "dots-three"; text: "Действия с «"+tile.label+"»"
            onClicked: tile.contextRequested()
        }
    }
}
