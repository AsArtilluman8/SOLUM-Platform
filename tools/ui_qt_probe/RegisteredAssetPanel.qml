import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: panel
    objectName: "registryPanel"
    required property QtObject theme
    required property QtObject assetOwner
    readonly property QtObject groups: assetOwner.collectionModel
    property bool advanced: false
    property bool collectionTools: false
    property bool details: false
    property string pendingDeleteCollection: ""
    function activeCollectionName() {for(let c of groups.collections)if(c.id===groups.active)return c.name;return ""}
    readonly property var chosen: assetOwner.selectedItem
    function statusLabel(state) {
        return ({VALID:"Файл доступен",DERIVED_MISSING:"Файл отсутствует",DERIVED_SIZE_MISMATCH:"Размер изменился",DERIVED_HASH_MISMATCH:"Содержимое изменилось"})[state] || "Требует проверки"
    }
    function collectionChoices() {
        let choices=[{id:"",label:"Все ассеты"}]
        for(let c of groups.collections)choices.push({id:c.id,label:c.name+" ("+c.members.length+")"})
        return choices
    }
    function sourceName(locator) {let name=String(locator || "").split("/").pop();try{return decodeURIComponent(name)}catch(error){return name}}
    spacing: theme.spacing
    RowLayout {
        Layout.fillWidth: true
        SolumButton { visible: panel.details; objectName: "registryDetailsBack"; theme: panel.theme; text: "К списку"; iconName: "caret-right"; iconRotation: 180; onClicked: panel.details=false }
        ValueField {
            id: search; objectName: "registrySearch"; visible: !panel.details
            theme: panel.theme; Layout.fillWidth: true; horizontalAlignment: Text.AlignLeft
            placeholderText: "Имя или AssetID"; maximumLength: 128
            Binding { target: search; property: "text"; value: panel.assetOwner.query }
            onTextEdited: panel.assetOwner.setQuery(text)
        }
        SolumButton { visible: !panel.details; objectName: "registryAdvanced"; theme: panel.theme; text: "Фильтры"; iconName: "sliders-horizontal"; iconOnly: true; selected: panel.advanced; onClicked: panel.advanced=!panel.advanced }
        SolumButton { objectName: "registryRefresh"; theme: panel.theme; text: "Обновить"; iconName: "arrow-clockwise"; iconOnly: true; enabled: !panel.assetOwner.busy; onClicked: panel.assetOwner.refresh() }
    }
    RowLayout {
        visible: !panel.details && !panel.advanced; Layout.fillWidth: true; spacing: 2
        Repeater {
            model: [{id:"",label:"Все"},{id:"TEXTURE",label:"Текстуры"},{id:"MODEL",label:"3D"},{id:"VFX",label:"VFX"}]
            SolumButton {
                required property var modelData
                objectName: "registryType:"+modelData.id
                theme: panel.theme; text: modelData.label; variant: "tab"; Layout.fillWidth: true
                selected: panel.assetOwner.typeFilter===modelData.id
                onClicked: panel.assetOwner.setTypeFilter(modelData.id)
            }
        }
    }
    ScrollView {
        id: advancedScroll
        visible: panel.advanced && !panel.details; Layout.fillWidth: true; Layout.fillHeight: true
        contentWidth: availableWidth; clip: true
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        PropertyInspector {
        width: advancedScroll.availableWidth; theme: panel.theme
        schema: [
            {id:"type",label:"Тип",type:"enum",choices:[{id:"",label:"Все"},{id:"MODEL",label:"Модели"},{id:"IBL",label:"Освещение"},{id:"MATERIAL",label:"Материалы"},{id:"TEXTURE",label:"Текстуры"},{id:"ANIMATION",label:"Анимации"},{id:"VFX",label:"VFX"},{id:"SCENE",label:"Сцены"},{id:"OTHER",label:"Другие ресурсы"}]},
            {id:"validation",label:"Состояние файла",type:"enum",choices:[{id:"",label:"Любое"},{id:"VALID",label:"Доступен"},{id:"DERIVED_MISSING",label:"Отсутствует"},{id:"DERIVED_SIZE_MISMATCH",label:"Размер изменился"},{id:"DERIVED_HASH_MISMATCH",label:"Хеш изменился"}]},
            {id:"sort",label:"Сортировка",type:"enum",choices:[{id:"TYPE_THEN_NAME",label:"Тип и имя"},{id:"NAME_ASC",label:"По имени"},{id:"UPDATED_DESC",label:"Недавно изменённые"}]},
            {id:"verify",label:"Проверять содержимое (медленнее)",type:"bool"}
        ]
        values: ({type:panel.assetOwner.typeFilter,validation:panel.assetOwner.validationFilter,sort:panel.assetOwner.sort,verify:panel.assetOwner.verifyHashes})
        onCommit: (id,value)=> {if(id==="type")panel.assetOwner.setTypeFilter(value);else if(id==="validation")panel.assetOwner.setValidationFilter(value);else if(id==="verify")panel.assetOwner.setVerifyHashes(value);else panel.assetOwner.setSort(value)}
        }
    }
    RowLayout {
        visible: !panel.details && !panel.advanced; Layout.fillWidth: true
        PropertyRow {
            theme: panel.theme; Layout.fillWidth: true
            descriptor: ({id:"collection",label:"Подборка · ссылки, не папка",type:"enum",choices:panel.collectionChoices()})
            value: panel.groups.active; controlPrefix: "registry:"
            onCommit: next=>panel.groups.select(next)
        }
        SolumButton { objectName: "collectionToggle"; theme: panel.theme; text: "Управлять подборками"; iconName: "plus"; iconOnly: true; selected: panel.collectionTools; onClicked: panel.collectionTools=!panel.collectionTools }
    }
    ScrollView {
        id: collectionScroll
        visible: panel.collectionTools && !panel.details && !panel.advanced; Layout.fillWidth: true; Layout.fillHeight: true
        contentWidth: availableWidth; clip: true; ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ColumnLayout {
        width: collectionScroll.availableWidth; spacing: 4
        RowLayout {
            Layout.fillWidth: true
            ValueField { id: collectionName; objectName: "collectionName"; theme: panel.theme; placeholderText: "Новая подборка"; maximumLength: 48; horizontalAlignment: Text.AlignLeft; Layout.fillWidth: true }
            SolumButton { objectName: "collectionCreate"; theme: panel.theme; text: "Создать"; onClicked: {if(panel.groups.create(collectionName.text)!=="")collectionName.text=""} }
        }
        RowLayout {
            Layout.fillWidth: true
            SolumButton { objectName: "collectionAdd"; theme: panel.theme; text: "Добавить выбранный"; Layout.fillWidth: true; enabled: panel.groups.active!=="" && panel.assetOwner.selectedAssetId!==""; onClicked: panel.groups.addReference(panel.assetOwner.selectedAssetId) }
            SolumButton { objectName: "collectionRemove"; theme: panel.theme; text: "Убрать ссылку"; Layout.fillWidth: true; enabled: panel.groups.active!=="" && panel.assetOwner.selectedAssetId!==""; onClicked: panel.groups.removeReference(panel.assetOwner.selectedAssetId) }
        }
        RowLayout {
            visible: panel.groups.active!==""; Layout.fillWidth: true
            ValueField {
                id: groupRename; objectName: "collectionRenameName"; theme: panel.theme; Layout.fillWidth: true; horizontalAlignment: Text.AlignLeft; maximumLength: 48
                Component.onCompleted: text=panel.activeCollectionName()
                Connections { target: panel.groups; function onChanged(){if(!groupRename.activeFocus)groupRename.text=panel.activeCollectionName()} }
            }
            SolumButton { objectName: "collectionRename"; theme: panel.theme; text: "Переименовать"; onClicked: {if(panel.groups.renameCollection(panel.groups.active,groupRename.text))groupRename.focus=false} }
        }
        SolumButton { objectName: "collectionDelete"; visible: panel.groups.active!==""; theme: panel.theme; text: "Удалить подборку…"; onClicked: {panel.pendingDeleteCollection=panel.groups.active;deleteCollectionDialog.open()} }
        Text { Layout.fillWidth: true; text: panel.groups.message; color: panel.theme.muted; wrapMode: Text.WordWrap; font.pixelSize: panel.theme.fontSize-2 }
        }
    }
    Dialog {
        id: deleteCollectionDialog; objectName: "collectionDeleteDialog"; parent: Overlay.overlay
        width: Math.min(360,parent.width-24); x: Math.round((parent.width-width)/2); y: Math.max(12,Math.round((parent.height-height)/2))
        modal: true; focus: true; padding: 16; closePolicy: Popup.CloseOnEscape
        background: Rectangle { color: panel.theme.surface; radius: panel.theme.radius+4; border.color: panel.theme.line }
        contentItem: ColumnLayout {
            spacing: 16
            Text { Layout.fillWidth: true; text: "Удалить подборку?"; wrapMode: Text.WordWrap; color: panel.theme.text; font.pixelSize: panel.theme.fontSize+2 }
            Text { Layout.fillWidth: true; text: "Удалится только список ссылок. Сами ассеты и файлы останутся в библиотеке."; wrapMode: Text.WordWrap; color: panel.theme.muted; font.pixelSize: panel.theme.fontSize }
            RowLayout {
                Layout.fillWidth: true
                SolumButton { objectName: "collectionDeleteCancel"; theme: panel.theme; text: "Отмена"; Layout.fillWidth: true; onClicked: deleteCollectionDialog.close() }
                SolumButton { objectName: "collectionDeleteAccept"; theme: panel.theme; text: "Удалить подборку"; Layout.fillWidth: true; onClicked: {if(panel.groups.deleteCollection(panel.pendingDeleteCollection))deleteCollectionDialog.close()} }
            }
        }
    }
    RegistryGrid {
        visible: !panel.details && !panel.advanced && !panel.collectionTools
        theme: panel.theme; assetOwner: panel.assetOwner
        Layout.fillWidth: true; Layout.fillHeight: true
        onActivated: panel.details=true
    }
    ScrollView {
        visible: panel.details; Layout.fillWidth: true; Layout.fillHeight: true
        contentWidth: availableWidth; clip: true
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ColumnLayout {
            width: parent.width; spacing: panel.theme.spacing
            Text { Layout.fillWidth: true; text: panel.chosen.name || "Выбранный ассет скрыт текущими фильтрами"; color: panel.theme.text; font.pixelSize: panel.theme.fontSize+1; wrapMode: Text.WordWrap }
            ValueField { theme: panel.theme; readOnly: true; text: panel.assetOwner.selectedAssetId; Layout.fillWidth: true; font.pixelSize: panel.theme.fontSize-2 }
            Text { Layout.fillWidth: true; text: "ID не меняется при переименовании"; color: panel.theme.muted; font.pixelSize: panel.theme.fontSize-2; wrapMode: Text.WordWrap }
            Text { Layout.fillWidth: true; text: panel.statusLabel(panel.chosen.validation)+" · "+(panel.chosen.bytes || 0)+" Б · ревизия "+(panel.chosen.revision || 0); color: panel.theme.text; font.pixelSize: panel.theme.fontSize-1; wrapMode: Text.WordWrap }
            Text { Layout.fillWidth: true; text: panel.assetOwner.hashesVerified?"Проверены наличие, размер и хеш содержимого.":"Проверены наличие и размер. Проверка хеша целиком здесь не выполнялась."; color: panel.theme.muted; font.pixelSize: panel.theme.fontSize-2; wrapMode: Text.WordWrap }
            Text { Layout.fillWidth: true; text: "Источник: "+panel.sourceName(panel.chosen.sourceLocator); color: panel.theme.text; font.pixelSize: panel.theme.fontSize-1; wrapMode: Text.WordWrap }
            Text { Layout.fillWidth: true; text: "Объявленные зависимости: "+(panel.chosen.dependencies && panel.chosen.dependencies.length?panel.chosen.dependencies.join(", "):"нет"); color: panel.theme.text; font.pixelSize: panel.theme.fontSize-1; wrapMode: Text.WordWrap }
            Text { Layout.fillWidth: true; text: "Где используется: нет данных о потребителях проекта\nЛицензия: не указана в реестре"; color: panel.theme.muted; font.pixelSize: panel.theme.fontSize-1; wrapMode: Text.WordWrap }
            ValueField {
                id: rename; objectName: "registryRenameName"; theme: panel.theme; Layout.fillWidth: true; horizontalAlignment: Text.AlignLeft
                maximumLength: 256
                Component.onCompleted: text=panel.chosen.name || ""
                Connections { target: panel.assetOwner; function onChanged(){if(!rename.activeFocus)rename.text=panel.chosen.name || ""} }
            }
            SolumButton { objectName: "registryRename"; theme: panel.theme; text: "Переименовать"; Layout.fillWidth: true; enabled: !panel.assetOwner.busy && Boolean(panel.chosen.assetId); onClicked: {panel.assetOwner.renameAsset(panel.assetOwner.selectedAssetId,rename.text);rename.focus=false} }
            Text { Layout.fillWidth: true; text: "Размещение и назначение требуют подключения к текущей сцене."; color: panel.theme.muted; font.pixelSize: panel.theme.fontSize-2; wrapMode: Text.WordWrap }
        }
    }
}
