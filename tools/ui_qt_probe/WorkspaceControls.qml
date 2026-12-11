import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: controls
    required property QtObject theme
    spacing: theme.spacing
    Text { text: workspace.orientation==="portrait" ? "Вертикальная раскладка" : "Горизонтальная раскладка"; color: theme.muted; font.pixelSize: theme.fontSize-2 }
    SolumButton { objectName: "closePanel"; theme: controls.theme; text: "Скрыть панель"; iconName: "eye"; Layout.fillWidth: true; onClicked: workspace.setValue("open",false) }
    PropertyInspector {
        theme: controls.theme; schema: workspace.schema; values: workspace.values; Layout.fillWidth: true
        onCommit: (propertyId,nextValue)=>workspace.setValue(propertyId,nextValue)
    }
    Text { text: "Порядок вкладок"; color: theme.text; font.pixelSize: theme.fontSize }
    Repeater {
        model: workspace.tabs
        RowLayout {
            required property var modelData
            required property int index
            id: orderRow
            Layout.fillWidth: true
            Text { text: orderRow.modelData.title; color: controls.theme.text; font.pixelSize: controls.theme.fontSize; Layout.fillWidth: true }
            SolumButton { objectName: "tabLeft:"+orderRow.modelData.panel; theme: controls.theme; text: "Влево"; iconName: "caret-right"; iconRotation: 180; iconOnly: true; enabled: orderRow.index>0; onClicked: workspace.moveTab(orderRow.index,orderRow.index-1) }
            SolumButton { objectName: "tabRight:"+orderRow.modelData.panel; theme: controls.theme; text: "Вправо"; iconName: "caret-right"; iconOnly: true; enabled: orderRow.index<2; onClicked: workspace.moveTab(orderRow.index,orderRow.index+1) }
        }
    }
}
