import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: settings
    required property QtObject theme
    property var preferences: typeof uiPrefs!=="undefined" ? uiPrefs : null
    property bool advanced: false
    spacing: theme.spacing
    Repeater {
        model: settings.preferences ? settings.preferences.schema : []
        PropertyRow {
            required property var modelData
            visible: modelData.advanced===settings.advanced
            Layout.fillWidth: true
            theme: settings.theme
            descriptor: modelData
            value: settings.preferences.values[modelData.id]
            controlPrefix: "preference:"
            commitValue: nextValue=>settings.preferences.setValue(modelData.id,nextValue)
            validationMessage: settings.preferences.message
        }
    }
}
