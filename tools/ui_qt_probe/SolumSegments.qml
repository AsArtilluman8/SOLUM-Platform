import QtQuick
import QtQuick.Layouts

Rectangle {
    id: segments
    required property QtObject theme
    property var entries: []
    property string selectedId: ""
    signal selected(string id)
    implicitHeight: theme.target+4
    implicitWidth: options.implicitWidth+4
    radius: theme.radius+2;color: theme.field
    RowLayout { id: options;anchors.fill: parent;anchors.margins: 2;spacing: 2
        Repeater { model: segments.entries
            SolumButton { required property var modelData;Layout.fillWidth: true;theme: segments.theme;variant: "tab";text: modelData.label;selected: segments.selectedId===modelData.id;onClicked: segments.selected(modelData.id) }
        }
    }
}
