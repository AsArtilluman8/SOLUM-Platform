import QtQuick

Image {
    required property QtObject theme
    required property string name
    property bool accented: false
    property color ink: accented ? theme.accent : theme.text
    objectName: "icon:"+name
    width: 24
    height: 24
    // SVG rasterization must cover a 24dp icon on a high-density phone, not
    // stretch the old 48px backing image. Resource tiles set their own sizes.
    sourceSize: Qt.size(96,96)
    fillMode: Image.PreserveAspectFit
    smooth: true
    source: {
        let themed=typeof theme.iconSource==="function"?theme.iconSource(name,ink):""
        return themed||"assets/icons/"+(theme.light ? (accented ? "light-accent" : "light") : (accented ? "accent" : "dark"))+"/"+name+".svg"
    }
}
