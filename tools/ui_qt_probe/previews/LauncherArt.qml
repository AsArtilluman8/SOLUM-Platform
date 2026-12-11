import QtQuick

// Decorative artwork only; all controls/labels are real Qt, not baked screenshots.
// These concept thumbnails are fixtures, replaced by real project previews on integration.
Image {
    property string section: "header"
    source: visible ? "../assets/brand/project-alpine-concept.png" : ""
    sourceSize: Qt.size(1254,1254)
    fillMode: Image.PreserveAspectCrop
    smooth: true
}
