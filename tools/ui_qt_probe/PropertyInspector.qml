import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: inspector
    required property QtObject theme
    required property var schema
    required property var values
    property string errorProperty: ""
    property string errorMessage: ""
    property bool deferNumberGesture: false
    signal commit(string propertyId,var nextValue)
    function rowFor(propertyId) {
        for(let i=0;i<rows.count;i++) if(rows.itemAt(i).descriptor.id===propertyId)return rows.itemAt(i)
        return null
    }
    spacing: theme.spacing
    Repeater {
        id: rows
        model: inspector.schema
        PropertyRow {
            required property var modelData
            Layout.fillWidth: true
            theme: inspector.theme; descriptor: modelData; value: inspector.values[modelData.id]
            deferNumberGesture: inspector.deferNumberGesture
            errorMessage: inspector.errorProperty===modelData.id ? inspector.errorMessage : ""
            onCommit: nextValue=>inspector.commit(modelData.id,nextValue)
        }
    }
}
