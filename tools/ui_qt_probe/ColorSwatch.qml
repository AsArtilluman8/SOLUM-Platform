import QtQuick

Item {
    id: swatch
    required property QtObject theme
    required property color sampleColor
    Checkerboard { anchors.fill: parent; anchors.margins: 1; cornerRadius: swatch.theme.radius }
    Rectangle { anchors.fill: parent; color: swatch.sampleColor; radius: swatch.theme.radius; border.color: swatch.theme.line; border.width: swatch.theme.borderWidth }
}
