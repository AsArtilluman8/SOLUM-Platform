import QtQuick
import QtQuick.Controls

// Input/IME/resize host witness, not the approved Editor design or a fake scene.
Rectangle {
    color: "#151a1f"
    property string typedText: ""
    property int editCount: 0
    signal textCommitted(string value)
    Column {
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
        anchors.margins: 16; spacing: 12
        Text { text: "SOLUM"; color: "#e9edf1"; font.pixelSize: 16 }
        TextField {
            width: parent.width; placeholderText: "Имя / Name"; selectByMouse: true
            onEditingFinished: { typedText=text; editCount++; textCommitted(text) }
        }
    }
}
