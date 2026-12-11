import QtQuick
import QtQuick.Window
import ".." as Ui
Window {
    id: host; visible: true; width: 360; height: 640
    property int step: 0
    property int checks: 0
    readonly property real baselineRadius: uiPrefs.values.radius
    function check(ok,name) {if(!ok){console.error("STYLE_QML_FAIL="+name);Qt.exit(1);throw new Error(name)}checks++}
    Ui.Theme { id: skin }
    Column {
        width: parent.width; spacing: 8
        Ui.SolumButton { id: save; objectName: "file.save"; theme: skin; text: "Сохранить" }
        Ui.SolumButton { id: open; objectName: "file.open"; theme: skin; text: "Открыть" }
        Ui.ValueField { id: field; objectName: "object.name"; theme: skin; text: "Имя" }
        Ui.SolumSlider { id: slider; objectName: "object.opacity"; theme: skin }
    }
    Timer {
        interval: 80; running: true; repeat: true
        onTriggered: {
            if(host.step===0) {
                host.check(save.background.radius===host.baselineRadius,"baseline")
                host.check(uiPrefs.setStyle("component","button","radius",10),"set component")
            } else if(host.step===1) {
                host.check(save.background.radius===10 && open.background.radius===10,"all buttons live")
                host.check(field.background.radius===host.baselineRadius,"field not changed")
                host.check(uiPrefs.setStyle("element","file.save","radius",1),"set one button")
                uiPrefs.setStyle("element","file.save","fontSize",16)
            } else if(host.step===2) {
                host.check(save.background.radius===1 && open.background.radius===10,"element isolated")
                host.check(save.font.pixelSize===15 && open.font.pixelSize===12,"element font live")
                uiPrefs.setValue("fontSize",14)
            } else if(host.step===3) {
                host.check(save.font.pixelSize===15 && open.font.pixelSize===13,"global preserves element override")
                uiPrefs.clearStyle("element","file.save","fontSize")
                uiPrefs.clearStyle("element","file.save","radius")
                uiPrefs.setStyle("component","field","radius",8)
                uiPrefs.setStyle("element","object.opacity","controlHeight",44)
            } else {
                host.check(save.font.pixelSize===13 && save.background.radius===10,"clear resumes inheritance")
                host.check(field.background.radius===8 && open.background.radius===10,"field kind live")
                host.check(slider.implicitHeight===44 && open.implicitHeight===uiPrefs.values.controlHeight && open.implicitHeight!==44,"slider isolated")
                console.log("STYLE_QML_CHECKS="+checks+" PASS");Qt.quit()
            }
            host.step++
        }
    }
}
