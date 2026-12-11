import QtQuick
import QtQuick.Controls

// Common presentation and stable action IDs. Dispatch/availability belong to Main's
// existing adapters; this component never owns a scene, graph or history.
Item {
    id: chromeMenus
    required property QtObject theme
    required property var entriesFor
    signal actionRequested(string actionId)
    readonly property bool opened: categoryPopup.opened || commandPopup.opened
    function openCategory(category, anchor) {
        commandPopup.entries=entriesFor(category)
        commandPopup.openAt(anchor)
    }
    function openRoot(anchor) { categoryPopup.openAt(anchor) }
    ActionMenu {
        id: categoryPopup; theme: chromeMenus.theme; controlPrefix: "editorCategories"
        entries: [
            {id:"file",label:"Файл",icon:"folder-open"},
            {id:"edit",label:"Правка",icon:"sliders-horizontal"},
            {id:"view",label:"Вид",icon:"eye"},
            {id:"window",label:"Окно",icon:"stack"}
        ]
        onActionTriggered: actionId=>chromeMenus.openCategory(actionId,chromeMenus)
    }
    ActionMenu {
        id: commandPopup; theme: chromeMenus.theme; controlPrefix: "editorCommand"
        onActionTriggered: actionId=>chromeMenus.actionRequested(actionId)
    }
}
