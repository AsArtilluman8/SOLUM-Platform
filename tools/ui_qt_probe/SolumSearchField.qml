import QtQuick
// Namespaced to avoid Qt6.10+ Controls.SearchField's different public contract.
import QtQuick.Controls

ValueField {
    id: search
    horizontalAlignment: Text.AlignLeft
    leftPadding: 32
    rightPadding: text.length ? 30 : 9
    selectByMouse: true
    SolumIcon {
        theme: search.theme; name: "magnifying-glass"
        width: 16; height: 16; x: 9; anchors.verticalCenter: parent.verticalCenter
        opacity: .7
    }
    SolumButton {
        visible: search.text.length>0; theme: search.theme
        width: 28; height: parent.height; anchors.right: parent.right
        iconOnly: true; iconName: "plus"; iconRotation: 45; text: "Очистить поиск"
        onClicked: {search.clear();search.textEdited();search.forceActiveFocus()}
    }
}
