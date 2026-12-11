import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: browser
    objectName: "filesBrowser"
    required property QtObject theme
    required property QtObject fileSource
    required property QtObject folderSource
    required property QtObject assetOwner
    property bool registryMode: false
    property bool workspaceMode: false
    readonly property bool compactHeight: height<460
    property bool showCompactFilters: false
    readonly property QtObject currentFiles: workspaceMode?folderSource:fileSource
    FolderActions { id: folderActions; theme: browser.theme; fileSource: browser.currentFiles }
    AssetJobs { id: jobsCenter; theme: browser.theme; assetOwner: browser.assetOwner }
    readonly property bool jobsOpen: jobsCenter.opened
    property var menuFolder: ({})
    function showFolderMenu(row,anchor) {
        menuFolder={path:row.path,name:row.name,color:row.folderColor}
        folderMenu.openAt(anchor)
    }
    ActionMenu {
        id: folderMenu; theme: browser.theme; controlPrefix: "folderMenu"
        entries: [{id:"folder.open",label:"Открыть папку",icon:"folder-open"},
            {id:"folder.rename",label:"Переименовать…",icon:"pencil-simple"},
            {id:"folder.color",label:"Сменить цвет…",icon:"palette"},
            {id:"folder.copyPath",label:"Скопировать путь",icon:"copy"},
            {id:"folder.trash",label:"Удалить папку…",icon:"trash",destructive:true}]
        onActionTriggered: actionId=> {
            if(actionId==="folder.open")browser.currentFiles.navigate(browser.menuFolder.path)
            else if(actionId==="folder.rename"||actionId==="folder.color")folderActions.openFolder(browser.menuFolder.path,browser.menuFolder.name,browser.menuFolder.color)
            else if(actionId==="folder.copyPath")browser.currentFiles.copyPath(browser.menuFolder.path)
            else if(actionId==="folder.trash")folderActions.openDelete(browser.menuFolder.path,browser.menuFolder.name)
        }
    }
    spacing: theme.spacing
    RowLayout {
        Layout.fillWidth: true
        SolumButton { theme: browser.theme; text: "Исходники"; variant: "tab"; selected: !browser.registryMode&&!browser.workspaceMode; Layout.fillWidth: true; onClicked: {browser.registryMode=false;browser.workspaceMode=false} }
        SolumButton { objectName: "foldersMode"; theme: browser.theme; text: "Мои папки"; variant: "tab"; selected: !browser.registryMode&&browser.workspaceMode; Layout.fillWidth: true; onClicked: {browser.registryMode=false;browser.workspaceMode=true} }
        SolumButton { objectName: "registryMode"; theme: browser.theme; text: "Библиотека"; variant: "tab"; selected: browser.registryMode; Layout.fillWidth: true; onClicked: {browser.registryMode=true;browser.assetOwner.refresh()} }
    }
    RowLayout {
        visible: !browser.registryMode
        Layout.fillWidth: true; spacing: 4
        SolumButton { objectName: "filesHome"; theme: browser.theme; text: browser.workspaceMode?"Мои файлы":"Ресурсы UI"; iconName: "folder-open"; iconOnly: browser.compactHeight; onClicked: browser.currentFiles.navigate("") }
        SolumButton { objectName: "filesUp"; theme: browser.theme; text: "Выше"; iconName: "caret-right"; iconRotation: -90; iconOnly: true; enabled: browser.currentFiles.folder!==""; onClicked: browser.currentFiles.up() }
        Text { text: browser.currentFiles.folder || "/"; Layout.fillWidth: true; elide: Text.ElideMiddle; color: browser.theme.muted; font.pixelSize: browser.theme.fontSize-1 }
        SolumButton { objectName: "filesRefresh"; theme: browser.theme; text: "Обновить"; iconName: "arrow-clockwise"; iconOnly: true; onClicked: browser.currentFiles.refresh() }
        SolumButton { visible: browser.workspaceMode&&browser.compactHeight; theme: browser.theme; text: "Новая папка"; iconName: "plus"; iconOnly: true; onClicked: folderActions.openCreate() }
        SolumButton { visible: browser.workspaceMode&&browser.compactHeight; theme: browser.theme; text: "Вернуть папку"; iconName: "arrow-u-up-left"; iconOnly: true; enabled: browser.currentFiles.canRestore; onClicked: browser.currentFiles.restoreLastFolder() }
    }
    RowLayout {
        visible: !browser.registryMode && browser.workspaceMode && !browser.compactHeight; Layout.fillWidth: true
        SolumButton { objectName: "folderCreate"; theme: browser.theme; text: "Новая папка"; iconName: "plus"; Layout.fillWidth: true; onClicked: folderActions.openCreate() }
        SolumButton { objectName: "folderRestore"; theme: browser.theme; text: "Вернуть папку"; iconName: "arrow-u-up-left"; enabled: browser.currentFiles.canRestore; onClicked: browser.currentFiles.restoreLastFolder() }
    }
    RowLayout {
        visible: !browser.registryMode; Layout.fillWidth: true
        ValueField {
        id: searchField
        objectName: "filesSearch"; theme: browser.theme; Layout.fillWidth: true
        placeholderText: "Найти в этой папке"; horizontalAlignment: Text.AlignLeft
        Binding { target: searchField; property: "text"; value: browser.currentFiles.query }
        onTextEdited: browser.currentFiles.setQuery(text)
        maximumLength: 128
        }
        SolumButton { visible: browser.compactHeight; theme: browser.theme; text: "Фильтры и сортировка"; iconName: "sliders-horizontal"; iconOnly: true; selected: browser.showCompactFilters; onClicked: browser.showCompactFilters=!browser.showCompactFilters }
    }
    RowLayout {
        visible: !browser.registryMode && (!browser.compactHeight || browser.showCompactFilters)
        Layout.fillWidth: true; spacing: 4
        Repeater {
            model: [{key:"all",label:"Все"},{key:"images",label:"Изображения"},{key:"models",label:"3D"}]
            SolumButton {
                required property var modelData
                objectName: "filesFilter:"+modelData.key
                theme: browser.theme; text: modelData.label; selected: browser.currentFiles.filter===modelData.key
                variant: "tab"; Layout.fillWidth: true
                onClicked: browser.currentFiles.setFilter(modelData.key)
            }
        }
        SolumButton {
            objectName: "filesSort"; theme: browser.theme; text: browser.currentFiles.sort==="name"?"Имя":browser.currentFiles.sort==="size"?"Размер":"Дата"
            onClicked: browser.currentFiles.setSort(browser.currentFiles.sort==="name"?"size":browser.currentFiles.sort==="size"?"recent":"name")
        }
    }
    GridView {
        id: listing
        visible: !browser.registryMode
        objectName: "filesList"
        Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 64
        clip: true; model: browser.currentFiles.rows
        readonly property int columns: Math.max(1,Math.floor(width/112))
        cellWidth: width/columns; cellHeight: 110
        flow: GridView.FlowLeftToRight
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        delegate: Item {
            id: tile
            required property var modelData
            width: listing.cellWidth; height: listing.cellHeight
            Rectangle {
                anchors.fill: parent; anchors.margins: 4
                radius: browser.theme.radius
                color: browser.currentFiles.selected.path===tile.modelData.path?browser.theme.selection:hover.containsMouse?browser.theme.raised:"transparent"
                border.width: tile.activeFocus?2:1; border.color: tile.activeFocus?browser.theme.accent:browser.currentFiles.selected.path===tile.modelData.path?browser.theme.line:"transparent"
                Image {
                    objectName: "folderSvg:"+tile.modelData.path
                    visible: tile.modelData.directory
                    anchors.horizontalCenter: parent.horizontalCenter; y: 6; width: 60; height: 56
                    source: visible?"image://solum-icons/folder/"+String(tile.modelData.folderColor || "#63d4d0").substring(1):""
                    sourceSize: Qt.size(96,96); fillMode: Image.PreserveAspectFit; smooth: true
                }
                SolumIcon {
                    visible: !tile.modelData.directory
                    theme: browser.theme; name: tile.modelData.kind==="model"?"cube":tile.modelData.kind==="image"||tile.modelData.kind==="vector"?"palette":"stack"
                    anchors.horizontalCenter: parent.horizontalCenter; y: 20; width: 42; height: 42
                }
                Text {
                    anchors.left: parent.left; anchors.right: parent.right; anchors.margins: 6; y: 64; height: 32
                    text: tile.modelData.name; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
                    color: tile.modelData.safe?browser.theme.text:browser.theme.muted; font.pixelSize: browser.theme.fontSize
                }
            }
            Accessible.role: Accessible.Button
            Accessible.name: (modelData.directory?"Папка ":"Файл ")+modelData.name
            Keys.onPressed: event=> {
                if((event.key===Qt.Key_Menu||event.key===Qt.Key_Space)&&modelData.editable){browser.showFolderMenu(modelData,tile);event.accepted=true}
                else if(event.key===Qt.Key_Return){browser.currentFiles.activate(modelData.path);event.accepted=true}
            }
            MouseArea {
                id: hover; objectName: "fileRow:"+tile.modelData.path
                anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.LeftButton | Qt.RightButton
                enabled: tile.modelData.safe; pressAndHoldInterval: 450
                property bool held: false
                onPressed: {held=false;tile.forceActiveFocus()}
                onClicked: event=> {
                    if(held){held=false;return}
                    if(event.button===Qt.RightButton){if(tile.modelData.editable)browser.showFolderMenu(tile.modelData,tile)}
                    else browser.currentFiles.activate(tile.modelData.path)
                }
                onPressAndHold: {
                    if(tile.modelData.editable){held=true;browser.showFolderMenu(tile.modelData,tile)}
                }
            }
        }
        Text {
            anchors.centerIn: parent; width: Math.max(0,parent.width-16)
            visible: listing.count===0; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
            text: browser.currentFiles.state==="FOLDER_UNAVAILABLE"?"Папка недоступна\nВернитесь в корень":browser.workspaceMode&&!browser.currentFiles.query?"Здесь пока пусто\nСоздайте первую папку":"Ничего не найдено\nИзмените поиск или фильтр"
            color: browser.theme.muted; font.pixelSize: browser.theme.fontSize
        }
    }
    RegisteredAssetPanel { visible: browser.registryMode; theme: browser.theme; assetOwner: browser.assetOwner; Layout.fillWidth: true; Layout.fillHeight: true }
    Rectangle { Layout.fillWidth: true; height: 1; color: theme.line }
    RowLayout {
        Layout.fillWidth: true; visible: !browser.registryMode && Boolean(browser.currentFiles.selected.path)
        Image { visible: Boolean(browser.currentFiles.selected.previewUrl); source: browser.currentFiles.selected.previewUrl || ""; sourceSize: Qt.size(64,64); fillMode: Image.PreserveAspectFit; Layout.preferredWidth: 52; Layout.preferredHeight: 52 }
        ColumnLayout {
            Layout.fillWidth: true; spacing: 3
            Text { Layout.fillWidth: true; text: browser.currentFiles.selected.name || ""; color: browser.theme.text; font.pixelSize: browser.theme.fontSize; elide: Text.ElideMiddle }
            Text { Layout.fillWidth: true; text: "Исходный файл · реестр показан отдельно"; color: browser.theme.muted; font.pixelSize: browser.theme.fontSize-2; wrapMode: Text.WordWrap }
        }
    }
    Text { visible: !browser.registryMode && !Boolean(browser.currentFiles.selected.path); Layout.fillWidth: true; text: browser.currentFiles.message; wrapMode: Text.WordWrap; color: theme.muted; font.pixelSize: theme.fontSize-2 }
    RowLayout {
        visible: !browser.workspaceMode||browser.registryMode; Layout.fillWidth: true
        SolumButton { objectName: "jobsOpen"; theme: browser.theme; text: "Задачи · "+browser.assetOwner.jobs.filter(job=>job.project===browser.assetOwner.project).length; iconName: "stack"; onClicked: jobsCenter.open() }
        Text { Layout.fillWidth: true; text: browser.assetOwner.message; elide: Text.ElideRight; color: browser.theme.muted; font.pixelSize: browser.theme.fontSize-2 }
    }
    SolumButton { objectName: "filesImport"; visible: !browser.registryMode && !browser.workspaceMode; Layout.fillWidth: true; theme: browser.theme; text: "Импорт в "+browser.assetOwner.project; enabled: browser.assetOwner.available && Boolean(browser.currentFiles.selected.path); iconName: "plus"; onClicked: browser.assetOwner.enqueueImport(browser.currentFiles.selected.path) }
}
