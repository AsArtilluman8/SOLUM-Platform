import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Disposable view over canonical ContentBrowser rows, not an asset/folder owner.
RowLayout {
    id: gridPanel
    required property QtObject theme
    required property QtObject assetOwner
    property bool navigationVisible: false
    property bool rootExpanded: true
    signal activated()
    spacing: 6
    function typeLabel(type) {
        return ({MODEL:"Модели",IBL:"Освещение",MATERIAL:"Материалы",TEXTURE:"Текстуры",ANIMATION:"Анимации",VFX:"VFX",SCENE:"Сцены",OTHER:"Прочее"})[type] || type
    }
    function badge(type) {
        // MI requires an actual instance descriptor; never infer it from a name.
        return ({MODEL:"3D",IBL:"IBL",MATERIAL:"M",TEXTURE:"T",ANIMATION:"AN",VFX:"FX",SCENE:"SC",OTHER:"…"})[type] || "?"
    }
    Rectangle {
        visible: gridPanel.navigationVisible
        Layout.preferredWidth: 132; Layout.fillHeight: true
        color: gridPanel.theme.field; border.color: gridPanel.theme.line; radius: gridPanel.theme.radius
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 4; spacing: 2
            RowLayout {
                Layout.fillWidth: true
                Text { text: "Категории"; Layout.fillWidth: true; color: gridPanel.theme.muted; font.pixelSize: gridPanel.theme.fontSize-1 }
                SolumButton { objectName: "registryTreeHide"; theme: gridPanel.theme; text: "Скрыть категории"; iconName: "caret-right"; iconRotation: 180; iconOnly: true; onClicked: gridPanel.navigationVisible=false }
            }
            SolumButton {
                objectName: "registryRootExpand"; theme: gridPanel.theme
                text: "Content"; iconName: "caret-right"; iconRotation: gridPanel.rootExpanded?90:0
                Layout.fillWidth: true; variant: "tab"; onClicked: gridPanel.rootExpanded=!gridPanel.rootExpanded
            }
            ScrollView {
                visible: gridPanel.rootExpanded; Layout.fillWidth: true; Layout.fillHeight: true
                contentWidth: availableWidth; clip: true; ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                ColumnLayout {
                    width: parent.width; spacing: 2
                    SolumButton { objectName: "registryFolder:/All"; theme: gridPanel.theme; text: "Все ассеты"; variant: "tab"; Layout.fillWidth: true; selected: gridPanel.assetOwner.folderFilter==="/All"; onClicked: gridPanel.assetOwner.setFolderFilter("/All") }
                    Repeater {
                        model: gridPanel.assetOwner.folders
                        SolumButton {
                            required property var modelData
                            objectName: "registryFolder:"+modelData.folder; theme: gridPanel.theme
                            text: gridPanel.typeLabel(modelData.type); variant: "tab"; Layout.fillWidth: true
                            selected: gridPanel.assetOwner.folderFilter===modelData.folder
                            onClicked: gridPanel.assetOwner.setFolderFilter(modelData.folder)
                        }
                    }
                }
            }
            Text { Layout.fillWidth: true; text: "По типу ресурса\nНе папки на диске"; wrapMode: Text.WordWrap; color: gridPanel.theme.muted; font.pixelSize: gridPanel.theme.fontSize-2 }
        }
    }
    ColumnLayout {
        Layout.fillWidth: true; Layout.fillHeight: true; spacing: 4
        RowLayout {
            Layout.fillWidth: true
            SolumButton { objectName: "registryTreeToggle"; visible: !gridPanel.navigationVisible; theme: gridPanel.theme; text: "Показать категории"; iconName: "folder-open"; iconOnly: true; onClicked: gridPanel.navigationVisible=true }
            Text { Layout.fillWidth: true; text: "Content"+(gridPanel.assetOwner.folderFilter==="/All"?"":"  /  "+gridPanel.assetOwner.folderFilter.substring(1)); color: gridPanel.theme.muted; elide: Text.ElideMiddle; font.pixelSize: gridPanel.theme.fontSize-1 }
        }
        GridView {
            id: registered; objectName: "registryList"
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 64
            readonly property int columns: Math.max(1,Math.floor(width/96))
            cellWidth: width/columns; cellHeight: 116
            model: gridPanel.assetOwner.items; clip: true
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            delegate: Item {
                id: tile
                required property var modelData
                width: registered.cellWidth; height: registered.cellHeight
                Rectangle {
                    anchors.fill: parent; anchors.margins: 3; radius: gridPanel.theme.radius
                    color: gridPanel.assetOwner.selectedAssetId===tile.modelData.assetId?gridPanel.theme.selection:hover.containsMouse?gridPanel.theme.raised:"transparent"
                    border.color: tile.activeFocus?gridPanel.theme.accent:gridPanel.assetOwner.selectedAssetId===tile.modelData.assetId?gridPanel.theme.line:"transparent"
                    Rectangle {
                        id: preview; anchors.left: parent.left; anchors.right: parent.right; anchors.margins: 5; y: 5; height: 70
                        color: gridPanel.theme.field; radius: gridPanel.theme.radius
                        Image {
                            id: thumbnail; objectName: "registryPreview:"+tile.modelData.assetId
                            anchors.fill: parent; anchors.margins: 2
                            source: tile.modelData.previewUrl || ""; sourceSize: Qt.size(128,128)
                            fillMode: Image.PreserveAspectFit; asynchronous: true
                        }
                        SolumIcon {
                            visible: thumbnail.status!==Image.Ready
                            anchors.centerIn: parent; theme: gridPanel.theme
                            name: tile.modelData.type==="MODEL"?"cube":tile.modelData.type==="MATERIAL"?"circle-half":tile.modelData.type==="ANIMATION"?"play":tile.modelData.type==="TEXTURE"?"palette":"stack"
                            width: 24; height: 24
                        }
                        Rectangle {
                            anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.margins: 3
                            width: badgeText.implicitWidth+8; height: 19; radius: 2; color: gridPanel.theme.bg; border.color: gridPanel.theme.line
                            Text { id: badgeText; objectName: "registryBadge:"+tile.modelData.assetId; anchors.centerIn: parent; text: gridPanel.badge(tile.modelData.type); color: gridPanel.theme.text; font.pixelSize: 11; font.weight: Font.DemiBold }
                        }
                        Rectangle { visible: tile.modelData.validation!=="VALID"; anchors.right: parent.right; anchors.top: parent.top; width: 18; height: 18; color: "#8a3946"; radius: 2; Text { anchors.centerIn: parent; text: "!"; color: "white"; font.pixelSize: 12 } }
                    }
                    Text {
                        anchors.top: preview.bottom; anchors.topMargin: 4; anchors.left: parent.left; anchors.right: parent.right; anchors.margins: 4
                        text: tile.modelData.name; color: gridPanel.theme.text; font.pixelSize: gridPanel.theme.fontSize-1
                        horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
                    }
                }
                Accessible.role: Accessible.Button; Accessible.name: tile.modelData.name+", "+gridPanel.typeLabel(tile.modelData.type)
                Keys.onReturnPressed: { if(gridPanel.assetOwner.selectAsset(tile.modelData.assetId))gridPanel.activated() }
                MouseArea {
                    id: hover; objectName: "registryRow:"+tile.modelData.assetId
                    anchors.fill: parent; hoverEnabled: true
                    onClicked: { tile.forceActiveFocus();if(gridPanel.assetOwner.selectAsset(tile.modelData.assetId))gridPanel.activated() }
                }
            }
            Column {
                visible: registered.count===0; anchors.centerIn: parent; width: parent.width; spacing: 8
                Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; text: gridPanel.assetOwner.busy?"Чтение реестра…":"Нет совпадений\nИзмените категорию или фильтры"; color: gridPanel.theme.muted; font.pixelSize: gridPanel.theme.fontSize }
                SolumButton { objectName: "registryClear"; anchors.horizontalCenter: parent.horizontalCenter; theme: gridPanel.theme; text: "Сбросить фильтры"; onClicked: gridPanel.assetOwner.clearFilters() }
            }
        }
    }
}
