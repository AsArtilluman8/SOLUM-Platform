import QtQuick
import QtQuick.Controls
import ".."

// Shared presentation, supplied by ProjectSession in app or explicit preview fixtures.
Item {
    id: page
    property url logoSource
    property url backdropSource
    required property QtObject theme
    property var projects: []
    property bool runtimeMode: false
    property bool busy: false
    property bool canCreate: true
    property bool canReturn: false
    property bool hasMore: false
    property int projectCount: -1
    property real checkpointBytes: NaN
    property string listMessage: ""
    readonly property real headerExtent: height<500 ? 0 : 112
    function revealSearch(){if(search.activeFocus&&searchOpen)body.contentY=Math.max(0,Math.min(content.height-body.height,search.y-12))}
    property bool searchOpen: false
    property string query: ""
    signal newProjectRequested()
    signal continueRequested(var project)
    signal refreshRequested()
    signal moreRequested()
    signal returnRequested()
    readonly property var recent: projects.find(p=>p.recent)||projects[0]||null
    readonly property var otherProjects: projects.filter(p=>p!==recent && p.title.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()))
    readonly property bool recentVisible: recent!==null && recent.title.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())
    function dataSize(value){return !Number.isFinite(value)||value<0 ? "—" : value<1024 ? value+" Б" : value<1048576 ? (value/1024).toFixed(1).replace(".",",")+" КБ" : (value/1048576).toFixed(1).replace(".",",")+" МБ"}
    readonly property string totalSize: Number.isFinite(checkpointBytes) ? dataSize(checkpointBytes) : projects.some(p=>!Number.isFinite(p.sizeBytes)) ? "—" : dataSize(projects.reduce((s,p)=>s+p.sizeBytes,0))
    readonly property string countLabel: {
        const n=projectCount>=0 ? projectCount : projects.length, last=n%10, tail=n%100
        return n+" "+(last===1&&tail!==11 ? "проект" : last>=2&&last<=4&&(tail<12||tail>14) ? "проекта" : "проектов")
    }
    Rectangle { anchors.fill: parent; color: "#061724" }
    BrandHeader { width: parent.width; visible: page.headerExtent>0; theme: page.theme; logoSource: page.logoSource }
    Flickable {
        id: body; objectName: "homeScroll"
        x: 18; y: page.headerExtent; width: parent.width-36; height: Math.max(0,parent.height-y-64)
        onHeightChanged: Qt.callLater(page.revealSearch)
        contentHeight: content.height; clip: true; boundsBehavior: Flickable.StopAtBounds
        Column {
            id: content; width: body.width; spacing: 12
            Item {
                width: parent.width; height: width<300 ? 108 : 58
                LauncherText { y: 2; text: "Проекты"; color: "#f2f7fa"; font.pixelSize: 22; font.weight: Font.DemiBold }
                LauncherText { y: 33; text: page.countLabel+"  /  "+page.totalSize; color: "#a8bfca"; font.pixelSize: 11 }
                LauncherButton { objectName: page.runtimeMode ? "project.newFromHome" : "newProject"; anchors.right: parent.right; y: parent.width<300 ? 54 : 0; width: 146; theme: page.theme; primary: true; text: "Новый проект"; enabled: page.canCreate&&!page.busy; onClicked: page.newProjectRequested() }
            }
            AbstractButton {
                id: featured; objectName: page.runtimeMode&&page.recent ? "project.open:"+page.recent.key : "recentProject"
                enabled: !page.busy&&(!page.recent||page.recent.openable!==false)
                width: parent.width; height: 170; visible: page.recentVisible; activeFocusOnTab: true
                Accessible.name: page.recent ? "Продолжить проект «"+page.recent.title+"»" : ""
                onClicked: page.continueRequested(page.recent)
                background: Rectangle { radius: 6; color: featured.down ? "#183b4b" : "#102b3a"; border.width: featured.activeFocus ? 1.5 : .6; border.color: featured.activeFocus ? "#c7eff4" : "#385767" }
                contentItem: Item {
                    clip: true
                    Image { x: 2; y: 3; width: parent.width-4; height: 119; source: page.recent ? page.recent.image : ""; sourceSize: Qt.size(1200,600); fillMode: Image.PreserveAspectCrop }
                    Rectangle {x:2;y:3;width:parent.width-4;height:119;color:"#30071826"}
                    Rectangle { x: 1; y: 58; width: parent.width-2; height: 64
                        gradient: Gradient { GradientStop { position: 0; color: "#0010202b" } GradientStop { position: 1; color: "#f2091c29" } }
                    }
                    LauncherText { x: 14; y: 86; width:Math.max(0,parent.width-featuredMapBadge.width-40); text: page.recent ? page.recent.title : ""; color: "#ffffff"; font.pixelSize: 18; font.weight: Font.DemiBold; elide: Text.ElideRight }
                    Rectangle { id:featuredMapBadge;anchors.right: parent.right; anchors.rightMargin: 12; y: 87; width:Math.min(parent.width*.48,featuredMapType.implicitWidth+14); height: 20; radius: 3; color: "#bd102734"
                        LauncherText { id:featuredMapType;anchors.centerIn: parent;width:parent.width-10;elide:Text.ElideRight;text: page.recent ? page.recent.type : ""; color: "#d5edf4"; font.pixelSize: 10 }
                    }
                    LauncherText { x: 14; y: 132; text: page.recent ? page.recent.date : ""; color: "#b8cdd7"; font.pixelSize: 11 }
                    LauncherText { x: 14; y: 148; text: page.recent ? page.recent.size : ""; color: "#a8bfca"; font.pixelSize: 10 }
                    LauncherText { anchors.right: parent.right; anchors.rightMargin: 15; y: 137; text: featured.enabled ? "Продолжить" : "Недоступен"; color: featured.enabled ? "#e0edf3" : "#dfaca5"; font.pixelSize: 14; font.weight: Font.DemiBold; font.letterSpacing: .2 }
                }
            }
            Item {
                width: parent.width; height: 48
                LauncherText { anchors.verticalCenter: parent.verticalCenter; text: page.searchOpen ? "Найти проект" : "Другие проекты"; color: "#e5eff4"; font.pixelSize: 14; font.weight: Font.Medium }
                AbstractButton {
                    objectName: "searchToggle"; anchors.right: parent.right; width: 48; height: 48; activeFocusOnTab: true
                    Accessible.name: page.searchOpen ? "Закрыть поиск" : "Найти проект"
                    background: Rectangle { radius: 5; color: parent.down ? "#193c4b" : "transparent"; border.width: parent.activeFocus ? 1 : 0; border.color: "#c7eff4" }
                    contentItem: Item { Image { anchors.centerIn: parent; source: "assets/search-light.svg"; width: 21; height: 21; sourceSize: Qt.size(96,96) } }
                    onClicked: { page.searchOpen=!page.searchOpen; if(page.searchOpen) search.forceActiveFocus(); else {search.text=""; page.query=""} }
                }
            }
            TextField {
                id: search; objectName: "projectSearch"; visible: page.searchOpen; width: parent.width; height: 48
                placeholderText: "Название проекта"; placeholderTextColor: "#a8bfca"; color: "#f2f7fa"; font.pixelSize: 13
                leftPadding: 12; rightPadding: 12; selectByMouse: true
                onTextChanged: page.query=text
                onActiveFocusChanged: if(activeFocus)Qt.callLater(page.revealSearch)
                background: Rectangle { radius: 5; color: "#0e2837"; border.width: .7; border.color: search.activeFocus ? "#63b7c5" : "#385361" }
            }
            Grid {
                id: cards; objectName: "projectGrid"; width: parent.width; columns: 2; spacing: 12
                Repeater {
                    model: page.otherProjects
                    delegate: AbstractButton {
                        required property var modelData
                        required property int index
                        objectName: page.runtimeMode ? "project.open:"+modelData.key : "projectCard"+index
                        enabled: !page.busy&&modelData.openable!==false
                        width: (cards.width-12)/2; height: 148; activeFocusOnTab: true
                        Accessible.name: "Открыть проект «"+modelData.title+"»"
                        background: Rectangle { color: parent.down ? "#193c4b" : "#102b3a"; radius: 5; border.width: parent.activeFocus ? 1.5 : .6; border.color: parent.activeFocus ? "#c7eff4" : "#294553" }
                        contentItem: Item {
                            clip: true
                            Image { x: 2; y: 3; width: parent.width-4; height: 79; source: modelData.image||""; sourceSize: Qt.size(600,400); fillMode: Image.PreserveAspectCrop }
                            Rectangle {x:2;y:3;width:parent.width-4;height:79;color:"#30071826"}
                            LauncherText { x: 10; y: 91; width: parent.width-20; text: modelData.title; color: "#f2f7fa"; font.pixelSize: 13; font.weight: Font.Medium; elide: Text.ElideRight }
                            LauncherText { x: 10; y: 112; text: modelData.date.split(",")[0]; color: "#b2c8d2"; font.pixelSize: 10 }
                            LauncherText { x: 10; y: 129;width:Math.max(0,parent.width-projectSize.width-26);elide:Text.ElideRight;text: modelData.openable===false ? "Недоступен" : modelData.type; color: modelData.openable===false ? "#dfaca5" : "#94d3dc"; font.pixelSize: 10 }
                            LauncherText { id:projectSize;anchors.right: parent.right; anchors.rightMargin: 10; y: 129; text: modelData.size; color: "#b2c8d2"; font.pixelSize: 10 }
                        }
                        onClicked: page.continueRequested(modelData)
                    }
                }
            }
            LauncherText { visible: page.otherProjects.length===0 && !page.recentVisible; text: page.projects.length===0 ? "Пока нет проектов" : "Проекты не найдены"; color: "#b8cdd7"; font.pixelSize: 13; height: 48 }
            LauncherText { visible: page.listMessage!==""; width: parent.width; text: page.listMessage; color: "#dfaca5"; font.pixelSize: 12; wrapMode: Text.Wrap }
            Row { visible: page.runtimeMode; width: parent.width; spacing: 12
                LauncherButton { theme: page.theme; text: "Обновить"; width: (parent.width-12)/2; enabled: !page.busy; onClicked: page.refreshRequested() }
                LauncherButton { visible: page.hasMore; theme: page.theme; text: "Ещё"; width: (parent.width-12)/2; enabled: !page.busy; onClicked: page.moreRequested() }
            }
            LauncherButton { visible: page.canReturn; theme: page.theme; text: "Текущая сцена"; width: parent.width; onClicked: page.returnRequested() }
            Item { width: 1; height: 4 }
        }
    }
    Rectangle {
        x: 0; y: parent.height-58; width: parent.width; height: 58; color: "#091e2b"
        Rectangle { width: parent.width; height: .6; color: "#294553" }
        Item { x: 18; width: (parent.width-36)/2; height: 58
            Rectangle { anchors.horizontalCenter: parent.horizontalCenter; y: 0; width: 35; height: 1.5; color: "#57c0cd" }
            Image { anchors.horizontalCenter: parent.horizontalCenter; y: 9; source: "assets/projects-light.svg"; width: 23; height: 23; sourceSize: Qt.size(96,96) }
            LauncherText { anchors.horizontalCenter: parent.horizontalCenter; y: 35; text: "Проекты"; color: "#a2e6eb"; font.pixelSize: 10 }
        }
        Item { anchors.right: parent.right; anchors.rightMargin: 18; width: (parent.width-36)/2; height: 58; enabled: false
            Accessible.role: Accessible.Button; Accessible.name: "Аккаунт, пока недоступен"; Accessible.ignored: false
            Image { anchors.horizontalCenter: parent.horizontalCenter; y: 9; width: 22; height: 22; source: "assets/user-circle.svg"; sourceSize: Qt.size(96,96); opacity: .65 }
            LauncherText { anchors.horizontalCenter: parent.horizontalCenter; y: 35; text: "Аккаунт"; color: "#94aebd"; font.pixelSize: 10; opacity: .75 }
        }
    }
}
