import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: editor
    required property QtObject theme
    required property QtObject preferences
    property string scope: "component"
    property string targetId: "button"
    property string tokenId: "radius"
    property var elementChoices: []
    readonly property var typeChoices: [{id:"button",label:"Кнопки"},{id:"field",label:"Поля ввода"},{id:"slider",label:"Ползунки"},{id:"panel",label:"Панели"}]
    readonly property var targets: scope==="component"?typeChoices:elementChoices
    readonly property var descriptor: preferences.schema.find(d=>d.id===tokenId)||({id:"radius",type:"number",label:"Скругление",min:0,max:20,step:1,presentations:["number"]})
    readonly property var resolved: {let revision=preferences.styleRevision;return preferences.resolveStyle(scope==="component"?targetId:"",scope==="element"?targetId:"")}
    spacing: 8
    PropertyRow { theme: editor.theme; Layout.fillWidth: true; descriptor: ({id:"style.scope",label:"Область",type:"enum",choices:[{id:"component",label:"Все элементы типа"},{id:"element",label:"Отдельный элемент"}]});value: editor.scope
        onCommit: v=>{editor.scope=v;editor.targetId=editor.targets.length?editor.targets[0].id:""} }
    PropertyRow { theme: editor.theme; Layout.fillWidth: true; descriptor: ({id:"style.target",label:"Элемент",type:"enum",choices:editor.targets});value: editor.targetId;onCommit: v=>editor.targetId=v }
    PropertyRow { theme: editor.theme; Layout.fillWidth: true; descriptor: ({id:"style.token",label:"Свойство",type:"enum",choices:editor.preferences.schema.map(d=>({id:d.id,label:d.label}))});value: editor.tokenId;onCommit: v=>editor.tokenId=v }
    PropertyRow { theme: editor.theme; Layout.fillWidth: true; descriptor: editor.descriptor;value: editor.resolved[editor.tokenId];controlPrefix: "style:"
        commitValue: v=>editor.preferences.setStyle(editor.scope,editor.targetId,editor.tokenId,v);validationMessage: editor.preferences.message }
    SolumButton { theme: editor.theme; text: "Наследовать общее значение"; onClicked: editor.preferences.clearStyle(editor.scope,editor.targetId,editor.tokenId) }
}
