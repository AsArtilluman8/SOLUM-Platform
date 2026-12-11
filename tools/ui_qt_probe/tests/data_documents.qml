import QtQuick
import QtQuick.Window
import ".." as Ui

Window {
    id: host
    visible: true; width: 360; height: 640
    property int stage: 0
    property int checks: 0
    property var saved: ({})
    function check(value, name) {
        if (!value) { console.error("DATA_DOCUMENT_FAIL="+name); Qt.exit(1); throw new Error(name) }
        checks++
    }
    QtObject {
        id: skin
        readonly property color text: "#e9edf1"
        readonly property color muted: "#a1abb5"
        readonly property color line: "#3b4852"
        readonly property color selection: "#294558"
        readonly property int target: 36
        readonly property int spacing: 8
        readonly property int fontSize: 13
        readonly property int fontWeight: 400
    }
    Ui.DataDocumentList {
        id: view; anchors.fill: parent; theme: skin; kind: "ENUM"
        rows: [{id:"ready",label:"Готов",typeLabel:"",valueText:"0"},
               {id:"active",label:"Active",typeLabel:"",valueText:"1"}]
    }
    Timer {
        interval: 100; running: true; repeat: true
        onTriggered: {
            if (host.stage===0) {
                host.check(view.supported && view.rowCount===2,"enum rows")
                view.kind="STRUCTURE"
                view.rows=[{id:"damage",label:"Урон",typeLabel:"Integer",valueText:"25"},
                           {id:"enabled",label:"Активен",typeLabel:"Boolean",valueText:"true"}]
            } else if (host.stage===1) {
                host.check(view.rowCount===2 && view.rows[0].id==="damage","structure rows")
                view.kind="DATA_TABLE";view.selectedRowId="fire"
                view.rows=[{id:"fire",label:"Fire",typeLabel:"Spell",valueText:"25"}]
                host.saved=view.viewState();host.width=800;host.height=360
            } else if (host.stage===2) {
                host.check(view.supported && view.width===800 && view.height===360,"landscape bounds")
                host.check(view.selectedRowId==="fire" && view.rows[0].valueText==="25","rotation retains data/selection")
                host.check(view.restoreView(host.saved),"restore view state")
                host.check(!view.restoreView({selectedRowId:"fire",scrollY:NaN}),"invalid restore rejected")
                let rows=[];for(let i=0;i<10000;i++)rows.push({id:"row"+i,label:"Row "+i,typeLabel:"Spell",valueText:"25"})
                view.rows=rows
            } else if (host.stage===3) {
                let list=view.children[0]
                host.check(list.count===10000,"large input list")
                host.check(list.contentItem.children.length<100,"delegates virtualized, not ten thousand controls")
                host.check(list.orientation===ListView.Vertical,"vertical rows")
                view.kind="UNKNOWN"
            } else {
                host.check(!view.supported && view.rowCount===0,"unknown document not treated as enum")
                console.log("DATA_DOCUMENT_CHECKS="+host.checks+" PASS")
                Qt.quit()
            }
            host.stage++
        }
    }
}
