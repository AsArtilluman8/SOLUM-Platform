package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/** Immutable prepared mesh input,shared by portable cold admission and actual
 * Filament factory. No GPU,Android,JSON parser,clock or particle evaluator. */
final class SolumVfxStageMeshInput {
    final SolumVfxStageProgramme.Admitted admitted;
    final int attributeMask;
    private final byte[] seed;
    private final short[] indices;
    private final int[] bindings;
    private final float[] bounds;
    private static void need(boolean ok,String reason){if(!ok)throw new IllegalArgumentException("STAGE_RUNTIME_"+reason);}
    private SolumVfxStageMeshInput(SolumVfxStageProgramme.Admitted source,SolumVfxIndexedMesh mesh) {
        need(source!=null&&mesh!=null,"ADMITTED_SOURCE_AND_MESH_REQUIRED");admitted=source;
        SolumVfxStageProgramme p=source.programme;SolumVfxStageProgramme.MeshPorts ports=p.meshPorts();
        need(p.capacity==mesh.vertexCount&&p.capacity>=3,"MESH_VERTEX_DOMAIN_CAPACITY");
        // This is the typed simulation layout,not a Filament vertex stride.
        // The native factory projects wide state into its admitted float ports.
        need(p.fieldCount>=1&&p.fieldCount<=256,"STATE_LAYOUT_FIELD_BUDGET");
        need(mesh.indices.length>=3&&mesh.indices.length<=49152&&mesh.indices.length%3==0,"INDEX_BUDGET");
        for(short index:mesh.indices)need(Short.toUnsignedInt(index)<p.capacity,"INDEX_RANGE");
        byte[] record=p.initialRecord();seed=new byte[p.capacity*record.length];
        for(int i=0;i<p.capacity;i++)System.arraycopy(record,0,seed,i*record.length,record.length);
        ByteBuffer bytes=ByteBuffer.wrap(seed).order(ByteOrder.LITTLE_ENDIAN);
        for(int input=0;input<ports.inputCount();input++) {
            int field=ports.inputField(input),semantic=ports.inputSemantic(input),width,offset,stride;
            float[] data;
            switch(semantic) {
                case 0:width=3;offset=0;stride=8;data=mesh.vertices;break;
                case 1:need(mesh.uvConvention==1,"CANONICAL_GLTF_UV_REQUIRED");width=2;offset=3;stride=8;data=mesh.vertices;break;
                case 2:width=3;offset=5;stride=8;data=mesh.vertices;break;
                case 3:width=4;offset=0;stride=4;data=mesh.sourceColors;break;
                case 4:width=4;offset=0;stride=4;data=mesh.sourceTangents;break;
                default:throw new IllegalArgumentException("STAGE_RUNTIME_INPUT_SEMANTIC_UNSUPPORTED");
            }
            need(data!=null,"MESH_INPUT_UNAVAILABLE");
            for(int vertex=0;vertex<p.capacity;vertex++)for(int lane=0;lane<width;lane++)
                bytes.putFloat((vertex*p.fieldCount+field)*16+lane*4,data[vertex*stride+offset+lane]);
        }
        bindings=ports.outputBindings();attributeMask=ports.attributeMask;indices=mesh.indices.clone();
        // Conservative culling remains disabled by the native factory. These
        // finite base bounds are not a claim about arbitrary future deformation.
        float[] lo={Float.POSITIVE_INFINITY,Float.POSITIVE_INFINITY,Float.POSITIVE_INFINITY};
        float[] hi={Float.NEGATIVE_INFINITY,Float.NEGATIVE_INFINITY,Float.NEGATIVE_INFINITY};
        for(int i=0;i<mesh.vertexCount;i++)for(int c=0;c<3;c++){
            float v=mesh.vertices[i*8+c];lo[c]=Math.min(lo[c],v);hi[c]=Math.max(hi[c],v);
        }
        bounds=new float[6];for(int c=0;c<3;c++) {
            bounds[c]=(float)(((double)lo[c]+hi[c])*.5);
            bounds[c+3]=(float)Math.max(.0001,((double)hi[c]-lo[c])*.5);
            need(Float.isFinite(bounds[c])&&Float.isFinite(bounds[c+3]),"BASE_BOUNDS_NONFINITE");
        }
    }
    static SolumVfxStageMeshInput prepare(SolumVfxStageProgramme.Admitted source,SolumVfxIndexedMesh mesh){return new SolumVfxStageMeshInput(source,mesh);}
    byte[] seed(){return seed.clone();}
    short[] indices(){return indices.clone();}
    int[] bindings(){return bindings.clone();}
    float[] bounds(){return bounds.clone();}
}
