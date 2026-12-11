import QtQuick

Item {
    id: section
    required property QtObject theme
    property string title: ""
    property bool expanded: true
    property bool collapsible: true
    signal toggled()
    implicitHeight: 36
    Rectangle { anchors.fill: parent; color: section.theme.raised; opacity: .45 }
    SolumIcon { x: 8; anchors.verticalCenter: parent.verticalCenter; width: 14; height: 14; theme: section.theme; name: "caret-right"; rotation: section.expanded?90:0; visible: section.collapsible }
    Text { x: section.collapsible?30:12; anchors.verticalCenter: parent.verticalCenter; text: section.title; color: section.theme.text; font.pixelSize: section.theme.fontSize-1; font.weight: Font.DemiBold }
    MouseArea { anchors.fill: parent; enabled: section.collapsible; onClicked: {section.expanded=!section.expanded;section.toggled()} }
}
