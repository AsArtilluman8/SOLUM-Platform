import QtQuick
import QtQuick.Layouts

Item {
    id: empty
    required property QtObject theme
    property string title: ""
    property string description: ""
    property string actionText: ""
    property string iconName: "folder-open"
    signal action()
    Flickable { anchors.fill: parent;clip: true;contentWidth: width;contentHeight: Math.max(height,emptyContent.implicitHeight+16);boundsBehavior: Flickable.StopAtBounds
    ColumnLayout { id: emptyContent; x:(parent.width-width)/2;y:Math.max(8,(parent.height-implicitHeight)/2);width: Math.max(0,Math.min(280,parent.width-24));spacing: 10
        SolumIcon { theme: empty.theme;name: empty.iconName;Layout.alignment: Qt.AlignHCenter;width: 28;height: 28;opacity: .65 }
        Text { Layout.fillWidth: true;text: empty.title;color: empty.theme.text;font.pixelSize: 13;font.weight: Font.DemiBold;horizontalAlignment: Text.AlignHCenter;wrapMode: Text.WordWrap }
        Text { visible: text!=="";Layout.fillWidth: true;text: empty.description;color: empty.theme.muted;font.pixelSize: 12;horizontalAlignment: Text.AlignHCenter;wrapMode: Text.WordWrap }
        SolumButton { visible: empty.actionText!=="";Layout.alignment: Qt.AlignHCenter;theme: empty.theme;text: empty.actionText;onClicked: empty.action() }
    }
    }
}
