import QtQuick

Canvas {
    property int cellSize: 7
    property real cornerRadius: 0
    onCornerRadiusChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        let c=getContext("2d")
        c.clearRect(0,0,width,height)
        let r=Math.min(cornerRadius,width/2,height/2)
        c.save();c.beginPath();c.moveTo(r,0);c.lineTo(width-r,0)
        c.quadraticCurveTo(width,0,width,r);c.lineTo(width,height-r)
        c.quadraticCurveTo(width,height,width-r,height);c.lineTo(r,height)
        c.quadraticCurveTo(0,height,0,height-r);c.lineTo(0,r)
        c.quadraticCurveTo(0,0,r,0);c.closePath();c.clip()
        for(let y=0;y<height;y+=cellSize)
            for(let x=0;x<width;x+=cellSize) {
                c.fillStyle=((x/cellSize+y/cellSize)%2) ? "#6a7a82" : "#a7b3b8"
                c.fillRect(x,y,cellSize,cellSize)
            }
        c.restore()
    }
}
