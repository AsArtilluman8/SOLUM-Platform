import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: nodePalette
    required property QtObject theme
    property var catalogue: []
    property var nameForKind: function(kind){return "Без названия"}
    property string domainName: "VFX"
    signal chosen(string kind,string target)
    readonly property var groups: ({event:{title:"События",icon:"play"},function:{title:"Функции",icon:"bezier-curve"},flow:{title:"Поток",icon:"arrows-out-cardinal"},math:{title:"Математика",icon:"sliders-horizontal"},compare:{title:"Сравнения",icon:"circle-half"},variable:{title:"Переменные",icon:"stack"},value:{title:"Значения",icon:"palette"}})
    function group(kind){return ["Branch","Sequence","End","Root","Output"].includes(kind)?"flow":["Add","Subtract","Multiply"].includes(kind)?"math":["Less","Equal"].includes(kind)?"compare":["Read","Write"].includes(kind)?"variable":kind==="Call"?"function":"value"}
    function title(row){return row.label||nameForKind(row.kind)||"Без названия"}
    readonly property var rows: {
        let order=["event","function","flow","math","compare","variable","value"],query=search.text.trim().toLowerCase()
        return catalogue.filter(n=>n.creatable&&(n.kind+" "+(n.target||"")+" "+title(n)+" "+(n.aliases||[]).join(" ")).toLowerCase().indexOf(query)>=0).map(n=>Object.assign({},n,{category:n.category||group(n.kind)})).sort((a,b)=>order.indexOf(a.category)-order.indexOf(b.category)||title(a).localeCompare(title(b)))
    }
    objectName: "graphPalette"
    parent: theme.popupParent || Overlay.overlay
    scale: theme.popupScale
    transformOrigin: Popup.TopLeft
    width: parent?Math.min(350,parent.width-24):0; height: parent?Math.min(460,parent.height-24):0
    padding: 10; modal: true; focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    enter: Transition {}
    exit: Transition {}
    function openAtPoint(anchor,px,py) {
        let p=anchor.mapToItem(parent,px,py)
        x=Math.max(12,Math.min(p.x,parent.width-width-12));y=Math.max(12,Math.min(p.y,parent.height-height-12))
        search.text="";open()
    }
    onOpened: search.forceActiveFocus()
    background: Rectangle { color: nodePalette.theme.surface; border.color: nodePalette.theme.line; radius: nodePalette.theme.radius }
    contentItem: ColumnLayout {
        spacing: 7
        RowLayout {
            Layout.fillWidth: true
            Text { text: "Добавить ноду · "+nodePalette.domainName; color: nodePalette.theme.text; font.pixelSize: nodePalette.theme.fontSize; Layout.fillWidth: true }
            SolumButton { objectName: "graphPaletteClose"; theme: nodePalette.theme; text: "Отмена"; onClicked: nodePalette.close() }
        }
        SolumSearchField { id: search; objectName: "graphPaletteSearch"; theme: nodePalette.theme; Layout.fillWidth: true; horizontalAlignment: Text.AlignLeft; placeholderText: "Найти ноду"; maximumLength: 128 }
        ListView {
            id: list; objectName: "graphPaletteList"
            Layout.fillWidth: true; Layout.fillHeight: true; clip: true
            model: nodePalette.rows
            section.property: "category"
            section.delegate: Text { required property string section; width: list.width; height: 28; leftPadding: 8; verticalAlignment: Text.AlignVCenter; text: (nodePalette.groups[section]||{title:"Значения"}).title; color: nodePalette.theme.muted; font.pixelSize: 11; font.weight: Font.DemiBold }
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            delegate: SolumButton {
                required property var modelData
                objectName: "graphPalette:"+modelData.kind+(modelData.target?":"+modelData.target:"")
                width: list.width; implicitHeight: nodePalette.theme.target+8
                theme: nodePalette.theme; text: nodePalette.title(modelData); iconName: (nodePalette.groups[modelData.category]||{icon:"stack"}).icon; variant: "tab";leftAligned: true
                onClicked: {nodePalette.chosen(modelData.kind,modelData.target||"");nodePalette.close()}
            }
            Text { visible: list.count===0; width: parent.width; anchors.centerIn: parent; text: "Ничего не найдено\nИзмените запрос"; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter; color: nodePalette.theme.muted; font.pixelSize: nodePalette.theme.fontSize }
        }
    }
}
