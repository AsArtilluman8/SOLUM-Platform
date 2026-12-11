package com.solum.engine.vfx;

import java.nio.FloatBuffer;
import java.nio.IntBuffer;
import java.nio.ShortBuffer;

/** Allocation-free CPU transform/append stage for one bounded indexed VFX upload ring. */
final class SolumVfxIndexedMeshBatch {
    static final int FLOATS_PER_VERTEX = 25; // Existing 21 + per-particle material float4.
    static final int SOURCE_FLOATS_PER_VERTEX = 42; // 21 + banks/random/mask + intrinsic local xyz.

    private final FloatBuffer vertices;
    private final ShortBuffer shortIndices;
    private final IntBuffer intIndices;
    private final int maximumVertices;
    private final int maximumIndices;
    private final int stride;
    private int vertexCount;
    private int indexCount;
    private final float[] authoredFrameScratch = new float[4];
    private final float[] surfaceUniform = new float[24];

    SolumVfxIndexedMeshBatch(
            FloatBuffer vertices, ShortBuffer indices,
            int maximumVertices, int maximumIndices) {
        this(vertices, indices, null, maximumVertices, maximumIndices);
    }

    SolumVfxIndexedMeshBatch(
            FloatBuffer vertices, IntBuffer indices,
            int maximumVertices, int maximumIndices) {
        this(vertices, null, indices, maximumVertices, maximumIndices);
    }
    /** Explicit source ABI only; existing presenters keep their legacy layout
     * until native buffers/material/provider are admitted for this layout. */
    SolumVfxIndexedMeshBatch(FloatBuffer vertices,IntBuffer indices,
            int maximumVertices,int maximumIndices,boolean sourceMaterialStream) {
        this(vertices,indices,maximumVertices,maximumIndices,sourceMaterialStream,false);
    }
    SolumVfxIndexedMeshBatch(FloatBuffer vertices,IntBuffer indices,
            int maximumVertices,int maximumIndices,boolean sourceMaterialStream,boolean recordedCapacity) {
        this(vertices,null,indices,maximumVertices,maximumIndices,
            sourceMaterialStream?SOURCE_FLOATS_PER_VERTEX:FLOATS_PER_VERTEX,recordedCapacity);
    }

    private SolumVfxIndexedMeshBatch(
            FloatBuffer vertices, ShortBuffer shortIndices, IntBuffer intIndices,
            int maximumVertices, int maximumIndices) {
        this(vertices,shortIndices,intIndices,maximumVertices,maximumIndices,FLOATS_PER_VERTEX);
    }
    private SolumVfxIndexedMeshBatch(FloatBuffer vertices,ShortBuffer shortIndices,IntBuffer intIndices,
            int maximumVertices,int maximumIndices,int stride) {
        this(vertices,shortIndices,intIndices,maximumVertices,maximumIndices,stride,false);
    }
    private SolumVfxIndexedMeshBatch(FloatBuffer vertices,ShortBuffer shortIndices,IntBuffer intIndices,
            int maximumVertices,int maximumIndices,int stride,boolean recordedCapacity) {
        // Recorded-only envelope was admitted by the component's aggregate
        // upload budget. Keep legacy/uint16 limits and require the source ABI.
        int intLimit=recordedCapacity && stride==SOURCE_FLOATS_PER_VERTEX ? 393216 : 262144;
        if (vertices == null || (shortIndices == null) == (intIndices == null)
                || (recordedCapacity && (stride!=SOURCE_FLOATS_PER_VERTEX || intIndices==null))
                || maximumVertices < 3
                || maximumVertices > (intIndices == null ? 65535 : intLimit)
                || maximumIndices < 3 || maximumIndices > intLimit
                || vertices.capacity() < maximumVertices * stride
                || (shortIndices != null && shortIndices.capacity() < maximumIndices)
                || (intIndices != null && intIndices.capacity() < maximumIndices)) {
            throw new IllegalArgumentException("vfx_indexed_mesh_batch_capacity_invalid");
        }
        this.vertices = vertices;
        this.shortIndices = shortIndices;
        this.intIndices = intIndices;
        this.maximumVertices = maximumVertices;
        this.maximumIndices = maximumIndices;
        this.stride=stride;
        reset();
    }

    void reset() {
        vertices.clear();
        if (shortIndices != null) shortIndices.clear();
        else intIndices.clear();
        vertexCount = 0;
        indexCount = 0;
    }

    int vertexCount() { return vertexCount; }
    int indexCount() { return indexCount; }

    /** Bounded diagnostic of the actual upload stream, before GPU WPO.
     * Never called in normal presentation; no second geometry calculation.
     * Samples retain the source payload's vertex indices for independent UE audit. */
    String diagnosticGeometry(int firstVertex, int count) {
        if (count < 3 || firstVertex < 0 || firstVertex + count > vertexCount)
            throw new IllegalArgumentException("vfx_geometry_receipt_range_invalid");
        float[] bounds = {Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY,
            Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY};
        for (int v = firstVertex; v < firstVertex + count; v++) {
            for (int axis = 0; axis < 3; axis++) {
                float value = vertices.get(v * stride + axis);
                if (!Float.isFinite(value)) throw new IllegalStateException("vfx_geometry_receipt_nonfinite");
                bounds[axis] = Math.min(bounds[axis], value);
                bounds[axis + 3] = Math.max(bounds[axis + 3], value);
            }
        }
        StringBuilder result = new StringBuilder(" BOUNDS=");
        for (int axis = 0; axis < 6; axis++) {
            if (axis != 0) result.append(',');
            result.append(bounds[axis]);
        }
        result.append(" SAMPLES=");
        int[] samples = {0, count / 3, count * 2 / 3, count - 1};
        for (int sample = 0; sample < samples.length; sample++) {
            if (sample != 0) result.append(';');
            int v = samples[sample];
            result.append(v);
            for (int axis = 0; axis < 3; axis++)
                result.append(',').append(vertices.get((firstVertex + v) * stride + axis));
        }
        if (stride == SOURCE_FLOATS_PER_VERTEX) {
            // Read the actual packed upload, not the values passed to append.
            // UV0/color and CUSTOM1..7: mesh color, banks, random/mask, local xyz.
            result.append(" MATERIAL_LAYOUT=UV0_COLOR_CUSTOM1_TO7 MATERIAL_SAMPLES=");
            for (int sample = 0; sample < samples.length; sample++) {
                if (sample != 0) result.append(';');
                int v = samples[sample];
                result.append(v);
                for (int channel = 3; channel < SOURCE_FLOATS_PER_VERTEX; channel++) {
                    if (channel >= 9 && channel < 17) continue;
                    float value = vertices.get((firstVertex + v) * stride + channel);
                    if (!Float.isFinite(value))
                        throw new IllegalStateException("vfx_material_receipt_nonfinite");
                    result.append(',').append(value);
                }
            }
        }
        return result.toString();
    }

    /** Returns the first appended index, or -1 without mutation when the whole mesh cannot fit. */
    int append(
            SolumVfxIndexedMesh mesh,
            float originX, float originY, float originZ,
            float axisXx, float axisXy, float axisXz,
            float axisYx, float axisYy, float axisYz,
            float axisZx, float axisZy, float axisZz,
            float red, float green, float blue, float alpha,
            float uvPhase, float frameBlend, float dissolve, float edgeSoftness,
            float tangentX, float tangentY, float tangentZ, float tangentW) {
        if (mesh == null) return -1;
        return appendData(mesh.vertexCount, mesh.indexCount, mesh.vertices, mesh.indices, mesh.sourceColors,
            originX, originY, originZ,
            axisXx, axisXy, axisXz, axisYx, axisYy, axisYz, axisZx, axisZy, axisZz,
            red, green, blue, alpha, uvPhase, frameBlend, dissolve, edgeSoftness,
            tangentX, tangentY, tangentZ, tangentW, 0, 0, 0, 0);
    }

    /** Presenter path; caller has already hash/ABI-validated the template payload. */
    int appendIndexed(
            int meshVertexCount, int meshIndexCount,
            float[] meshVertices, short[] meshIndices, float[] sourceColors,
            float originX, float originY, float originZ,
            float axisXx, float axisXy, float axisXz,
            float axisYx, float axisYy, float axisYz,
            float axisZx, float axisZy, float axisZz,
            float red, float green, float blue, float alpha,
            float uvPhase, float frameBlend, float dissolve, float edgeSoftness,
            float tangentX, float tangentY, float tangentZ, float tangentW) {
        return appendData(meshVertexCount, meshIndexCount, meshVertices, meshIndices, sourceColors,
            originX, originY, originZ,
            axisXx, axisXy, axisXz, axisYx, axisYy, axisYz, axisZx, axisZy, axisZz,
            red, green, blue, alpha, uvPhase, frameBlend, dissolve, edgeSoftness,
            tangentX, tangentY, tangentZ, tangentW, 0, 0, 0, 0);
    }

    int appendIndexedDynamic(
            int meshVertexCount, int meshIndexCount,
            float[] meshVertices, short[] meshIndices, float[] sourceColors,
            float originX, float originY, float originZ,
            float axisXx, float axisXy, float axisXz,
            float axisYx, float axisYy, float axisYz,
            float axisZx, float axisZy, float axisZz,
            float red, float green, float blue, float alpha,
            float uvPhase, float frameBlend, float dissolve, float edgeSoftness,
            float tangentX, float tangentY, float tangentZ, float tangentW,
            float dynamicX, float dynamicY, float dynamicZ, float dynamicW) {
        return appendData(meshVertexCount, meshIndexCount, meshVertices, meshIndices, sourceColors,
            originX, originY, originZ, axisXx, axisXy, axisXz, axisYx, axisYy, axisYz,
            axisZx, axisZy, axisZz, red, green, blue, alpha,
            uvPhase, frameBlend, dissolve, edgeSoftness,
            tangentX, tangentY, tangentZ, tangentW,
            dynamicX, dynamicY, dynamicZ, dynamicW);
    }

    /** Thin stream transport. C++ validates and writes the whole indexed batch;
     * one JNI call per mesh, never one call/copy per vertex. */
    int appendIndexedLitDynamic(SolumVfxSurfaceNative.Resource resource,
            float ox,float oy,float oz,float ax,float ay,float az,float bx,float by,float bz,float cx,float cy,float cz,
            float red,float green,float blue,float alpha,float uvPhase,float frameBlend,float dissolve,float edgeSoftness,
            float dynamicX,float dynamicY,float dynamicZ,float dynamicW) {
        if(resource==null)throw new IllegalArgumentException("vfx_cpp_surface_resource_required");
        return appendNativeGeometry(resource,null,-1,resource.vertexCount,resource.indexCount,
            ox,oy,oz,ax,ay,az,bx,by,bz,cx,cy,cz,red,green,blue,alpha,
            uvPhase,frameBlend,dissolve,edgeSoftness,dynamicX,dynamicY,dynamicZ,dynamicW);
    }
    int appendConstructionGeometry(SolumVfxConstructionTimeline timeline,int layer,int count,int elements,
            float ox,float oy,float oz,float ax,float ay,float az,float bx,float by,float bz,float cx,float cy,float cz,
            float red,float green,float blue,float alpha,float uvPhase,float frameBlend,float dissolve,float edgeSoftness,
            float dynamicX,float dynamicY,float dynamicZ,float dynamicW) {
        if(timeline==null)throw new IllegalArgumentException("vfx_cpp_construction_resource_required");
        return appendNativeGeometry(null,timeline,layer,count,elements,
            ox,oy,oz,ax,ay,az,bx,by,bz,cx,cy,cz,red,green,blue,alpha,
            uvPhase,frameBlend,dissolve,edgeSoftness,dynamicX,dynamicY,dynamicZ,dynamicW);
    }
    private int appendNativeGeometry(SolumVfxSurfaceNative.Resource resource,SolumVfxConstructionTimeline timeline,
            int layer,int count,int elements,
            float ox,float oy,float oz,float ax,float ay,float az,float bx,float by,float bz,float cx,float cy,float cz,
            float red,float green,float blue,float alpha,float uvPhase,float frameBlend,float dissolve,float edgeSoftness,
            float dynamicX,float dynamicY,float dynamicZ,float dynamicW) {
        if(stride!=FLOATS_PER_VERTEX)
            throw new IllegalArgumentException("vfx_cpp_surface_stream_required");
        surfaceUniform[0]=ox;surfaceUniform[1]=oy;surfaceUniform[2]=oz;
        surfaceUniform[3]=ax;surfaceUniform[4]=ay;surfaceUniform[5]=az;
        surfaceUniform[6]=bx;surfaceUniform[7]=by;surfaceUniform[8]=bz;
        surfaceUniform[9]=cx;surfaceUniform[10]=cy;surfaceUniform[11]=cz;
        surfaceUniform[12]=red;surfaceUniform[13]=green;surfaceUniform[14]=blue;surfaceUniform[15]=alpha;
        surfaceUniform[16]=uvPhase;surfaceUniform[17]=frameBlend;surfaceUniform[18]=dissolve;surfaceUniform[19]=edgeSoftness;
        surfaceUniform[20]=dynamicX;surfaceUniform[21]=dynamicY;surfaceUniform[22]=dynamicZ;surfaceUniform[23]=dynamicW;
        int first=timeline==null?SolumVfxSurfaceNative.append(resource,vertices,intIndices!=null?intIndices:shortIndices,
            intIndices!=null,vertexCount,indexCount,maximumVertices,maximumIndices,surfaceUniform)
            :timeline.appendGeometry(layer,vertices,intIndices!=null?intIndices:shortIndices,
                intIndices!=null,vertexCount,indexCount,maximumVertices,maximumIndices,surfaceUniform);
        if(first>=0) {
            vertexCount+=count;indexCount+=elements;
            vertices.position(vertexCount*stride);
            if(intIndices!=null)intIndices.position(indexCount);else shortIndices.position(indexCount);
        }
        return first;
    }

    private int appendData(
            int meshVertexCount, int meshIndexCount, float[] meshVertices, short[] meshIndices,
            float[] sourceColors,
            float originX, float originY, float originZ,
            float axisXx, float axisXy, float axisXz,
            float axisYx, float axisYy, float axisYz,
            float axisZx, float axisZy, float axisZz,
            float red, float green, float blue, float alpha,
            float uvPhase, float frameBlend, float dissolve, float edgeSoftness,
            float tangentX, float tangentY, float tangentZ, float tangentW,
            float dynamicX, float dynamicY, float dynamicZ, float dynamicW) {
        return appendData(meshVertexCount,meshIndexCount,meshVertices,meshIndices,sourceColors,
            originX,originY,originZ,axisXx,axisXy,axisXz,axisYx,axisYy,axisYz,axisZx,axisZy,axisZz,
            red,green,blue,alpha,uvPhase,frameBlend,dissolve,edgeSoftness,
            tangentX,tangentY,tangentZ,tangentW,dynamicX,dynamicY,dynamicZ,dynamicW,null);
    }
    /** Same indexed geometry appender, not an additional draw or simulation.
     * Source values must already come from verified renderer bindings/current
     * publication. A legacy buffer never silently accepts the extended ABI. */
    int appendIndexedSourceMaterial(int meshVertexCount,int meshIndexCount,
            float[] meshVertices,short[] meshIndices,float[] sourceColors,
            float originX,float originY,float originZ,
            float axisXx,float axisXy,float axisXz,float axisYx,float axisYy,float axisYz,
            float axisZx,float axisZy,float axisZz,float red,float green,float blue,float alpha,
            float uvPhase,float frameBlend,float dissolve,float edgeSoftness,
            float tangentX,float tangentY,float tangentZ,float tangentW,float[] sourceMaterial) {
        requireSourceMaterial(sourceMaterial);
        return appendData(meshVertexCount,meshIndexCount,meshVertices,meshIndices,sourceColors,
            originX,originY,originZ,axisXx,axisXy,axisXz,axisYx,axisYy,axisYz,axisZx,axisZy,axisZz,
            red,green,blue,alpha,uvPhase,frameBlend,dissolve,edgeSoftness,
            tangentX,tangentY,tangentZ,tangentW,sourceMaterial[0],sourceMaterial[1],sourceMaterial[2],sourceMaterial[3],sourceMaterial);
    }
    /** Authored-frame source path: validate before any append, then overwrite
     * only the existing TANGENTS attribute. No extra span, upload or ABI. */
    int appendIndexedSourceMaterial(int meshVertexCount,int meshIndexCount,
            float[] meshVertices,short[] meshIndices,float[] sourceColors,
            float originX,float originY,float originZ,
            float axisXx,float axisXy,float axisXz,float axisYx,float axisYy,float axisYz,
            float axisZx,float axisZy,float axisZz,float red,float green,float blue,float alpha,
            float uvPhase,float frameBlend,float dissolve,float edgeSoftness,
            float tangentX,float tangentY,float tangentZ,float tangentW,float[] sourceMaterial,
            float[] authoredTangents) {
        if(authoredTangents!=null) {
            if(meshVertices==null || meshVertexCount<3 || meshVertexCount>65535
                    || meshVertices.length!=meshVertexCount*8
                    || authoredTangents.length!=meshVertexCount*4)
                throw new IllegalArgumentException("vfx_authored_tangent_storage_invalid");
            for(int vertex=0;vertex<meshVertexCount;vertex++)
                SolumVfxTangentFrame.transformAuthored(meshVertices,vertex,authoredTangents,
                    axisXx,axisXy,axisXz,axisYx,axisYy,axisYz,axisZx,axisZy,axisZz,authoredFrameScratch);
        }
        int firstVertex=vertexCount;
        int first=appendIndexedSourceMaterial(meshVertexCount,meshIndexCount,meshVertices,meshIndices,
            sourceColors,originX,originY,originZ,axisXx,axisXy,axisXz,axisYx,axisYy,axisYz,
            axisZx,axisZy,axisZz,red,green,blue,alpha,uvPhase,frameBlend,dissolve,edgeSoftness,
            tangentX,tangentY,tangentZ,tangentW,sourceMaterial);
        if(first>=0 && authoredTangents!=null)for(int vertex=0;vertex<meshVertexCount;vertex++) {
            SolumVfxTangentFrame.transformAuthored(meshVertices,vertex,authoredTangents,
                axisXx,axisXy,axisXz,axisYx,axisYy,axisYz,axisZx,axisZy,axisZz,authoredFrameScratch);
            int offset=(firstVertex+vertex)*stride+13;
            for(int component=0;component<4;component++)vertices.put(offset+component,authoredFrameScratch[component]);
        }
        return first;
    }
    private void requireSourceMaterial(float[] sourceMaterial) {
        if(stride!=SOURCE_FLOATS_PER_VERTEX || sourceMaterial==null || sourceMaterial.length!=18)
            throw new IllegalArgumentException("vfx_source_material_stream_abi_missing");
        for(float value:sourceMaterial)if(!Float.isFinite(value))
            throw new IllegalArgumentException("vfx_source_material_stream_nonfinite");
        float mask=sourceMaterial[17];
        if(mask<0 || mask>15 || mask!=(int)mask)
            throw new IllegalArgumentException("vfx_source_material_stream_mask_invalid");
    }
    /** Transport already-produced CURRENT sprite corners through the same
     * indexed material stream as meshes. No new billboard/UV/deformation truth.
     * The borrowed legacy quad is not uploaded/submitted by this operation.
     * Validates the complete append before mutation; allocates nothing. */
    /** Converts current ordinary quads to the existing25-float indexed stream.
     * Positions/UV/Color/clock/tangents are copied verbatim. CUSTOM2 is independent.
     * The complete range is validated before mutation; the caller removes the old draw. */
    int appendCurrentDynamicQuads(FloatBuffer current,int first,int quads,
            float x,float y,float z,float w) {
        if(stride!=FLOATS_PER_VERTEX || current==null || first<0 || quads<0
                || quads>maximumVertices/4 || first>current.position()-quads*4*17
                || !Float.isFinite(x) || !Float.isFinite(y) || !Float.isFinite(z) || !Float.isFinite(w))
            throw new IllegalArgumentException("vfx_authored_dynamic_quad_contract_invalid");
        for(int i=0;i<quads*4*17;i++)if(!Float.isFinite(current.get(first+i)))
            throw new IllegalArgumentException("vfx_authored_dynamic_quad_nonfinite");
        if(vertexCount>maximumVertices-quads*4 || indexCount>maximumIndices-quads*6)return -1;
        int start=indexCount;
        for(int quad=0;quad<quads;quad++) {
            int base=vertexCount;
            for(int vertex=0;vertex<4;vertex++) {
                for(int channel=0;channel<17;channel++)vertices.put(current.get(first+(quad*4+vertex)*17+channel));
                vertices.put(1).put(1).put(1).put(1); // independent optional mesh Color
                vertices.put(x).put(y).put(z).put(w);
            }
            for(int i=0;i<6;i++) {
                int index=base+(i==0||i==5?0:i==1?1:i==4?3:2);
                if(intIndices!=null)intIndices.put(index);else shortIndices.put((short)index);
            }
            vertexCount+=4;indexCount+=6;
        }
        return start;
    }

    int appendCurrentSourceQuad(FloatBuffer current,int first,float[] sourceMaterial) {
        requireSourceMaterial(sourceMaterial);
        return appendCurrentSourceQuad(current,first,sourceMaterial,false);
    }
    /** Source ribbon endpoints interpolate independent material banks/Color.
     * Same native upload stream and exclusive indexed draw as source sprites.
     * Input is four consecutive 18-float records, no mesh-local producer. */
    int appendCurrentSourceRibbonQuad(FloatBuffer current,int first,float[] vertexMaterial) {
        if(stride!=SOURCE_FLOATS_PER_VERTEX || vertexMaterial==null || vertexMaterial.length!=72)
            throw new IllegalArgumentException("vfx_source_ribbon_material_stream_abi_missing");
        for(float value:vertexMaterial)if(!Float.isFinite(value))
            throw new IllegalArgumentException("vfx_source_ribbon_material_stream_nonfinite");
        for(int vertex=0;vertex<4;vertex++) {
            float mask=vertexMaterial[vertex*18+17];
            if(mask<0 || mask>15 || mask!=(int)mask)
                throw new IllegalArgumentException("vfx_source_ribbon_material_stream_mask_invalid");
        }
        return appendCurrentSourceQuad(current,first,vertexMaterial,true);
    }
    private int appendCurrentSourceQuad(FloatBuffer current,int first,float[] sourceMaterial,boolean perVertex) {
        if(current==null || first<0 || first>current.position()-4*17)
            throw new IllegalArgumentException("vfx_source_sprite_current_quad_missing");
        for(int i=0;i<4*17;i++)if(!Float.isFinite(current.get(first+i)))
            throw new IllegalArgumentException("vfx_source_sprite_current_quad_nonfinite");
        if(vertexCount>maximumVertices-4 || indexCount>maximumIndices-6)return -1;
        int base=vertexCount,start=indexCount;
        for(int vertex=0;vertex<4;vertex++) {
            for(int channel=0;channel<17;channel++)vertices.put(current.get(first+vertex*17+channel));
            // Source mesh color has no sprite consumer; no material may
            // request meshColor for this sprite transport contract.
            vertices.put(1).put(1).put(1).put(1);
            vertices.put(sourceMaterial,perVertex?vertex*18:0,18);
            // Sprite is not a mesh-local position producer; its materials
            // must not request the instance-local mesh contract.
            vertices.put(0).put(0).put(0);
        }
        for(int i=0;i<6;i++) {
            int index=base+(i==0||i==5?0:i==1?1:i==4?3:2);
            if(intIndices!=null)intIndices.put(index);else shortIndices.put((short)index);
        }
        vertexCount+=4;indexCount+=6;
        return start;
    }
    private int appendData(int meshVertexCount,int meshIndexCount,float[] meshVertices,short[] meshIndices,
            float[] sourceColors,float originX,float originY,float originZ,
            float axisXx,float axisXy,float axisXz,float axisYx,float axisYy,float axisYz,
            float axisZx,float axisZy,float axisZz,float red,float green,float blue,float alpha,
            float uvPhase,float frameBlend,float dissolve,float edgeSoftness,
            float tangentX,float tangentY,float tangentZ,float tangentW,
            float dynamicX,float dynamicY,float dynamicZ,float dynamicW,float[] sourceMaterial) {
        if(stride==SOURCE_FLOATS_PER_VERTEX)requireSourceMaterial(sourceMaterial);
        if (meshVertices == null || meshIndices == null
                || meshVertexCount < 3 || meshIndexCount < 3
                || meshVertices.length != meshVertexCount * SolumVfxIndexedMesh.COMPONENTS
                || meshIndices.length != meshIndexCount
                || (sourceColors != null && sourceColors.length != meshVertexCount * 4)
                || !Float.isFinite(dynamicX) || !Float.isFinite(dynamicY)
                || !Float.isFinite(dynamicZ) || !Float.isFinite(dynamicW)
                || vertexCount + meshVertexCount > maximumVertices
                || indexCount + meshIndexCount > maximumIndices) {
            return -1;
        }
        int baseVertex = vertexCount;
        int firstIndex = indexCount;
        for (int vertex = 0; vertex < meshVertexCount; vertex++) {
            int offset = vertex * SolumVfxIndexedMesh.COMPONENTS;
            float localX = meshVertices[offset];
            float localY = meshVertices[offset + 1];
            float localZ = meshVertices[offset + 2];
            vertices.put(originX + axisXx * localX + axisYx * localY + axisZx * localZ)
                .put(originY + axisXy * localX + axisYy * localY + axisZy * localZ)
                .put(originZ + axisXz * localX + axisYz * localY + axisZz * localZ)
                .put(meshVertices[offset + 3]).put(meshVertices[offset + 4])
                .put(red).put(green).put(blue).put(alpha)
                .put(uvPhase).put(frameBlend).put(dissolve).put(edgeSoftness)
                .put(tangentX).put(tangentY).put(tangentZ).put(tangentW);
            for (int c = 0; c < 4; c++) {
                vertices.put(sourceColors == null ? 1.0f : sourceColors[vertex * 4 + c]);
            }
            vertices.put(dynamicX).put(dynamicY).put(dynamicZ).put(dynamicW);
            if(sourceMaterial!=null) {
                for(int channel=4;channel<18;channel++)vertices.put(sourceMaterial[channel]);
                // Exact intrinsic position before current particle/owner TRS.
                vertices.put(localX).put(localY).put(localZ);
            }
        }
        for (int index = 0; index < meshIndexCount; index++) {
            int globalIndex = baseVertex + (meshIndices[index] & 0xffff);
            if (intIndices != null) intIndices.put(globalIndex);
            else shortIndices.put((short)globalIndex);
        }
        vertexCount += meshVertexCount;
        indexCount += meshIndexCount;
        return firstIndex;
    }
}
