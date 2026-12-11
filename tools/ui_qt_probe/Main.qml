import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    width: 480; height: 1040
    color: t.bg
    readonly property int panel: workspace.activePanel
    property bool windowOptions: false
    // Transient presentation only: never writes layout/document or closes assets.
    property bool focusMode: false
    property bool graphMode: false
    property bool graphDocumentOpen: false // tab visibility only; owner keeps document
    property string shellMessage: ""
    onGraphModeChanged: if(graphMode)graphDocumentOpen=true
    readonly property bool dockActive: workspace.open&&!graphMode
    readonly property bool panelMenuOpen: panelMenu.opened
    property bool uiReady: false
    readonly property bool scrollRestorePending: restoreTimer.running
    readonly property int bodyTop: t.target*2+42
    readonly property int bodyBottom: t.target+30
    readonly property string dock: workspace.effectiveDock
    property bool advancedStyle: false
    property string scalarError: ""
    function syncSize() {
        if(uiReady && propertyScroll.contentItem) workspace.storeScroll(panel,propertyScroll.contentItem.contentY)
        workspace.configure(width,height,Math.max(240,t.target*3+91),t.target+8,bodyTop,bodyBottom)
        restoreTimer.restart()
    }
    function restoreScroll() {
        let flick=propertyScroll.contentItem
        if(flick) {
            flick.contentY=Math.max(0,Math.min(Math.max(0,flick.contentHeight-flick.height),workspace.scrollFor(panel)))
        }
    }
    onWidthChanged: Qt.callLater(root.syncSize)
    onHeightChanged: Qt.callLater(root.syncSize)
    onPanelChanged: { windowOptions=false;restoreTimer.restart() }
    Component.onCompleted: { uiReady=true;syncSize() }
    Timer { id: restoreTimer; interval: 16; onTriggered: root.restoreScroll() }
    Connections {
        target: workspace
        function onBeforePanelChange(oldPanel,newPanel) {
            if(root.uiReady && propertyScroll.contentItem) workspace.storeScroll(oldPanel,propertyScroll.contentItem.contentY)
        }
        function onRestored() { restoreTimer.restart() }
    }
    Connections { target: uiPrefs; function onChanged() { Qt.callLater(root.syncSize) } }
    function revealProperty(propertyId) {
        let item=catalog.rowFor(propertyId), flick=propertyScroll.contentItem
        if(!item || !flick.contentItem)return
        let y=item.mapToItem(flick.contentItem,0,0).y
        flick.contentY=Math.max(0,Math.min(flick.contentHeight-flick.height,y))
    }
    readonly property bool wide: width>height
    function actionEntries(category) {
        let snap=graphBridgeOwner.snapshot, state=snap.state || {}, draft=snap.draft || {}
        let available=graphMode && !graphBridgeOwner.busy && !!snap.owner
        let why=!graphMode?"Нет активного документа с подключённым владельцем":graphBridgeOwner.busy?"Дождитесь текущей операции":"Документ ещё не открыт"
        if(category==="file")return [
            {id:"file.new",label:"Создать проект…",icon:"plus",enabled:false,reason:"Общий ProjectSession ещё не подключён"},
            {id:"file.open",label:"Открыть проект…",icon:"folder-open",enabled:false,reason:"Нужен адаптер проекта SOLUM"},
            {id:"file.save",label:"Сохранить активный документ",icon:"check",enabled:available&&!draft.active,reason:!available?why:draft.active?"Сначала примените или отмените черновик":""}
        ]
        if(category==="edit")return [
            {id:"edit.undo",label:"Отменить",icon:"arrow-u-up-left",enabled:available&&!draft.active&&(state.undo_depth||0)>0,reason:!available?why:draft.active?"Сначала завершите черновик":!(state.undo_depth>0)?"Нет действий для отмены":""},
            {id:"edit.redo",label:"Повторить",icon:"arrow-u-up-right",enabled:available&&!draft.active&&(state.redo_depth||0)>0,reason:!available?why:draft.active?"Сначала завершите черновик":!(state.redo_depth>0)?"Нет действий для повтора":""},
            {id:"edit.copy",label:"Копировать",icon:"copy",enabled:false,reason:"Буфер выделения SOLUM ещё не подключён"},
            {id:"edit.paste",label:"Вставить",icon:"copy",enabled:false,reason:"Буфер выделения SOLUM ещё не подключён"}
        ]
        if(category==="view")return [
            {id:"view.panel",label:workspace.open?"Скрыть панель":"Показать панель",icon:"sliders-horizontal",enabled:!graphMode,reason:graphMode?"Панель относится к рабочей области сцены":""},
            {id:"view.focus",label:"Скрыть весь интерфейс",icon:"arrows-out"},
            {id:"view.reset",label:"Сбросить раскладку",icon:"arrow-u-up-left"}
        ]
        return [
            {id:"window.scene",label:"Сцена",icon:"cube"},
            {id:"window.assets",label:"Ассеты",icon:"folder-open"},
            {id:"window.settings",label:"Настройки интерфейса",icon:"gear-six"},
            {id:"window.graph",label:"Вернуть открытый граф",icon:"bezier-curve",enabled:!!snap.owner,reason:!snap.owner?"Нет открытого документа графа":""}
        ]
    }
    function dispatchAction(actionId) {
        // Recheck availability at activation: a popup is not an authority snapshot.
        let category=actionId.split(".")[0], entries=actionEntries(category), row=null
        for(let entry of entries)if(entry.id===actionId)row=entry
        if(!row || row.enabled===false){shellMessage=row?row.reason:"Действие недоступно";return false}
        if(actionId==="file.save")return graphBridgeOwner.action("save")
        if(actionId==="edit.undo")return graphBridgeOwner.action("undo")
        if(actionId==="edit.redo")return graphBridgeOwner.action("redo")
        if(actionId==="view.panel")workspace.setValue("open",!workspace.open)
        else if(actionId==="view.focus"){focusMode=true;root.forceActiveFocus()}
        else if(actionId==="view.reset")workspace.resetLayout()
        else if(actionId==="window.scene")graphMode=false
        else if(actionId==="window.graph")graphMode=true
        else if(actionId==="window.assets"){graphMode=false;workspace.selectPanel(5);workspace.setValue("open",true)}
        else if(actionId==="window.settings"){graphMode=false;workspace.selectPanel(3);workspace.setValue("open",true)}
        shellMessage="";return true
    }
    function closeGraphTab() {
        // Hide presentation only. No implicit save/discard/owner destruction.
        graphMode=false;graphDocumentOpen=false
        shellMessage="Документ сохранён в текущем сеансе. Вернуть: Окно → Вернуть открытый граф"
    }
    Theme { id: t }
    component Label: Text { color: t.text; font.pixelSize: t.fontSize+1; font.weight: t.fontWeight; verticalAlignment: Text.AlignVCenter }
    component Caption: Text { color: t.muted; font.pixelSize: t.fontSize-2; wrapMode: Text.WordWrap }
    component Rule: Rectangle { color: t.line; implicitHeight: 1; Layout.fillWidth: true; opacity: 0.65 }

    RowLayout {
        visible: !root.focusMode
        x: 18; y: 10; width: parent.width-36; height: t.target; spacing: 12
        Label { text: "SOLUM"; font.pixelSize: 17; font.letterSpacing: 1.8; font.weight: Font.DemiBold }
        SolumButton { objectName: "editorMenu"; visible: root.width<760; theme: t; text: "Меню редактора"; iconName: "dots-three"; iconOnly: true; onClicked: editorMenus.openRoot(this) }
        Row {
            visible: root.width>=760; spacing: 2
            Repeater {
                model: [{id:"file",title:"Файл"},{id:"edit",title:"Правка"},{id:"view",title:"Вид"},{id:"window",title:"Окно"}]
                SolumButton { required property var modelData; objectName: "editorMenu:"+modelData.id; theme: t; text: modelData.title; variant: "tab"; onClicked: editorMenus.openCategory(modelData.id,this) }
            }
        }
        Rectangle { width: 1; height: 23; color: t.line }
        Column {
            Layout.fillWidth: true
            Label { width: parent.width; elide: Text.ElideRight; text: root.graphMode?"Граф":root.panel===5?"Ассеты":root.panel===3?"Настройки":"Редактор"; font.pixelSize: t.fontSize; font.weight: Font.DemiBold }
            Caption { text: "Qt preview · не APK"; font.pixelSize: Math.max(11,t.fontSize-4) }
        }
        SolumButton { objectName: "focusEnter"; theme: t; iconName: "arrows-out"; iconOnly: true; text: "Скрыть UI · Фокус"; onClicked: { root.focusMode=true; root.forceActiveFocus() } }
        SolumButton { objectName: "graphOpen"; theme: t; iconName: "bezier-curve"; iconOnly: true; text: "Открыть VFX-граф"; selected: root.graphMode; onClicked: {root.graphMode=!root.graphMode;if(root.graphMode)graphBridgeOwner.open()} }
        SolumButton { objectName: "settingsButton"; theme: t; iconName: "gear-six"; iconOnly: true; text: "Настройки интерфейса"; selected: root.panel===3; onClicked: {root.graphMode=false;workspace.selectPanel(root.panel===3 ? 0 : 3)} }
    }
    EditorMenus { id: editorMenus; x: 16; y: t.target+10; theme: t; entriesFor: root.actionEntries; onActionRequested: actionId=>root.dispatchAction(actionId) }
    RowLayout {
        objectName: "documentTabBar"; visible: !root.focusMode
        x: 12; y: t.target+24; width: parent.width-24; height: t.target; spacing: 2
        SolumButton { objectName: "documentScene"; theme: t; text: "Сцена"; iconName: "cube"; variant: "tab"; selected: !root.graphMode; onClicked: root.graphMode=false }
        SolumButton { objectName: "documentGraph"; visible: root.graphDocumentOpen; theme: t; text: "FX_Fire"+(graphBridgeOwner.snapshot.draft&&graphBridgeOwner.snapshot.draft.dirty?" •":""); iconName: "bezier-curve"; variant: "tab"; selected: root.graphMode; onClicked: root.graphMode=true }
        SolumButton { objectName: "documentGraphClose"; visible: root.graphDocumentOpen; theme: t; text: "×"; Accessible.name: "Закрыть вкладку без выгрузки документа"; onClicked: root.closeGraphTab() }
        Item { Layout.fillWidth: true }
        Caption { visible: root.width>=760; text: "Filament не подключён" }
    }
    Rectangle { visible: !root.focusMode; x: 12; y: root.bodyTop-8; width: parent.width-24; height: 1; color: t.line }
    Shortcut { sequence: "Escape"; enabled: root.focusMode; onActivated: root.focusMode=false }
    ActionMenu {
        id: panelMenu; theme: t; controlPrefix: "panelMenu"
        entries: [
            {id:"panel.left",label:"Слева",icon:"sliders-horizontal"},
            {id:"panel.right",label:"Справа",icon:"sliders-horizontal"},
            {id:"panel.bottom",label:"Снизу",icon:"sliders-horizontal"},
            {id:"panel.pin",label:workspace.pinned?"Открепить от вида":"Закрепить рядом с видом",icon:"stack"},
            {id:"panel.collapse",label:"Свернуть",icon:"caret-down"},
            {id:"panel.hide",label:"Скрыть панель",icon:"eye"},
            {id:"panel.more",label:root.windowOptions?"Вернуться к содержимому":"Размеры и сохранение…",icon:"gear-six"},
            {id:"panel.reset",label:"Сбросить раскладку",icon:"arrow-u-up-left"}
        ]
        onActionTriggered: actionId=> {
            if(actionId==="panel.left")workspace.setValue("dock","left")
            else if(actionId==="panel.right")workspace.setValue("dock","right")
            else if(actionId==="panel.bottom")workspace.setValue("dock","bottom")
            else if(actionId==="panel.pin")workspace.setValue("pinned",!workspace.pinned)
            else if(actionId==="panel.collapse")workspace.setValue("collapsed",true)
            else if(actionId==="panel.hide")workspace.setValue("open",false)
            else if(actionId==="panel.more")root.windowOptions=!root.windowOptions
            else if(actionId==="panel.reset")workspace.resetLayout()
        }
    }

    Rectangle {
        id: viewport
        objectName: "viewportFrame"
        x: root.focusMode ? 0 : root.dockActive && workspace.pinned && root.dock==="left" ? inspector.width+24 : 12
        y: root.focusMode ? 0 : root.bodyTop
        width: root.focusMode ? root.width : root.width-24-(root.dockActive && workspace.pinned && root.dock!=="bottom" ? inspector.width+12 : 0)
        height: root.focusMode ? root.height : Math.max(0,root.height-root.bodyTop-root.bodyBottom-(root.dockActive && workspace.pinned && root.dock==="bottom" ? inspector.height+12 : 0))
        radius: root.focusMode ? 0 : t.radius; color: t.bg; border.color: t.line; border.width: root.focusMode ? 0 : t.borderWidth
        clip: true
        Text {
            objectName: "emptyViewportNotice"
            visible: !root.graphMode
            anchors.centerIn: parent; width: Math.max(0,parent.width-32)
            text: root.shellMessage || "Область просмотра\nРендер движка не подключён"
            horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
            color: t.muted; font.pixelSize: t.fontSize-1; lineHeight: 1.4
        }
        GraphView { objectName: "graphView"; anchors.fill: parent; visible: root.graphMode; theme: t; owner: graphBridgeOwner; focusMode: root.focusMode }
        SolumButton { objectName: "reopenPanel"; visible: !workspace.open && !root.focusMode && !root.graphMode; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10; theme: t; text: "Показать панель"; iconName: "sliders-horizontal"; onClicked: workspace.setValue("open",true) }
        Row {
            visible: !root.focusMode && !root.graphMode
            anchors.right: parent.right; anchors.rightMargin: 10
            anchors.bottom: parent.bottom; anchors.bottomMargin: 10; spacing: 7
            SolumButton { theme: t; iconName: "arrows-out-cardinal"; iconOnly: true; text: "Переместить"; enabled: false }
            SolumButton { theme: t; iconName: "arrow-clockwise"; iconOnly: true; text: "Повернуть"; enabled: false }
            SolumButton { theme: t; iconName: "arrows-out"; iconOnly: true; text: "Масштаб"; enabled: false }
        }
    }

    DockPanel {
        id: inspector
        objectName: "inspectorFrame"
        theme: t; windowState: workspace
        visible: workspace.open && !root.focusMode && !root.graphMode
        workArea: Qt.rect(12,root.bodyTop,root.width-24,root.height-root.bodyTop-root.bodyBottom)
        ColumnLayout {
            anchors.fill: parent; anchors.margins: workspace.collapsed ? 4 : t.spacing+2; spacing: workspace.collapsed ? 0 : t.spacing-2
            DockHeader {
                Layout.fillWidth: true; theme: t; windowState: workspace
                iconName: root.panel===5 ? "folder-open" : root.panel===3 ? "gear-six" : root.panel===0 ? "circle-half" : root.panel===1 ? "palette" : "bezier-curve"
                title: root.windowOptions ? "Окно и раскладка" : root.panel===5 ? "Ассеты и файлы" : root.panel===4 ? "Каталог компонентов" : root.panel===3 ? "Настройки интерфейса" : root.panel===0 ? "Контролы и свойства" : root.panel===1 ? "Основной цвет" : "Кривая во времени"
                subtitle: ""
                onOptionsRequested: anchor=>panelMenu.openAt(anchor)
            }
            RowLayout {
                visible: root.panel<3 && !root.windowOptions && !workspace.collapsed
                Layout.fillWidth: true; spacing: 2
                Repeater {
                    model: workspace.tabs
                    SolumButton {
                        required property int index; required property var modelData
                        objectName: "workspaceTab:"+modelData.panel
                        theme: t; text: modelData.title; iconName: modelData.icon
                        variant: "tab"; selected: root.panel===modelData.panel
                        Layout.fillWidth: true; font.pixelSize: Math.max(11,t.fontSize-1)
                        onClicked: workspace.selectPanel(modelData.panel)
                    }
                }
            }
            RowLayout {
                visible: root.panel===3 && !root.windowOptions && !workspace.collapsed; Layout.fillWidth: true; spacing: 6
                SolumButton { theme: t; text: "Основное"; selected: !root.advancedStyle; variant: "tab"; Layout.fillWidth: true; onClicked: root.advancedStyle=false }
                SolumButton { theme: t; text: "Расширенные"; selected: root.advancedStyle; variant: "tab"; Layout.fillWidth: true; onClicked: root.advancedStyle=true }
            }
            Rule { visible: !workspace.collapsed }
            ScrollView {
                visible: !workspace.collapsed && (root.panel!==5 || root.windowOptions)
                id: propertyScroll
                objectName: "propertyScroll"
                Layout.fillWidth: true; Layout.fillHeight: true
                contentWidth: availableWidth; clip: true
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                rightPadding: 6
                ScrollBar.vertical: ScrollBar {
                    policy: ScrollBar.AsNeeded; active: true
                    contentItem: Rectangle { implicitWidth: 4; radius: 2; color: t.muted; opacity: 0.6 }
                }
                ColumnLayout {
                    width: parent.width; spacing: 12
                    ColumnLayout {
                        visible: root.panel===0 && !root.windowOptions; Layout.fillWidth: true; spacing: 12
                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "Основной цвет"; Layout.fillWidth: true; font.pixelSize: t.fontSize }
                            SolumButton { theme: t; text: "Изменить"; iconName: "palette"; onClicked: workspace.selectPanel(1) }
                            ColorSwatch { theme: t; sampleColor: probe.color; width: 44; height: 44 }
                        }
                        Rule {}
                        RowLayout {
                            Layout.fillWidth: true
                            Column {
                                Layout.fillWidth: true
                                Label { text: "Значение кривой"; font.pixelSize: t.fontSize }
                                Caption { text: "Диапазон 0–2"; font.pixelSize: Math.max(11,t.fontSize-4) }
                            }
                            SolumButton { objectName: "numericToggle"; theme: t; text: probe.numeric ? "Ползунком" : "Числом"; iconName: "sliders-horizontal"; font.pixelSize: Math.max(11,t.fontSize-3); onClicked: probe.numeric=!probe.numeric }
                        }
                        GridLayout {
                            id: scalarEditors
                            Layout.fillWidth: true; columns: width<380 ? 1 : 2; columnSpacing: 12; rowSpacing: 6
                            SolumSlider { objectName: "intensitySlider"; theme: t; visible: !probe.numeric; Layout.fillWidth: true; from: 0; to: 2; value: probe.intensity; onMoved: probe.intensity=value }
                            NumberEditor {
                                theme: t; propertyKey: "probe.scalar"; controlPrefix: "main:"
                                value: probe.intensity; minimum: 0; maximum: 2; step: 0
                                Layout.fillWidth: probe.numeric || scalarEditors.columns===1; Layout.preferredWidth: 240
                                onEditRequested: (capturedProperty,nextValue)=>{
                                    if(capturedProperty==="probe.scalar") root.scalarError=probe.writeProperty(capturedProperty,nextValue) ? "" : "Введите число в допустимом диапазоне."
                                }
                            }
                        }
                        Text { visible: root.scalarError!==""; text: root.scalarError; color: "#efb299"; font.pixelSize: t.fontSize-2; Layout.fillWidth: true; wrapMode: Text.WordWrap }
                        Rule {}
                        RowLayout {
                            Layout.fillWidth: true
                            Column {
                                Layout.fillWidth: true
                                Label { text: "Изменение во времени"; font.pixelSize: t.fontSize }
                                Caption { text: "4 ключа · 1 секунда"; font.pixelSize: Math.max(11,t.fontSize-3) }
                            }
                            SolumButton { theme: t; iconName: "bezier-curve"; text: "Кривая"; onClicked: workspace.selectPanel(2) }
                        }
                        CurveEditor { theme: t; interactive: false; compact: true; Layout.fillWidth: true; Layout.preferredHeight: 66 }
                        SolumButton { theme: t; text: "Каталог компонентов"; iconName: "stack"; Layout.fillWidth: true; onClicked: workspace.selectPanel(4) }
                    }
                    ColumnLayout {
                        visible: root.panel===1 && !root.windowOptions; Layout.fillWidth: true; spacing: 10
                        HsvPicker { objectName: "colorPicker"; theme: t; Layout.fillWidth: true; Layout.preferredHeight: root.wide ? 124 : 145 }
                        RowLayout {
                            Layout.fillWidth: true; spacing: 8
                            Caption { text: "HEX"; Layout.preferredWidth: 34 }
                            ValueField {
                                id: hexField; theme: t; Layout.fillWidth: true
                                Binding { target: hexField; property: "text"; value: "#"+probe.color.toString().slice(-6).toUpperCase(); when: !hexField.activeFocus }
                                onEditingFinished: { probe.setHex(text); focus=false }
                            }
                            ColorSwatch { theme: t; sampleColor: probe.color; width: 48; height: 48 }
                        }
                        RowLayout {
                            Layout.fillWidth: true; spacing: 8
                            Repeater {
                                model: ["r","g","b"]
                                RowLayout {
                                    required property int index; required property string modelData
                                    id: channelRow
                                    Layout.fillWidth: true; spacing: 6
                                    Caption { text: modelData.toUpperCase(); font.pixelSize: Math.max(11,t.fontSize-3); Layout.preferredWidth: 12 }
                                    ValueField {
                                        id: channelField
                                        theme: t; Layout.fillWidth: true
                                        font.pixelSize: Math.max(11,t.fontSize-1)
                                        inputMethodHints: Qt.ImhDigitsOnly
                                        validator: IntValidator { bottom: 0; top: 255 }
                                        Binding { target: channelField; property: "text"; value: Math.round(probe.color[channelRow.modelData]*255); when: !channelField.activeFocus }
                                        onEditingFinished: { if(acceptableInput) probe.setRgbChannel(channelRow.index,Number(text)); focus=false }
                                    }
                                }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "Непрозрачность"; font.pixelSize: t.fontSize-1; Layout.fillWidth: true }
                            ValueField {
                                id: alphaField; theme: t; Layout.preferredWidth: 64
                                Accessible.name: "Непрозрачность в процентах"
                                validator: IntValidator { bottom: 0; top: 100 }
                                Binding { target: alphaField; property: "text"; value: Math.round(probe.color.a*100); when: !alphaField.activeFocus }
                                onEditingFinished: { if(acceptableInput) probe.setAlpha(Number(text)/100); focus=false }
                            }
                            Caption { text: "%" }
                        }
                        AlphaSlider { objectName: "alphaSlider"; theme: t; sampleColor: probe.color; Layout.fillWidth: true; value: probe.color.a; onMoved: probe.setAlpha(value) }
                        RowLayout {
                            spacing: 10; Layout.fillWidth: true
                            Repeater {
                                model: ["#63d4d0","#90b7ff","#e6b7a5","#b7a5e6","#d1dfb1"]
                                SolumButton {
                                    required property string modelData
                                    theme: t; text: "Цвет "+modelData; iconOnly: true
                                    Layout.fillWidth: true
                                    onClicked: probe.setHex(modelData)
                                    contentItem: Rectangle { radius: 7; color: modelData; border.width: Qt.colorEqual(probe.color,modelData) ? 2 : 0; border.color: t.text }
                                }
                            }
                        }
                    }
                    ColumnLayout {
                        visible: root.panel===2 && !root.windowOptions; Layout.fillWidth: true; spacing: 10
                        CurveEditor { theme: t; Layout.fillWidth: true; Layout.preferredHeight: root.wide ? 145 : 190 }
                        RowLayout {
                            Layout.fillWidth: true
                            Caption { text: "0 с" }
                            Item { Layout.fillWidth: true }
                            Caption { text: "Время · 1 с" }
                        }
                        Rule {}
                        RowLayout {
                            Layout.fillWidth: true
                            Caption { text: "На 0,35 с"; Layout.fillWidth: true }
                            ValueField {
                                theme: t; Layout.preferredWidth: 88; readOnly: true
                                text: { let revision=probe.revision; return probe.sample(0.35).toFixed(2) }
                            }
                        }
                    }
                    WorkspaceControls { theme: t; visible: root.windowOptions; Layout.fillWidth: true }
                    SettingsPanel { theme: t; visible: root.panel===3 && !root.windowOptions; advanced: root.advancedStyle; Layout.fillWidth: true }
                    PropertyInspector {
                        id: catalog
                        visible: root.panel===4 && !root.windowOptions; Layout.fillWidth: true; theme: t
                        schema: probe.propertySchema
                        values: {
                            let revision=probe.revision, out={}
                            for(let d of probe.propertySchema) out[d.id]=probe.readProperty(d.id)
                            return out
                        }
                        onCommit: (propertyId,nextValue)=>{
                            if(probe.writeProperty(propertyId,nextValue)) { catalog.errorProperty="";catalog.errorMessage="" }
                            else { catalog.errorProperty=propertyId;catalog.errorMessage="Значение не применено. Проверьте тип и диапазон." }
                        }
                    }
                }
            }
            FileBrowser { theme: t; fileSource: fileBrowserSource; folderSource: folderBrowserSource; assetOwner: assetBridgeOwner; visible: root.panel===5 && !root.windowOptions && !workspace.collapsed; Layout.fillWidth: true; Layout.fillHeight: true }
            Caption { visible: root.panel===3 && !root.windowOptions && !workspace.collapsed && text!==""; text: uiPrefs.message; Layout.fillWidth: true }
            RowLayout {
                visible: root.panel===3 && !root.windowOptions && !workspace.collapsed; Layout.fillWidth: true; spacing: 8
                SolumButton { objectName: "preferencesSave"; theme: t; text: "Сохранить"; iconName: "check"; Layout.fillWidth: true; onClicked: uiPrefs.save() }
                SolumButton { objectName: "preferencesReset"; theme: t; text: "Сбросить"; iconName: "arrow-u-up-left"; Layout.fillWidth: true; onClicked: uiPrefs.reset() }
            }
            Caption { visible: root.windowOptions && !workspace.collapsed; text: workspace.message; Layout.fillWidth: true }
            RowLayout {
                visible: root.windowOptions && !workspace.collapsed; Layout.fillWidth: true; spacing: 8
                SolumButton { objectName: "workspaceSave"; theme: t; text: "Сохранить"; iconName: "check"; Layout.fillWidth: true; onClicked: { workspace.storeScroll(root.panel,propertyScroll.contentItem.contentY);workspace.save() } }
                SolumButton { objectName: "workspaceReset"; theme: t; text: "Сбросить"; iconName: "arrow-u-up-left"; Layout.fillWidth: true; onClicked: workspace.resetLayout() }
                SolumButton { objectName: "workspaceLoad"; theme: t; text: "Загрузить"; iconName: "folder-open"; iconOnly: true; onClicked: workspace.load() }
            }
        }
    }
    Rectangle {
        id: resizeGrip
        objectName: "panelResizeGrip"
        visible: workspace.open && !workspace.collapsed && !root.focusMode && !root.graphMode
        width: 48; height: 48; radius: 8; z: 4
        x: root.dock==="bottom" ? inspector.x+inspector.width/2-24 : root.dock==="left" ? inspector.x+inspector.width-12 : inspector.x-36
        y: root.dock==="bottom" ? inspector.y-24 : inspector.y+inspector.height/2-24
        color: t.field; border.color: t.line
        SolumIcon { anchors.centerIn: parent; theme: t; name: "arrows-out"; width: 20; height: 20 }
        MouseArea {
            anchors.fill: parent; preventStealing: true
            property real originX: 0
            property real originY: 0
            property real originalWidth: 0
            property real originalHeight: 0
            property string orientation: ""
            onPressed: mouse=> {
                let point=mapToItem(null,mouse.x,mouse.y)
                originX=point.x;originY=point.y;originalWidth=workspace.values.width;originalHeight=workspace.values.height;orientation=workspace.orientation
            }
            onPositionChanged: mouse=> {
                if(!pressed || orientation!==workspace.orientation)return
                let point=mapToItem(null,mouse.x,mouse.y)
                workspace.resizePanel(originalWidth+(root.dock==="right" ? -1 : 1)*(point.x-originX),originalHeight-(point.y-originY))
            }
        }
    }
    Rectangle {
        visible: !root.focusMode
        x: 0; y: parent.height-(t.target+17); width: parent.width; height: t.target+17
        color: t.surface
        Rectangle { width: parent.width; height: 1; color: t.line }
        RowLayout {
            anchors.fill: parent; anchors.margins: 7; spacing: 8
            SolumButton { theme: t; text: "Объекты"; iconName: "cube"; variant: "tab"; Layout.fillWidth: true; enabled: false }
            SolumButton { theme: t; text: "Материал"; iconName: "circle-half"; variant: "tab"; selected: root.panel!==5&&!root.graphMode; Layout.fillWidth: true; onClicked: {root.graphMode=false;workspace.selectPanel(0)} }
            SolumButton { objectName: "assetsButton"; theme: t; text: "Ассеты"; iconName: "folder-open"; variant: "tab"; selected: root.panel===5&&!root.graphMode; Layout.fillWidth: true; onClicked: {root.graphMode=false;workspace.selectPanel(5)} }
        }
    }
    SolumButton {
        objectName: "focusRestore"; visible: root.focusMode; z: 20
        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 8
        theme: t; text: "Показать UI"; iconName: "caret-right"; iconRotation: 180
        onClicked: root.focusMode=false
    }
}
