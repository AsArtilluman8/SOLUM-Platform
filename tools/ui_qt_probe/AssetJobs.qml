import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// UI over the transport's bounded queue. Does not own import execution or retries.
Dialog {
    id: jobsDialog
    required property QtObject theme
    required property QtObject assetOwner
    objectName: "assetJobsDialog"
    parent: Overlay.overlay
    width: Math.min(440,parent.width-24); height: Math.min(540,parent.height-40)
    x: Math.round((parent.width-width)/2); y: Math.round((parent.height-height)/2)
    modal: true; focus: true; padding: 12
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    enter: Transition {}
    exit: Transition {}
    function stateLabel(state) {
        return ({QUEUED:"В очереди",RUNNING:"Импорт выполняется",DONE:"Импорт завершён",FAILED:"Импорт не подтверждён",BLOCKED:"Нужна проверка реестра",CANCELLED:"Отменён до запуска"})[state] || "Неизвестное состояние: "+state
    }
    background: Rectangle { color: jobsDialog.theme.surface; border.color: jobsDialog.theme.line; radius: jobsDialog.theme.radius }
    contentItem: ColumnLayout {
        spacing: 8
        RowLayout {
            Layout.fillWidth: true
            Text { text: "Задачи импорта"; color: jobsDialog.theme.text; font.pixelSize: jobsDialog.theme.fontSize+1; font.weight: Font.DemiBold; Layout.fillWidth: true }
            SolumButton { objectName: "jobsClose"; theme: jobsDialog.theme; text: "Закрыть"; onClicked: jobsDialog.close() }
        }
        RowLayout {
            Layout.fillWidth: true
            BusyIndicator { running: jobsDialog.visible&&jobsDialog.assetOwner.busy; visible: running; Layout.preferredWidth: 24; Layout.preferredHeight: 24 }
            Text { Layout.fillWidth: true; text: jobsDialog.assetOwner.busy?"Операция выполняется · точный прогресс недоступен":"Нет активной операции"; color: jobsDialog.theme.muted; font.pixelSize: jobsDialog.theme.fontSize-1; wrapMode: Text.WordWrap }
        }
        ListView {
            objectName: "jobsList"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 6
            model: jobsDialog.assetOwner.jobs.filter(job=>job.project===jobsDialog.assetOwner.project)
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            delegate: Rectangle {
                id: jobRow
                required property var modelData
                width: ListView.view.width; height: jobContent.implicitHeight+16
                radius: jobsDialog.theme.radius; color: jobsDialog.theme.field
                ColumnLayout {
                    id: jobContent; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 8; spacing: 5
                    Text { Layout.fillWidth: true; text: jobRow.modelData.source; color: jobsDialog.theme.text; font.pixelSize: jobsDialog.theme.fontSize; elide: Text.ElideMiddle }
                    Text { objectName: "jobState:"+jobRow.modelData.id; Layout.fillWidth: true; text: jobsDialog.stateLabel(jobRow.modelData.state); color: jobRow.modelData.state==="FAILED"||jobRow.modelData.state==="BLOCKED"?"#efb299":jobsDialog.theme.muted; font.pixelSize: jobsDialog.theme.fontSize-1; wrapMode: Text.WordWrap }
                    Text { visible: Boolean(jobRow.modelData.reason); Layout.fillWidth: true; text: "Код: "+jobRow.modelData.reason; color: jobsDialog.theme.muted; font.pixelSize: jobsDialog.theme.fontSize-2; wrapMode: Text.WrapAnywhere }
                    Text { visible: jobRow.modelData.state==="RUNNING"; Layout.fillWidth: true; text: "Запись уже началась. Безопасная отмена недоступна."; color: jobsDialog.theme.muted; font.pixelSize: jobsDialog.theme.fontSize-2; wrapMode: Text.WordWrap }
                    SolumButton { objectName: "jobCancel:"+jobRow.modelData.id; visible: jobRow.modelData.state==="QUEUED"; theme: jobsDialog.theme; text: "Отменить до запуска"; onClicked: jobsDialog.assetOwner.cancelQueued(jobRow.modelData.id) }
                }
            }
            Text { visible: parent.count===0; anchors.centerIn: parent; width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; text: "Задач пока нет\nВыберите исходный файл для импорта"; color: jobsDialog.theme.muted; font.pixelSize: jobsDialog.theme.fontSize }
        }
        Text { Layout.fillWidth: true; text: jobsDialog.assetOwner.message; wrapMode: Text.WordWrap; color: jobsDialog.theme.muted; font.pixelSize: jobsDialog.theme.fontSize-1 }
        SolumButton { objectName: "jobsRefresh"; theme: jobsDialog.theme; text: "Обновить реестр"; iconName: "arrow-clockwise"; Layout.fillWidth: true; enabled: jobsDialog.assetOwner.available&&!jobsDialog.assetOwner.busy; onClicked: jobsDialog.assetOwner.refresh() }
        Text { Layout.fillWidth: true; text: "Закрытие окна не отменяет импорт. Автоповторов нет."; color: jobsDialog.theme.muted; font.pixelSize: jobsDialog.theme.fontSize-2; wrapMode: Text.WordWrap }
    }
}
