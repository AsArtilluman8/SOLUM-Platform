import QtQuick
import QtQuick.Controls

Popup {
    id: toast
    required property QtObject theme
    property string message: ""
    parent: theme.popupParent||Overlay.overlay;scale: theme.popupScale;transformOrigin: Popup.TopLeft
    modal: false;focus: false;padding: 12
    width: Math.min(340,parent?parent.width-24:340)
    x: parent?(parent.width-width)/2:0;y: parent?Math.max(12,parent.height-height-60):0
    closePolicy: Popup.NoAutoClose
    function show(text){message=text;open();dismiss.restart()}
    background: Rectangle { color: toast.theme.raised;border.color: toast.theme.line;radius: 8 }
    contentItem: Text { text: toast.message;color: toast.theme.text;font.pixelSize: 12;wrapMode: Text.WordWrap }
    Timer { id: dismiss;interval: 3500;onTriggered: toast.close() }
}
