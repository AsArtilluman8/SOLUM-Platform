import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: row
    required property QtObject theme
    required property var descriptor
    required property var value
    property string controlPrefix: "property:"
    property string presentation: descriptor.defaultPresentation||(descriptor.type==="number"?"number":descriptor.presentations&&descriptor.presentations.length?descriptor.presentations[0]:"auto")
    readonly property string kind: descriptor.type||"unsupported"
    readonly property bool available: value!==undefined&&value!==null
    readonly property bool supported: ["number","color","text","bool","enum","asset","vector3"].indexOf(kind)>=0
    readonly property bool locked: Boolean(descriptor.readOnly)||!available||!supported
    readonly property bool isChoice: kind==="enum"||kind==="asset"
    property string errorMessage: ""
    property string validationMessage: ""
    property var commitValue: null
    property bool deferNumberGesture: false
    signal commit(var nextValue)
    function apply(v){if(typeof commitValue==="function")return commitValue(v);commit(v);return true}
    function openColor(){
        const captured=descriptor.id
        let callback=v=>{
            if(row.descriptor.id!==captured||row.locked)return {accepted:false,message:"Параметр изменился. Откройте его заново"}
            return row.apply(v)===false?{accepted:false,message:row.validationMessage||"Цвет не применён"}:true
        }
        if(theme.colorPicker)theme.colorPicker.edit(value,descriptor.alphaAllowed!==false,callback,descriptor.label)
        else {let picker=localColor.createObject(row);picker.edit(value,descriptor.alphaAllowed!==false,callback,descriptor.label)}
    }
    spacing: 5
    objectName: "row:"+descriptor.id
    RowLayout {
        Layout.fillWidth: true;spacing: 6
        Text { text: row.descriptor.label;color: row.theme.text;font.pixelSize: row.theme.fontSize;font.weight: row.theme.fontWeight;Layout.fillWidth: true;Layout.minimumWidth: 0;wrapMode: Text.WordWrap }
        Loader {
            visible: ["number","color","bool"].indexOf(row.kind)>=0
            active: visible&&row.visible
            Layout.preferredWidth: row.kind==="number"?144:row.kind==="color"?160:44
            Layout.minimumWidth: 0
            Layout.preferredHeight: row.theme.target
            sourceComponent: row.kind==="number"?numberControl:row.kind==="color"?colorControl:row.presentation==="check"?checkControl:toggleControl
        }
        Text { visible: row.kind==="number"&&Boolean(row.descriptor.unit);text: row.descriptor.unit||"";color: row.theme.muted;font.pixelSize: 11 }
        SolumButton {
            visible: Boolean(row.descriptor.presentations&&row.descriptor.presentations.length>1)
            objectName: "presentation:"+row.descriptor.id
            theme: row.theme;iconOnly: true;iconName: "sliders-horizontal"
            text: row.kind==="bool"?(row.presentation==="check"?"Переключатель":"Флажок"):(row.presentation==="number"?"Ползунок":"Число")
            onClicked: row.presentation=row.presentation===row.descriptor.presentations[0]?row.descriptor.presentations[1]:row.descriptor.presentations[0]
        }
    }
    Loader {
        visible: row.kind==="text"||row.isChoice||row.kind==="vector3"||row.kind==="number"&&row.presentation!=="number"
        active: visible&&row.visible
        Layout.fillWidth: true;Layout.preferredHeight: item?item.implicitHeight:0
        sourceComponent: row.kind==="text"?textControl:row.isChoice?choiceControl:row.kind==="vector3"?vectorControl:sliderControl
    }
    Text {
        visible: row.locked
        text: !row.supported?"Тип редактора не поддерживается":!row.available?"Значение недоступно":row.descriptor.readOnlyReason||"Только чтение"
        color: row.theme.muted;font.pixelSize: 11;Layout.fillWidth: true;wrapMode: Text.WordWrap
    }
    Text { visible: row.errorMessage!=="";text: row.errorMessage;color: "#e78b9b";font.pixelSize: 12;wrapMode: Text.WordWrap;Layout.fillWidth: true }
    Component { id: numberControl
        NumberEditor {
            theme: row.theme;enabled: !row.locked;propertyKey: row.descriptor.id;deferGesture: row.deferNumberGesture;controlPrefix: row.controlPrefix
            value: row.available?Number(row.value):0
            minimum: typeof row.descriptor.min==="number"?row.descriptor.min:0
            maximum: typeof row.descriptor.max==="number"?row.descriptor.max:1
            step: row.descriptor.step||0
            scrubRate: row.descriptor.scrubRate||0
            sensitivity: row.descriptor.scrubSensitivity||1
            fieldObjectName: row.controlPrefix+row.descriptor.id+":field"
            onEditRequested: (key,v)=>{if(key===row.descriptor.id&&!row.locked)row.apply(v)}
        }
    }
    Component { id: colorControl
        RowLayout { spacing: 6
            ValueField { id: hex;objectName: row.controlPrefix+row.descriptor.id+":field";theme: row.theme;readOnly: row.locked;Layout.fillWidth: true;font.pixelSize: row.theme.fontSize-1
                Binding { target: hex;property: "text";when: !hex.activeFocus;value: row.available?String(row.value).toUpperCase():"" }
                onEditingFinished: {if(!row.locked)row.apply(text);focus=false}
            }
            ColorSwatch { objectName: "swatch:"+row.descriptor.id;theme: row.theme;sampleColor: row.available?row.value:"transparent";Layout.preferredWidth: 30;Layout.preferredHeight: 30
                MouseArea { anchors.fill: parent;enabled: !row.locked;onClicked: row.openColor() }
            }
        }
    }
    Component { id: toggleControl
        Switch { id: toggle;objectName: row.controlPrefix+row.descriptor.id+":switch";enabled: !row.locked;checked: row.available?Boolean(row.value):false;onToggled: row.apply(checked);implicitWidth: 44;implicitHeight: row.theme.target;Accessible.name: row.descriptor.label
            indicator: Rectangle { implicitWidth: 38;implicitHeight: 22;radius: 11;x: 3;y: (parent.height-height)/2;color: toggle.checked?row.theme.selection:row.theme.field;border.color: row.theme.line
                Rectangle { x: toggle.checked?18:2;y: 2;width: 18;height: 18;radius: 9;color: toggle.checked?row.theme.accent:row.theme.muted }
            }
            contentItem: Item {}
        }
    }
    Component { id: checkControl
        CheckBox { id: check;objectName: row.controlPrefix+row.descriptor.id+":check";enabled: !row.locked;checked: row.available?Boolean(row.value):false;onToggled: row.apply(checked);implicitWidth: 34;implicitHeight: row.theme.target;Accessible.name: row.descriptor.label
            indicator: Rectangle { implicitWidth: 22;implicitHeight: 22;radius: 4;x: 6;y: (parent.height-height)/2;color: check.checked?row.theme.selection:row.theme.field;border.color: row.theme.line
                SolumIcon { visible: check.checked;anchors.centerIn: parent;theme: row.theme;name: "check";accented: true;width: 18;height: 18 }
            }
            contentItem: Item {}
        }
    }
    Component { id: textControl
        ValueField { id: field;objectName: row.controlPrefix+row.descriptor.id+":field";theme: row.theme;readOnly: row.locked;horizontalAlignment: Text.AlignLeft
            Binding { target: field;property: "text";when: !field.activeFocus;value: row.available?String(row.value):"" }
            onEditingFinished: {if(!row.locked)row.apply(text);focus=false}
        }
    }
    Component { id: sliderControl
        SolumSlider { objectName: row.controlPrefix+row.descriptor.id;theme: row.theme;enabled: !row.locked
            from: typeof row.descriptor.min==="number"?row.descriptor.min:0;to: typeof row.descriptor.max==="number"?row.descriptor.max:1;stepSize: row.descriptor.step||0;value: row.available?Number(row.value):0;onMoved: row.apply(value)
        }
    }
    Component { id: choiceControl
        ComboBox { id: choice;objectName: row.controlPrefix+row.descriptor.id+":choice";enabled: !row.locked;implicitHeight: row.theme.target
            model: row.descriptor.choices||[];textRole: "label";valueRole: "id"
            currentIndex: {let options=row.descriptor.choices||[];for(let i=0;i<options.length;i++)if(options[i].id===row.value)return i;return -1}
            onActivated: row.apply(row.descriptor.choices[currentIndex].id)
            contentItem: Text { text: choice.displayText;color: row.theme.text;font.pixelSize: row.theme.fontSize;verticalAlignment: Text.AlignVCenter;leftPadding: 10;rightPadding: 32;elide: Text.ElideRight }
            indicator: SolumIcon { theme: row.theme;name: "caret-down";x: choice.width-width-10;y: (choice.height-height)/2;width: 18;height: 18 }
            background: Rectangle { radius: row.theme.radius;color: row.theme.field;border.color: choice.activeFocus?row.theme.accent:row.theme.line;border.width: row.theme.borderWidth }
            delegate: ItemDelegate { id: option;required property var modelData;required property int index;width: choice.width;height: row.theme.target;highlighted: choice.highlightedIndex===index
                contentItem: Text { text: option.modelData.label;color: row.theme.text;font.pixelSize: row.theme.fontSize;verticalAlignment: Text.AlignVCenter }
                background: Rectangle { color: option.highlighted?row.theme.selection:row.theme.surface }
            }
            popup: Popup { scale: row.theme.popupScale;transformOrigin: Popup.TopLeft;y: choice.height+4;width: choice.width;padding: 4;implicitHeight: Math.min(contentItem.implicitHeight+8,row.theme.popupParent?row.theme.popupParent.height*.6:360)
                contentItem: ListView { implicitHeight: contentHeight;model: choice.popup.visible?choice.delegateModel:null;clip: true;ScrollBar.vertical: ScrollBar {} }
                background: Rectangle { color: row.theme.surface;radius: row.theme.radius;border.color: row.theme.line }
            }
        }
    }
    Component { id: vectorControl
        RowLayout { spacing: 8
            Repeater { model: 3
                ColumnLayout { required property int index;Layout.fillWidth: true;spacing: 3
                    Text { text: ["X","Y","Z"][parent.index];color: ["#e58b8b","#97cda4","#8cbcf0"][parent.index];font.pixelSize: 11 }
                    ValueField { id: axis;theme: row.theme;readOnly: row.locked;Layout.fillWidth: true;Layout.preferredWidth: 80;objectName: row.controlPrefix+row.descriptor.id+":axis"+parent.index
                        Binding { target: axis;property: "text";when: !axis.activeFocus;value: row.value?String(row.value[axis.parent.index]):"" }
                        onEditingFinished: {if(!row.locked){let next=[Number(row.value[0]),Number(row.value[1]),Number(row.value[2])];next[parent.index]=Number(text);row.apply(next)}focus=false}
                    }
                }
            }
        }
    }
    Component { id: localColor;ColorEditor { theme: row.theme;onClosed: Qt.callLater(destroy) } }
}
