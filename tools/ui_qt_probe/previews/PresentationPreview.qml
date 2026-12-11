import QtQuick
import ".."

Item {
    id: root
    property real previewTime: 0
    property string projectStep: previewMode==="home" ? "home" : "create"
    property string lastOpenedProject: ""
    property string lastCreateName: ""
    readonly property bool loadingMode: previewMode==="loading" || previewMode==="loading-still"
    readonly property real scaleFactor: loadingMode ? width/360 : 1
    Item {
        width:root.loadingMode ? 360 : root.width;height:root.height/root.scaleFactor;scale:root.scaleFactor;transformOrigin:Item.TopLeft
        Theme { id:skin;preferences:uiPrefs;popupParent:parent }
        LoadingPresentation {
            anchors.fill:parent;visible:previewMode==="loading" || previewMode==="loading-still";logoSource:previewLogo;theme:skin
            progress:Math.min(1,root.previewTime/12.5)
            spinnerAngle:root.previewTime*240
            rows:{const titles=["Открываем рабочую сессию","Проверяем данные проекта","Подключаем ресурсы","Подготавливаем пространство"]
                let active=Math.min(4,Math.floor(root.previewTime/3.125))
                return titles.slice(0,Math.min(4,active+1)).map((title,i)=>({title:title,state:i<active?"done":"active",opacity:i<active?1:Math.min(1,(root.previewTime-i*3.125)*3)}))}
        }
        ProjectCreatePresentation { objectName:"createPage";anchors.fill:parent;visible:(previewMode==="create"||previewMode==="home")&&root.projectStep==="create";logoSource:previewLogo;backdropSource:previewBackdrop;theme:skin;onBackRequested:root.projectStep="home";onCreateRequested:(name,kind)=>{root.lastCreateName=name} }
        ProjectHomePresentation {
            objectName:"homePage"
            anchors.fill:parent;visible:(previewMode==="home"||previewMode==="create")&&root.projectStep==="home";logoSource:previewLogo;backdropSource:previewBackdrop;theme:skin;onNewProjectRequested:root.projectStep="create"
            onContinueRequested:project=>{root.lastOpenedProject=project.title}
            // Explicit design fixtures, never claimed to be actual user projects.
            projects: [{title:"Моя игра",type:"3D",date:"17 ноя, 12:40",size:"24,8 МБ",sizeBytes:26004685,recent:true,path:"Projects / MyGame",image:"../assets/brand/project-alpine-concept.png"},{title:"Прототип",type:"3D",date:"16 ноя, 19:15",size:"8,2 МБ",sizeBytes:8598323,path:"Projects / Prototype",image:"../assets/brand/empty-project-cover.png"},{title:"Новая идея",type:"3D",date:"15 ноя, 10:32",size:"1,4 МБ",sizeBytes:1468006,path:"Projects / NewIdea",image:"../assets/brand/project-alpine-concept.png"}]
        }
    }
}
