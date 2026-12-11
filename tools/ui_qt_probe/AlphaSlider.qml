import QtQuick
import QtQuick.Controls

Slider {
    id: slider
    required property QtObject theme
    required property color sampleColor
    from: 0; to: 1
    implicitHeight: theme.target
    background: Item {
        x: slider.leftPadding
        y: slider.topPadding+slider.availableHeight/2-height/2
        width: slider.availableWidth; height: 20
        Checkerboard { anchors.fill: parent }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Qt.rgba(slider.sampleColor.r,slider.sampleColor.g,slider.sampleColor.b,0) }
                GradientStop { position: 1; color: Qt.rgba(slider.sampleColor.r,slider.sampleColor.g,slider.sampleColor.b,1) }
            }
            border.width: slider.theme.borderWidth
            border.color: slider.theme.line
        }
    }
    handle: Rectangle {
        x: slider.leftPadding+slider.visualPosition*(slider.availableWidth-width)
        y: slider.topPadding+slider.availableHeight/2-height/2
        width: 10; height: 30; radius: 4; color: "#182c35"
        border.color: "#e2edf0"; border.width: 2
    }
}
