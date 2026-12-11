import QtQuick

// Decorative artwork only; all controls/labels are real Qt, not baked screenshots.
// These concept thumbnails are fixtures, replaced by real project previews on integration.
Image {
    property string section: "header"
    source: visible ? "../assets/brand/launcher-concept-art.png" : ""
    sourceSize: Qt.size(1254,1254)
    sourceClipRect: section==="header" ? Qt.rect(318,97,294,138)
        : section==="cover2" ? Qt.rect(50,672,189,151)
        : section==="cover3" ? Qt.rect(50,852,189,150)
        : Qt.rect(50,491,189,152)
    fillMode: Image.PreserveAspectCrop
    smooth: true
}
