import QtQuick
import QtQuick.Controls

// Presentation scaffold only. Caller supplies a page of rows from the real data owner.
// No enum/struct/table codec, value storage, edits, save or undo is implemented here.
Item {
    id: panel
    required property QtObject theme
    property string kind: ""
    property var rows: [] // [{id, label, typeLabel, valueText}], already localized by owner.
    property string selectedRowId: ""
    readonly property bool supported: ["ENUM", "STRUCTURE", "DATA_TABLE"].indexOf(kind) >= 0
    readonly property int rowCount: list.count
    signal rowSelected(string rowId)

    function viewState() {
        return {selectedRowId: selectedRowId, scrollY: list.contentY}
    }
    function restoreView(state) {
        if (!state || typeof state.selectedRowId !== "string"
            || typeof state.scrollY !== "number" || !isFinite(state.scrollY)) return false
        selectedRowId = state.selectedRowId
        list.contentY = Math.max(list.originY, Math.min(state.scrollY,
            Math.max(list.originY, list.contentHeight-list.height)))
        return true
    }
    ListView {
        id: list
        objectName: "dataDocumentRows"
        anchors.fill: parent
        clip: true
        model: panel.supported ? panel.rows : []
        orientation: ListView.Vertical
        reuseItems: true
        cacheBuffer: 0
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        delegate: Rectangle {
            id: row
            required property var modelData
            readonly property string rowId: typeof modelData.id === "string" ? modelData.id : ""
            width: list.width
            height: Math.max(36, panel.theme.target)
            color: rowId !== "" && rowId === panel.selectedRowId ? panel.theme.selection : "transparent"
            Text {
                id: name
                anchors.left: parent.left; anchors.leftMargin: panel.theme.spacing
                anchors.verticalCenter: parent.verticalCenter
                width: Math.max(0, parent.width*.46-panel.theme.spacing*2)
                text: row.modelData.label || ""
                color: panel.theme.text
                font.pixelSize: panel.theme.fontSize; font.weight: panel.theme.fontWeight
                elide: Text.ElideRight
            }
            Text {
                anchors.left: parent.left; anchors.leftMargin: parent.width*.46
                anchors.right: parent.right; anchors.rightMargin: panel.theme.spacing
                anchors.verticalCenter: parent.verticalCenter
                text: [row.modelData.typeLabel || "", row.modelData.valueText || ""].filter(v=>v!=="").join("  ")
                color: panel.theme.muted
                font.pixelSize: panel.theme.fontSize
                elide: Text.ElideRight
            }
            Rectangle {
                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                height: 1; color: panel.theme.line; opacity: .4
            }
            TapHandler {
                enabled: row.rowId !== ""
                onTapped: { panel.selectedRowId=row.rowId; panel.rowSelected(row.rowId) }
            }
        }
    }
}
