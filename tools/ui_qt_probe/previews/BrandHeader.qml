import QtQuick
import ".."

Item {
    id: header
    required property QtObject theme
    property url logoSource
    height: 112
    LauncherArt { anchors.fill:parent; section:"header"; opacity:.74 }
    Rectangle { anchors.fill:parent;gradient:Gradient{GradientStop{position:0;color:"#20061a29"}GradientStop{position:.5;color:"#80061a29"}GradientStop{position:1;color:"#ff061724"}} }
    Image { x: 21; y: 25; width: 28; height: 35; source: header.logoSource; sourceClipRect: Qt.rect(550,170,440,510); fillMode: Image.PreserveAspectFit }
    Image { x: 60; y: 32; width: 132; height: 24; source: header.logoSource; sourceClipRect: Qt.rect(110,680,1320,210); fillMode: Image.PreserveAspectFit }
}
