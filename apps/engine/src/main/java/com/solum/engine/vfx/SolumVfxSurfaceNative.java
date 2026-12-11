package com.solum.engine.vfx;

import java.nio.Buffer;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;

/** Transport only. Resource math and batched surface execution live in C++.
 * Cold direct copies are cached; there is no per-vertex JNI or frame copy. */
final class SolumVfxSurfaceNative {
    private static final class Library {
        static {
            System.loadLibrary("solum-vfx-facing");
            if(nVersion()!=1)throw new UnsatisfiedLinkError("vfx_cpp_surface_abi_required_1");
        }
        static void ensureLoaded() {}
    }
    static float[] deriveUv(float[] mesh,short[] indices) {
        Library.ensureLoaded();return nDerive(mesh,indices);
    }
    static void requireKernel() {Library.ensureLoaded();}
    static final class Resource {
        final ByteBuffer vertices,tangents,colors,indices;
        final int vertexCount,indexCount;
        Resource(float[] mesh,float[] frames,float[] rgba,short[] sourceIndices) {
            vertexCount=mesh.length/8;indexCount=sourceIndices.length;
            vertices=floats(mesh);tangents=floats(frames);colors=rgba==null?null:floats(rgba);
            indices=ByteBuffer.allocateDirect(sourceIndices.length*2).order(ByteOrder.nativeOrder());
            indices.asShortBuffer().put(sourceIndices);
        }
        private static ByteBuffer floats(float[] input) {
            ByteBuffer output=ByteBuffer.allocateDirect(input.length*4).order(ByteOrder.nativeOrder());
            output.asFloatBuffer().put(input);return output;
        }
    }
    static int append(Resource resource,FloatBuffer vertices,Buffer indices,boolean wide,
            int firstVertex,int firstIndex,int vertexCapacity,int indexCapacity,float[] parameters) {
        Library.ensureLoaded();
        return nAppend(resource.vertices,resource.tangents,resource.colors,resource.indices,
            resource.vertexCount,resource.indexCount,vertices,indices,wide,firstVertex,firstIndex,
            vertexCapacity,indexCapacity,parameters);
    }
    private static native float[] nDerive(float[] mesh,short[] indices);
    private static native int nVersion();
    private static native int nAppend(ByteBuffer mesh,ByteBuffer frames,ByteBuffer colors,ByteBuffer sourceIndices,
        int vertexCount,int indexCount,FloatBuffer vertices,Buffer indices,boolean wide,int firstVertex,int firstIndex,
        int vertexCapacity,int indexCapacity,float[] parameters);
}
