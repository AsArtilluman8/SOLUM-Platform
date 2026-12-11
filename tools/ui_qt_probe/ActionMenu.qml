import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Presentation only: action IDs dispatch to the same existing owner methods.
Menu {
    id: actionPopup
    required property QtObject theme
    property string controlPrefix: "actionMenu"
    property var entries: []
    objectName: controlPrefix
    signal actionTriggered(string actionId)
    parent: theme.popupParent || Overlay.overlay
    scale: theme.popupScale
    transformOrigin: Popup.TopLeft
    width: Math.min(320,parent ? parent.width-24 : 320)
    height: Math.min(implicitHeight,parent ? parent.height-24 : implicitHeight)
    padding: 5; modal: true; focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    // Menus dismiss immediately: no invisible exiting modal layer may eat
    // the next action on a compact workspace. Motion belongs to content, not capture.
    enter: Transition {}
    exit: Transition {}
    function openAt(anchor) {
        openAtPoint(anchor,0,anchor.height)
    }
    function openAtPoint(anchor,px,py) {
        let p=anchor.mapToItem(parent,px,py)
        x=Math.max(12,Math.min(p.x,parent.width-width-12))
        y=Math.max(12,Math.min(p.y,parent.height-entries.length*(theme.target+8)-padding*2-12))
        open()
    }
    background: Rectangle { color: actionPopup.theme.surface; radius: actionPopup.theme.radius+3; border.color: actionPopup.theme.line }
    Instantiator {
        model: actionPopup.entries
        delegate: MenuItem {
            required property var modelData
            objectName: actionPopup.controlPrefix+":"+modelData.id
            implicitHeight: actionPopup.theme.target+8+(modelData.reason ? reasonText.implicitHeight+4 : 0)
            enabled: modelData.enabled!==false
            text: modelData.label
            contentItem: RowLayout {
                spacing: 10
                SolumIcon { theme: actionPopup.theme; name: modelData.icon || "stack"; Layout.preferredWidth: actionPopup.theme.iconSize; Layout.preferredHeight: actionPopup.theme.iconSize; opacity: parent.parent.enabled?1:0.4 }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 3
                    Text { text: modelData.label; Layout.fillWidth: true; color: modelData.enabled===false?actionPopup.theme.muted:modelData.destructive?"#e78b9b":actionPopup.theme.text; font.pixelSize: actionPopup.theme.fontSize }
                    Text { id: reasonText; visible: !!modelData.reason; text: modelData.reason || ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: actionPopup.theme.muted; font.pixelSize: Math.max(11,actionPopup.theme.fontSize-2) }
                }
            }
            background: Rectangle { color: parent.highlighted?actionPopup.theme.selection:"transparent"; radius: actionPopup.theme.radius }
            onTriggered: {
                // An action may rebuild entries (e.g. Pin -> Unpin). Close before
                // dispatch so destroying this delegate cannot strand modal capture.
                let actionId=String(modelData.id)
                actionPopup.close()
                Qt.callLater(function(){actionPopup.actionTriggered(actionId)})
            }
        }
        onObjectAdded: (index,object)=>actionPopup.insertItem(index,object)
        onObjectRemoved: (index,object)=>actionPopup.removeItem(object)
    }
}
