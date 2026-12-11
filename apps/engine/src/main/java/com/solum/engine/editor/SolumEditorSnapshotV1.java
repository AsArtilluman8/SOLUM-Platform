package com.solum.engine.editor;

import com.solum.engine.coliseum.SolumColiseumController;
import org.json.JSONArray;
import org.json.JSONObject;

/** Cold presentation DTO from the resident scene owner; no mirror world/history/value store. */
public final class SolumEditorSnapshotV1 {
    private SolumEditorSnapshotV1() { }
    public static JSONObject read(SolumColiseumController owner,String epoch) throws Exception {
        JSONObject out=new JSONObject().put("ownerEpoch",epoch).put("objects",new JSONArray())
            .put("properties",new JSONArray()).put("values",new JSONObject()).put("sceneReady",owner!=null);
        if(owner==null)return out;
        SolumColiseumController.Readback state=owner.readback();
        out.put("revision",Long.toString(state.revision)).put("documentId",state.documentId)
            .put("gizmoMode",owner.gizmoMode().name())
            .put("gizmoSpace",state.space).put("gizmoSnap",state.snap)
            .put("selectedId",state.selectedFixtureId).put("undoCount",state.undoCount).put("redoCount",state.redoCount)
            .put("dirty",state.dirty);
        JSONArray objects=out.getJSONArray("objects");
        for(SolumColiseumController.Fixture item:owner.fixtures()) {
            if(objects.length()>=128)break;
            objects.put(new JSONObject().put("id",item.id).put("name",item.displayName()));
        }
        SolumColiseumController.Fixture selected=owner.selectedFixture();
        if(selected==null)return out;
        out.put("selectedName",selected.displayName());
        SolumColiseumController.Transform value=selected.localTransform();
        boolean readOnly=selected.locked()||!selected.editable||!"EDIT".equals(state.editorMode);
        String[] ids={"position","rotation","scale"},labels={"Положение","Поворот","Масштаб"},units={"м","°",""};
        for(int i=0;i<ids.length;i++)out.getJSONArray("properties").put(new JSONObject()
            .put("id",ids[i]).put("label",labels[i]).put("type","vector3").put("unit",units[i])
            .put("readOnly",readOnly).put("readOnlyReason",readOnly?"Объект недоступен для изменения":""));
        out.getJSONObject("values").put("position",vector(value.x,value.y,value.z))
            .put("rotation",vector(value.rotationX,value.rotationY,value.rotationZ))
            .put("scale",vector(value.scaleX,value.scaleY,value.scaleZ));
        return out;
    }
    private static JSONArray vector(float x,float y,float z) throws Exception {
        return new JSONArray().put((double)x).put((double)y).put((double)z);
    }
}
