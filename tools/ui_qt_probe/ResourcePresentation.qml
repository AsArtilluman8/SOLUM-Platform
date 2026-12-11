import QtQuick

// UI descriptors only. This table does NOT register codecs, extensions or factories.
// Native owner/manifest data has priority; raw files must not masquerade as assets.
QtObject {
    readonly property var families: ({
        MODEL: {tag:"SM",icon:"cube",color:"#6da7cf"}, GLB: {tag:"SM",icon:"cube",color:"#6da7cf"},
        MATERIAL: {tag:"MAT",icon:"circle-half",color:"#73aeb6"},
        TEXTURE: {tag:"TEX",icon:"palette",color:"#8cae9c"},
        VFX: {tag:"VFX",icon:"bezier-curve",color:"#b48bca"},
        ANIMATION: {tag:"ANIM",icon:"play",color:"#aa90c8"},
        SCENE: {tag:"MAP",icon:"stack",color:"#6db5ba"},
        IBL: {tag:"IBL",icon:"sun",color:"#baa069"}
    })
    function describe(row,origin) {
        if(origin==="project"&&row.mapResource)return {tag:"MAP",icon:"stack",color:"#6db5ba",family:"SCENE",format:""}
        if(origin==="project"&&!row.fileResource)return {tag:"GAME",icon:"bezier-curve",color:"#6ca6cf",family:"Blueprint",format:"solum.gameplay.authoring"}
        if(origin==="project")origin="files"
        if(origin==="files") {
            if(row.directory)return {tag:"Папка",icon:"folder-premium-empty",color:row.folderColor||"#36959e",family:"folder",format:"directory"}
            let name=String(row.name||""),dot=name.lastIndexOf("."),extension=dot>=0?name.substring(dot+1).toUpperCase():""
            // Display the actual file suffix, not a made-up native resource format.
            let tag=/^[A-Z0-9]{1,12}$/.test(extension)?extension:"Файл"
            return {tag:tag,icon:row.kind==="image"||row.kind==="vector"?"palette":row.kind==="model"?"cube":"stack",color:"#9dabb4",family:"sourceFile",format:tag}
        }
        let family=families[row.type]||{tag:"Ресурс",icon:"stack",color:"#9dabb4"}
        // Source/runtime formats are separate from semantic type. Only show one
        // when the authoritative record actually supplies it. SLPK is a container.
        let format=String(row.runtimeFormat||row.sourceFormat||"")
        return {tag:format||family.tag,icon:family.icon,color:family.color,family:row.type||"OTHER",format:format}
    }
}
