import com.solum.engine.editor.SolumEditorGizmoGeometryV1;
import com.solum.engine.editor.SolumEditorGizmoHitTest;

/** Bounded geometry-only contract; does not claim touch/device visual acceptance. */
public final class SolumGizmoGeometryContractTest {
    private static void check(boolean value, String reason) {
        if (!value) throw new AssertionError(reason);
    }

    private static int verify(String name, SolumEditorGizmoGeometryV1.Mesh mesh) {
        check(mesh.positions.length%3 == 0 && mesh.indices.length%3 == 0, name+"_stride");
        check(mesh.vertexCount()>0 && mesh.vertexCount()<65535, name+"_vertices");
        for (float value : mesh.positions) check(Float.isFinite(value), name+"_finite");
        for (int i = 0; i < mesh.indices.length; i += 3) {
            int a = Short.toUnsignedInt(mesh.indices[i]);
            int b = Short.toUnsignedInt(mesh.indices[i+1]);
            int c = Short.toUnsignedInt(mesh.indices[i+2]);
            check(a<mesh.vertexCount() && b<mesh.vertexCount() && c<mesh.vertexCount(), name+"_index");
            float ux=mesh.positions[b*3]-mesh.positions[a*3];
            float uy=mesh.positions[b*3+1]-mesh.positions[a*3+1];
            float uz=mesh.positions[b*3+2]-mesh.positions[a*3+2];
            float vx=mesh.positions[c*3]-mesh.positions[a*3];
            float vy=mesh.positions[c*3+1]-mesh.positions[a*3+1];
            float vz=mesh.positions[c*3+2]-mesh.positions[a*3+2];
            float nx=uy*vz-uz*vy, ny=uz*vx-ux*vz, nz=ux*vy-uy*vx;
            check(nx*nx+ny*ny+nz*nz>1e-15, name+"_nondegenerate");
        }
        return mesh.positions.length*4+mesh.indices.length*2;
    }

    public static void main(String[] ignored) {
        SolumEditorGizmoGeometryV1.Mesh move=SolumEditorGizmoGeometryV1.moveArrow();
        SolumEditorGizmoGeometryV1.Mesh scale=SolumEditorGizmoGeometryV1.scaleHandle();
        SolumEditorGizmoGeometryV1.Mesh ring=SolumEditorGizmoGeometryV1.rotationRing();
        int bytes=verify("MOVE",move)+verify("SCALE",scale)+verify("ROTATE",ring)
            +verify("PIVOT",SolumEditorGizmoGeometryV1.pivot())
            +verify("CORNERS",SolumEditorGizmoGeometryV1.selectionCorners());
        float moveMax=-Float.MAX_VALUE, scaleMax=-Float.MAX_VALUE;
        int moveTip=0, scaleFace=0;
        for (int i=0;i<move.positions.length;i+=3) {
            moveMax=Math.max(moveMax,move.positions[i]);
            if (Math.abs(move.positions[i]-1f)<1e-5) moveTip++;
        }
        for (int i=0;i<scale.positions.length;i+=3) {
            scaleMax=Math.max(scaleMax,scale.positions[i]);
            if (Math.abs(scale.positions[i]-1f)<1e-5) scaleFace++;
        }
        check(moveMax==1f && scaleMax==1f,"HIT_ENDPOINT_UNCHANGED");
        check(moveTip==1 && scaleFace==4,"DISTINCT_CONE_AND_CUBE");
        int sides=6;
        check(ring.vertexCount()==SolumEditorGizmoHitTest.ROTATION_RING_SEGMENTS*sides,
            "SHARED_RENDER_HIT_RING_SEGMENTS");
        for (int i=0;i<ring.positions.length;i+=3) {
            float x=ring.positions[i], y=ring.positions[i+1], z=ring.positions[i+2];
            float major=(float)Math.sqrt(y*y+z*z);
            check(Math.abs(major-1f)<=SolumEditorGizmoGeometryV1.RING_THICKNESS+1e-5,
                "RING_CENTERLINE_MATCHES_HIT");
            check(Math.abs(x)<=SolumEditorGizmoGeometryV1.RING_THICKNESS+1e-5,"RING_PLANE_X");
        }
        check(bytes<32768,"BOUNDED_SHARED_GEOMETRY_MEMORY");
        System.out.println("GIZMO_GEOMETRY_CONTRACT=PASS sharedMeshBytes="+bytes
            +" axes=distinct endpoint=unchanged ringHit=shared nondegenerate=true");
    }
}
