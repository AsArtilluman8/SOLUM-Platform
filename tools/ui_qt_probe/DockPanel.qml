import QtQuick

Rectangle {
    required property QtObject theme
    required property QtObject windowState
    required property rect workArea
    visible: windowState.open
    x: windowState.effectiveDock==="right" ? workArea.x+workArea.width-width : workArea.x
    y: windowState.effectiveDock==="bottom" ? workArea.y+workArea.height-height : workArea.y
    width: windowState.effectiveDock==="bottom" ? workArea.width : windowState.panelWidth
    height: windowState.effectiveDock==="bottom" ? windowState.panelHeight : workArea.height
    radius: theme.radius
    border.color: theme.line; border.width: theme.borderWidth
    clip: true
    color: theme.surface
}
