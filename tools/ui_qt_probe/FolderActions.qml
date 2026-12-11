import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: actions
    required property QtObject theme
    required property QtObject fileSource
    property string targetPath: ""
    property string targetName: ""
    property string chosenColor: "#247581"
    property bool creating: false
    property string targetScope: ""
    readonly property bool active: editor.visible||confirm.visible
    function openCreate() {
        targetScope=fileSource.scope||"";creating=true;targetPath="";targetName="";name.text="";chosenColor="#247581";editor.open();name.forceActiveFocus()
    }
    function openFolder(path,title,color) {
        targetScope=fileSource.scope||"";creating=false;targetPath=path;targetName=title;name.text=title;chosenColor=color;editor.open()
    }
    function openDelete(path,title) {targetScope=fileSource.scope||"";targetPath=path;targetName=title;confirm.open()}
    function sameScope(){return targetScope===(fileSource.scope||"")}
    function closeScope(){editor.close();confirm.close();targetPath="";targetName="";targetScope=""}
    Connections {target:actions.fileSource;ignoreUnknownSignals:true;function onScopeChanged(){actions.closeScope()}}
    function save() {
        if(!sameScope()){closeScope();return}
        let ok=creating?fileSource.createFolder(name.text):fileSource.updateFolder(targetPath,name.text,chosenColor)
        if(ok)editor.close()
    }
    SolumDialog {
        id: editor; objectName: "folderEditor"
        theme: actions.theme
        preferredWidth: 360
        modal: true; focus: true; padding: 16
        closePolicy: Popup.CloseOnEscape
        background: Rectangle { color: actions.theme.surface; radius: actions.theme.radius+4; border.color: actions.theme.line }
        header: Text {
            text: actions.creating?"Новая папка":"Настройки папки"; padding: 16; bottomPadding: 0
            color: actions.theme.text; font.pixelSize: actions.theme.fontSize+3; font.weight: Font.DemiBold
        }
        contentItem: ScrollView {
          contentWidth: availableWidth; implicitHeight: folderForm.implicitHeight; clip: true
          ColumnLayout {
            id: folderForm; width: parent.width; spacing: 12
            Text { text: "Название"; color: actions.theme.muted; font.pixelSize: actions.theme.fontSize }
            ValueField { id: name; objectName: "folderName"; theme: actions.theme; Layout.fillWidth: true; horizontalAlignment: Text.AlignLeft; maximumLength: 64; placeholderText: "Например, Материалы"; onAccepted: actions.save() }
            Text { visible: !actions.creating; text: "Цвет папки"; color: actions.theme.muted; font.pixelSize: actions.theme.fontSize }
            RowLayout {
                visible: !actions.creating; Layout.fillWidth: true; spacing: 4
                Repeater {
                    model: ["#247581","#3b6c9d","#775991","#a68148","#9d5c77","#4b7c68"]
                    AbstractButton {
                        required property string modelData
                        objectName: "folderColor:"+modelData
                        Layout.fillWidth: true; implicitHeight: actions.theme.target
                        Accessible.name: "Цвет папки "+modelData
                        background: Rectangle {
                            radius: actions.theme.radius; color: parent.down?actions.theme.selection:actions.theme.field
                            border.width: actions.chosenColor===parent.modelData?2:1
                            border.color: actions.chosenColor===parent.modelData?parent.modelData:actions.theme.line
                            Rectangle { anchors.centerIn: parent; width: 18; height: 18; radius: 5; color: parent.parent.modelData }
                        }
                        onClicked: actions.chosenColor=modelData
                    }
                }
            }
            Text { visible: actions.fileSource.state!=="READY" && actions.fileSource.state!=="EMPTY"; Layout.fillWidth: true; text: actions.fileSource.message; color: actions.theme.muted; wrapMode: Text.WordWrap; font.pixelSize: actions.theme.fontSize-1 }
            ValueField {
                id: hex; objectName: "folderColorHex"; visible: !actions.creating
                Layout.fillWidth: true; theme: actions.theme; maximumLength: 7; horizontalAlignment: Text.AlignLeft
                placeholderText: "Цвет #RRGGBB"
                Binding { target: hex; property: "text"; value: actions.chosenColor; when: !hex.activeFocus }
                onTextEdited: {if(/^#[0-9a-fA-F]{6}$/.test(text))actions.chosenColor=text.toLowerCase()}
            }
            RowLayout {
                Layout.fillWidth: true
                SolumButton { objectName: "folderDelete"; visible: !actions.creating; theme: actions.theme; text: "В корзину"; onClicked: {editor.close();confirm.open()} }
                Item { Layout.fillWidth: true }
                SolumButton { objectName: "folderCancel"; theme: actions.theme; text: "Отмена"; onClicked: editor.close() }
                SolumButton { objectName: "folderSave"; theme: actions.theme; text: actions.creating?"Создать":"Сохранить"; enabled: name.text.trim().length>0; selected: true; onClicked: actions.save() }
            }
        }
    }
    }
    SolumDialog {
        id: confirm; objectName: "folderDeleteConfirm"
        theme: actions.theme
        preferredWidth: 360
        modal: true; focus: true; padding: 16
        closePolicy: Popup.CloseOnEscape
        background: Rectangle { color: actions.theme.surface; radius: actions.theme.radius+4; border.color: actions.theme.line }
        contentItem: ColumnLayout {
            spacing: 16
            Text { Layout.fillWidth: true; text: "Убрать «"+actions.targetName+"» в корзину?"; color: actions.theme.text; wrapMode: Text.WordWrap; font.pixelSize: actions.theme.fontSize+2 }
            Text { Layout.fillWidth: true; text: "Вся папка с содержимым будет сохранена. Восстановить можно кнопкой «Вернуть папку». Ассеты из реестра не удаляются."; color: actions.theme.muted; wrapMode: Text.WordWrap; font.pixelSize: actions.theme.fontSize }
            RowLayout {
                Layout.fillWidth: true
                SolumButton { objectName: "folderKeep"; theme: actions.theme; text: "Оставить"; Layout.fillWidth: true; onClicked: confirm.close() }
                SolumButton { objectName: "folderTrashAccept"; theme: actions.theme; text: "В корзину"; Layout.fillWidth: true; onClicked: {if(!actions.sameScope()){actions.closeScope();return}if(actions.fileSource.trashFolder(actions.targetPath))confirm.close()} }
            }
        }
    }
}
