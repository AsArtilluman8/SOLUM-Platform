import QtQuick
import QtQuick.Shapes

// Native vector face. Fixed logical corner cuts / fine edge, not stretched bitmap chrome.
Shape {
    id: face
    property bool primary: false
    property bool pressed: false
    property bool highlighted: false
    property bool focused: false
    antialiasing: true
    ShapePath {
        strokeWidth: face.focused ? 1.2 : .65
        strokeColor: face.focused ? "#d8edf2" : face.primary ? "#5a96a2" : "#385462"
        fillGradient: LinearGradient {
            x1: 0; y1: 0; x2: 0; y2: face.height
            GradientStop { position: 0; color: face.primary ? (face.pressed ? "#163b4a" : face.highlighted ? "#245568" : "#204b5c") : "#142c3b" }
            GradientStop { position: .46; color: face.primary ? (face.pressed ? "#102c39" : "#123b4c") : "#0c2230" }
            GradientStop { position: 1; color: face.primary ? "#0d2534" : "#0b1d29" }
        }
        startX: .5; startY: .5
        PathLine { x: face.width-7; y: .5 }
        PathLine { x: face.width-.5; y: 7 }
        PathLine { x: face.width-.5; y: face.height-.5 }
        PathLine { x: 7; y: face.height-.5 }
        PathLine { x: .5; y: face.height-7 }
        PathLine { x: .5; y: .5 }
    }
    Rectangle {
        x: 9; y: .2; width: parent.width-24; height: .8; visible: face.primary
        gradient: Gradient { orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#126472" }
            GradientStop { position: .35; color: "#94d9df" }
            GradientStop { position: 1; color: "#184453" }
        }
    }
}
