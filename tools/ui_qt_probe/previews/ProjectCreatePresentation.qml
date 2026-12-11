import QtQuick
import QtQuick.Controls
import ".."

Item {
    id: page
    property url logoSource
    property url backdropSource
    required property QtObject theme
    property string projectName: "Моя игра"
    property int selectedKind: 0
    property bool runtimeMode: false
    property bool busy: false
    property bool allowEmpty: true
    property bool allowScene: true
    property string startMapProfile: "empty"
    property url sceneImage: "../assets/brand/project-alpine-concept.png"
    property string feedback: ""
    readonly property real headerExtent: height<500 ? 0 : 112
    function revealName(){if(nameField.activeFocus)body.contentY=Math.max(0,Math.min(fields.height-body.height,nameField.mapToItem(fields,0,0).y-8))}
    readonly property bool validName: projectName.trim().length>0 && !/[\\/:*?"<>|]/.test(projectName)
    signal backRequested()
    signal createRequested(string name, string kind)
    Rectangle { anchors.fill: parent; color: "#061724" }
    BrandHeader { width: parent.width; visible: page.headerExtent>0; theme: page.theme; logoSource: page.logoSource }
    AbstractButton {
        objectName: "createBack"; x: 6; y: page.headerExtent-2; width: 48; height: 48; activeFocusOnTab: true
        Accessible.name: "Назад к проектам"
        background: Rectangle { radius: 5; color: parent.down ? "#193c4b" : "transparent"; border.width: parent.activeFocus ? 1 : 0; border.color: "#c7eff4" }
        contentItem: Item { Image { anchors.centerIn: parent; source: "assets/back-light.svg"; width: 21; height: 21; sourceSize: Qt.size(96,96) } }
        onClicked: page.backRequested()
    }
    LauncherText { x: 54; y: page.headerExtent+8; width: parent.width-72; elide: Text.ElideRight; text: "Новый проект"; color: "#f2f7fa"; font.pixelSize: 21; font.weight: Font.DemiBold }
    Flickable {
        id: body; objectName: "createScroll"
        x: 18; y: page.headerExtent+58; width: parent.width-36; height: Math.max(0,parent.height-y-86)
        onHeightChanged: Qt.callLater(page.revealName)
        contentHeight: fields.height; clip: true; boundsBehavior: Flickable.StopAtBounds
        Column {
            id: fields; width: body.width; spacing: 16
            Row {
                width: parent.width; spacing: 12
                Repeater {
                    model: [{title:"Новая карта",kind:"empty"},{title:"Из текущей сцены",kind:"scene"}]
                    delegate: AbstractButton {
                        id: choice
                        required property var modelData
                        required property int index
                        objectName: "projectKind"+index
                        enabled: !page.busy&&(index===0 ? page.allowEmpty : page.allowScene)
                        opacity: enabled ? 1 : .4
                        width: (fields.width-12)/2; height: 125; activeFocusOnTab: true
                        Accessible.role: Accessible.RadioButton; Accessible.name: modelData.title
                        Accessible.checked: page.selectedKind===index
                        onClicked: page.selectedKind=index
                        background: Rectangle { radius: 5; color: "#102b3a"; border.width: choice.activeFocus ? 1.5 : .75; border.color: choice.activeFocus ? "#d4f4fa" : page.selectedKind===choice.index ? "#62becb" : "#294553" }
                        contentItem: Item {
                            clip: true
                            Image { x: 2; y: 3; width: parent.width-4; height: 81; source: choice.index===0 ? "../assets/brand/project-alpine-concept.png" : page.sceneImage; fillMode: Image.PreserveAspectCrop; sourceSize: Qt.size(600,340) }
                            Rectangle{x:2;y:3;width:parent.width-4;height:81;color:"#30071826"}
                            Rectangle { anchors.right: parent.right; anchors.rightMargin: 9; y: 9; width: 18; height: 18; radius: 9; color: page.selectedKind===choice.index ? "#277b8d" : "#ca122b38"; border.width: .8; border.color: "#c0e3ed"
                                SolumIcon { anchors.centerIn: parent; theme: page.theme; name: "check"; width: 12; height: 12; ink: "#ffffff"; visible: page.selectedKind===choice.index }
                            }
                            LauncherText { x: 10; y: 97; width: parent.width-20; text: choice.modelData.title; color: "#f2f7fa"; font.pixelSize: 12; font.weight: Font.Medium; elide: Text.ElideRight }
                        }
                    }
                }
            }
            Column {
                width: parent.width; spacing: 8
                Column {
                    width:parent.width;spacing:8;visible:page.selectedKind===0
                    LauncherText { text:"Стартовая карта";color:"#c2d6e0";font.pixelSize:12 }
                    ComboBox {
                        id:mapChoice;objectName:"project.startMap";width:parent.width;height:48;enabled:!page.busy
                        model:[{id:"empty",label:"Пустая карта"},{id:"meadow",label:"Meadow"}];textRole:"label";valueRole:"id"
                        currentIndex:page.startMapProfile==="meadow"?1:0
                        onActivated:page.startMapProfile=model[currentIndex].id
                        contentItem:LauncherText{text:mapChoice.displayText;color:"#ffffff";font.pixelSize:14;leftPadding:12;verticalAlignment:Text.AlignVCenter}
                        background:Rectangle{color:"#102b3a";radius:5;border.width:.7;border.color:mapChoice.activeFocus?"#63b7c5":"#385361"}
                        indicator:SolumIcon{theme:page.theme;name:"caret-down";width:18;height:18;x:parent.width-width-12;y:(parent.height-height)/2}
                        delegate:ItemDelegate{width:mapChoice.width;height:48;required property var modelData
                            contentItem:LauncherText{text:modelData.label;color:"#f2f7fa";font.pixelSize:14;verticalAlignment:Text.AlignVCenter}
                            background:Rectangle{color:parent.highlighted?"#193c4b":"#102b3a"}}
                        popup:Popup{scale:page.theme.popupScale;transformOrigin:Popup.TopLeft;y:mapChoice.height+4;width:mapChoice.width;padding:4;implicitHeight:contentItem.implicitHeight+8
                            contentItem:ListView{implicitHeight:96;model:mapChoice.popup.visible?mapChoice.delegateModel:null;clip:true}
                            background:Rectangle{color:"#102b3a";radius:5;border.color:"#385361"}}
                    }
                }
                LauncherText { text: "Название проекта"; color: "#c2d6e0"; font.pixelSize: 12 }
                TextField {
                    id: nameField; objectName: page.runtimeMode ? "project.name" : "projectName"; width: parent.width; height: 48; enabled: !page.busy
                    text: page.projectName; onTextChanged: page.projectName=text
                    onActiveFocusChanged: if(activeFocus)Qt.callLater(page.revealName)
                    placeholderText: "Название"; placeholderTextColor: "#a8bfca"; color: "#ffffff"; font.family: "Exo 2"; font.pixelSize: 14
                    leftPadding: 12; rightPadding: 12; selectByMouse: true; maximumLength: 80
                    Accessible.name: "Название проекта"
                    background: Rectangle { radius: 5; color: "#102b3a"; border.width: nameField.activeFocus ? 1 : .7; border.color: !page.validName ? "#d58b85" : nameField.activeFocus ? "#63b7c5" : "#385361" }
                }
                LauncherText { visible: !page.validName; width: parent.width; text: page.projectName.trim().length===0 ? "Укажите название проекта" : "Уберите символы / \\ : * ? \" < > |"; color: "#edb2aa"; font.pixelSize: 11; wrapMode: Text.Wrap }
            }
            Column {
                width: parent.width; spacing: 8
                LauncherText { text: "Расположение"; color: "#c2d6e0"; font.pixelSize: 12 }
                Rectangle {
                    width: parent.width; height: 52; radius: 5; color: "#0c2331"; border.width: .6; border.color: "#294553"
                    SolumIcon { x: 12; y: 11; theme: page.theme; name: "folder-faceted-contents"; ink: "#278f9c"; width: 32; height: 30; sourceSize: Qt.size(192,180) }
                    LauncherText { x: 56; anchors.verticalCenter: parent.verticalCenter; width: parent.width-68; text: "SOLUM / Projects"; color: "#e2edf3"; font.pixelSize: 13; elide: Text.ElideMiddle }
                }
            }
            Item {
                width: parent.width; height: 32
                LauncherText { anchors.verticalCenter: parent.verticalCenter; text: "Платформа"; color: "#a8bfca"; font.pixelSize: 12 }
                LauncherText { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: "Android"; color: "#e2edf3"; font.pixelSize: 12 }
            }
            LauncherText { width: parent.width; visible: page.feedback!==""; text: page.feedback; color: "#dfaca5"; font.pixelSize: 12; wrapMode: Text.Wrap }
            Item { width: 1; height: 4 }
        }
    }
    Rectangle { x: 18; y: parent.height-80; width: parent.width-36; height: .6; color: "#294553" }
    Row {
        x: 18; y: parent.height-68; width: parent.width-36; spacing: 12
        LauncherButton { objectName: "createCancel"; theme: page.theme; text: "Отмена"; width: 92; onClicked: page.backRequested() }
        LauncherButton { objectName: page.runtimeMode ? "project.create" : "createConfirm"; theme: page.theme; primary: true; text: "Создать проект"; width: parent.width-104; enabled: !page.busy&&page.validName&&(page.selectedKind===0 ? page.allowEmpty : page.allowScene); onClicked: page.createRequested(page.projectName.trim(), page.selectedKind===0 ? "empty" : "scene") }
    }
}
