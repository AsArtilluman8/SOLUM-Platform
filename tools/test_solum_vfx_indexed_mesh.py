#!/usr/bin/env python3
"""Bounded contract tests for the generic indexed VFX mesh payload."""

from __future__ import annotations

import pathlib
import os
import shutil
import json
import struct
import subprocess
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
CONVERTER = ROOT / "tools/convert_solum_vfx_indexed_mesh.py"
JAVA = ROOT / "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxIndexedMesh.java"
BATCH = ROOT / "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxIndexedMeshBatch.java"
FRAME = ROOT / "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxTangentFrame.java"
NATIVE = ROOT / "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxSurfaceNative.java"
PRESENTER = ROOT / "apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java"


def tiny_glb(path: pathlib.Path, colored=False, tangent=False) -> None:
    positions = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    normals = struct.pack("<9f", 0, 0, 1, 0, 0, 1, 0, 0, 1)
    uvs = struct.pack("<6f", 0, 0, 1, 0, 0, 1)
    indices = struct.pack("<3H", 0, 1, 2)
    binary = positions + normals + uvs + indices
    while len(binary) % 4:
        binary += b"\0"
    document = (
        '{"asset":{"version":"2.0"},"buffers":[{"byteLength":%d}],'
        '"bufferViews":['
        '{"buffer":0,"byteOffset":0,"byteLength":36},'
        '{"buffer":0,"byteOffset":36,"byteLength":36},'
        '{"buffer":0,"byteOffset":72,"byteLength":24},'
        '{"buffer":0,"byteOffset":96,"byteLength":6}],'
        '"accessors":['
        '{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3"},'
        '{"bufferView":1,"componentType":5126,"count":3,"type":"VEC3"},'
        '{"bufferView":2,"componentType":5126,"count":3,"type":"VEC2"},'
        '{"bufferView":3,"componentType":5123,"count":3,"type":"SCALAR"}],'
        '"meshes":[{"primitives":[{"attributes":{"POSITION":0,"NORMAL":1,'
        '"TEXCOORD_0":2},"indices":3,"mode":4}]}],"scene":0,"scenes":[{}]}'
    ) % len(binary)
    if colored:
        doc = json.loads(document)
        offset = len(binary)
        binary += bytes([255, 0, 0, 64, 0, 255, 0, 128, 0, 0, 255, 255])
        doc["buffers"][0]["byteLength"] = len(binary)
        doc["bufferViews"].append({"buffer": 0, "byteOffset": offset, "byteLength": 12})
        doc["accessors"].append({"bufferView": 4, "componentType": 5121,
                                 "count": 3, "type": "VEC4", "normalized": True})
        doc["meshes"][0]["primitives"][0]["attributes"]["COLOR_0"] = 4
        doc["extras"] = {"uvConvention": "UE_TO_GLTF_FLIP_V"}
        document = json.dumps(doc)
    if tangent:
        doc = json.loads(document)
        offset = len(binary)
        binary += struct.pack('<12f', 1,0,0,1, 1,0,0,-1, 1,0,0,1)
        view = len(doc['bufferViews'])
        attribute = len(doc['accessors'])
        doc['bufferViews'].append(dict(buffer=0, byteOffset=offset, byteLength=48))
        doc['accessors'].append(dict(bufferView=view, componentType=5126, count=3, type='VEC4'))
        doc['meshes'][0]['primitives'][0]['attributes']['TANGENT'] = attribute
        doc['buffers'][0]['byteLength'] = len(binary)
        document = json.dumps(doc)
    json_bytes = document.encode("utf-8")
    while len(json_bytes) % 4:
        json_bytes += b" "
    total = 12 + 8 + len(json_bytes) + 8 + len(binary)
    payload = struct.pack("<4sII", b"glTF", 2, total)
    payload += struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    payload += struct.pack("<II", len(binary), 0x004E4942) + binary
    path.write_bytes(payload)


HARNESS = r'''
package com.solum.engine.vfx;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import java.nio.IntBuffer;
public final class IndexedMeshHarness {
  public static void main(String[] args) throws Exception {
    verifyLitSurfaceFrames();
    byte[] payload = Files.readAllBytes(Paths.get(args[0]));
    SolumVfxIndexedMesh mesh = SolumVfxIndexedMesh.decode(payload, 3, 3);
    require(mesh.vertexCount == 3 && mesh.indexCount == 3, "counts");
    require(mesh.vertices.length == 24 && mesh.indices.length == 3, "storage");
    require(mesh.indices[0] == 0 && mesh.indices[1] == 1 && mesh.indices[2] == 2,
        "indices");
    require(Math.abs(mesh.vertices[8] - 1.0f) < 0.00001f, "position");
    boolean colored = args.length > 1 && args[1].equals("colored");
    require(mesh.uvConvention == (colored ? 2 : 1), "uv_convention");
    require(mesh.vertices[4] == 0 && mesh.vertices[20] == 1, "uv_must_not_flip_twice");
    require((mesh.sourceColors != null) == colored, "color_presence");
    boolean tangent = args.length > 2;
    require((mesh.sourceTangents != null) == tangent, "tangent_presence");
    if(tangent) require(mesh.sourceTangents[0]==1 && mesh.sourceTangents[3]==1
        && mesh.sourceTangents[7]==-1, "authored_tangent_sign");
    if(tangent) {
      for(float bad : new float[]{Float.NaN,0,2}) {
        byte[] invalid=payload.clone();
        int tangentOffset=28+(colored?12:8)*4;
        ByteBuffer.wrap(invalid).order(ByteOrder.LITTLE_ENDIAN).putFloat(tangentOffset+12,bad);
        boolean rejectedTangent=false;
        try{SolumVfxIndexedMesh.decode(invalid,3,3);}
        catch(IllegalArgumentException expected){rejectedTangent=true;}
        require(rejectedTangent,"bad_authored_tangent_admitted");
      }
      FloatBuffer sourceVertices=ByteBuffer.allocateDirect(3*SolumVfxIndexedMeshBatch.SOURCE_FLOATS_PER_VERTEX*4)
          .order(ByteOrder.nativeOrder()).asFloatBuffer();
      IntBuffer sourceIndices=ByteBuffer.allocateDirect(3*4)
          .order(ByteOrder.nativeOrder()).asIntBuffer();
      SolumVfxIndexedMeshBatch sourceBatch=new SolumVfxIndexedMeshBatch(sourceVertices,sourceIndices,3,3,true);
      float[] values=new float[18];
      boolean singular=false;
      try { sourceBatch.appendIndexedSourceMaterial(3,3,mesh.vertices,mesh.indices,mesh.sourceColors,
          0,0,0, 0,0,0, 0,3,0, 4,0,0, 1,1,1,1, 0,0,0,.1f,
          0,0,0,1,values,mesh.sourceTangents); }
      catch(IllegalArgumentException expected) { singular=true; }
      require(singular && sourceBatch.vertexCount()==0 && sourceVertices.position()==0,
          "singular_frame_atomic_reject");
      int start=sourceBatch.appendIndexedSourceMaterial(3,3,mesh.vertices,mesh.indices,mesh.sourceColors,
          0,0,0, 0,0,-2, 0,3,0, 4,0,0, 1,1,1,1, 0,0,0,.1f,
          0,0,0,1,values,mesh.sourceTangents);
      require(start==0 && sourceBatch.vertexCount()==3, "source_frame_append");
      float qx=sourceVertices.get(13),qy=sourceVertices.get(14),qz=sourceVertices.get(15),qw=sourceVertices.get(16);
      require(Math.abs(2*(qx*qz+qw*qy)-1)<.0001f, "source_rotated_normal");
      require(qw<0 && sourceVertices.get(SolumVfxIndexedMeshBatch.SOURCE_FLOATS_PER_VERTEX+16)>0, "source_handedness_preserved");
      float[] frame=new float[4];
      SolumVfxTangentFrame.transformAuthored(mesh.vertices,0,mesh.sourceTangents,
          -1,0,0, 0,1,0, 0,0,1,frame);
      require(frame[3]>0, "negative_scale_reflection");
      float[] oblique={0,0,0,0,0, .70710677f,.70710677f,0};
      float[] ot={.70710677f,-.70710677f,0,1};
      SolumVfxTangentFrame.transformAuthored(oblique,0,ot,2,0,0,0,1,0,0,0,1,frame);
      // Independently derived inverse-transpose normal: normalize(.5,1,0).
      qx=frame[0];qy=frame[1];qz=frame[2];qw=frame[3];
      require(Math.abs(2*(qx*qz+qw*qy)-.4472136f)<.0001f
          && Math.abs(2*(qy*qz-qw*qx)-.8944272f)<.0001f,
          "nonuniform_inverse_transpose_normal");
    }
    FloatBuffer vertices = ByteBuffer.allocateDirect(6 * SolumVfxIndexedMeshBatch.FLOATS_PER_VERTEX * 4)
        .order(ByteOrder.nativeOrder()).asFloatBuffer();
    ShortBuffer indices = ByteBuffer.allocateDirect(6 * 2)
        .order(ByteOrder.nativeOrder()).asShortBuffer();
    SolumVfxIndexedMeshBatch batch = new SolumVfxIndexedMeshBatch(vertices, indices, 6, 6);
    int first = batch.append(mesh, 10,20,30, 2,0,0, 0,3,0, 0,0,4,
        .25f,.5f,.75f,1, 0,0,0,.1f, 0,0,0,1);
    require(first == 0 && batch.vertexCount() == 3 && batch.indexCount() == 3,
        "first_append");
    require(Math.abs(vertices.get(0) - 10) < .00001f
        && Math.abs(vertices.get(1) - 20) < .00001f
        && Math.abs(vertices.get(2) - 30) < .00001f, "first_transform");
    require(Math.abs(vertices.get(SolumVfxIndexedMeshBatch.FLOATS_PER_VERTEX) - 12) < .00001f, "basis_transform");
    require(vertices.get(5) == .25f && vertices.get(7) == .75f, "particle_color_independent");
    require(vertices.get(17) == 1 && vertices.get(18) == (colored ? 0 : 1), "mesh_color");
    if (colored) {
      require(Math.abs(vertices.get(20) - 64.0f/255) < .00001f, "normalized_mesh_alpha");
      require(vertices.get(SolumVfxIndexedMeshBatch.FLOATS_PER_VERTEX+17) == 0
          && vertices.get(SolumVfxIndexedMeshBatch.FLOATS_PER_VERTEX+18) == 1,
          "second_mesh_color");
    }
    require((indices.get(0)&0xffff)==0 && (indices.get(2)&0xffff)==2, "first_indices");
    int second = batch.append(mesh, 0,0,0, 1,0,0, 0,1,0, 0,0,1,
        1,1,1,1, 0,0,0,.1f, 0,0,0,1);
    require(second == 3 && (indices.get(3)&0xffff)==3 && (indices.get(5)&0xffff)==5,
        "second_indices_rebased");
    require(batch.append(mesh, 0,0,0, 1,0,0, 0,1,0, 0,0,1,
        1,1,1,1, 0,0,0,.1f, 0,0,0,1) == -1
        && batch.vertexCount() == 6 && batch.indexCount() == 6, "overflow_not_atomic");
    FloatBuffer wideVertices = ByteBuffer.allocateDirect(
        70000 * SolumVfxIndexedMeshBatch.FLOATS_PER_VERTEX * 4)
        .order(ByteOrder.nativeOrder()).asFloatBuffer();
    IntBuffer wideIndices = ByteBuffer.allocateDirect(70000 * 4)
        .order(ByteOrder.nativeOrder()).asIntBuffer();
    SolumVfxIndexedMeshBatch wide = new SolumVfxIndexedMeshBatch(
        wideVertices, wideIndices, 70000, 70000);
    for (int i=0; i<21846; i++) require(wide.append(mesh, 0,0,0,
        1,0,0, 0,1,0, 0,0,1, 1,1,1,1, 0,0,0,.1f, 0,0,0,1)>=0,
        "wide_append_failed");
    require(wide.indexCount()==65538 && wideIndices.get(65537)==65537,
        "uint32_rebase_crosses_uint16_boundary");
    boolean rejected = false;
    payload[payload.length - 1] = 9;
    try { SolumVfxIndexedMesh.decode(payload, 3, 3); }
    catch (IllegalArgumentException expected) { rejected = true; }
    require(rejected, "trailing_payload_not_rejected");
    FloatBuffer quad=FloatBuffer.allocate(4*17);
    for(int i=0;i<4*17;i++)quad.put(i+.25f);
    FloatBuffer dv=FloatBuffer.allocate(8*25);IntBuffer di=IntBuffer.allocate(12);
    SolumVfxIndexedMeshBatch dynamic=new SolumVfxIndexedMeshBatch(dv,di,8,12);
    require(dynamic.appendCurrentDynamicQuads(quad,0,1,0,.3f,.7f,1)==0,"dynamic_quad_append");
    for(int v=0;v<4;v++) {
      for(int k=0;k<17;k++)require(dv.get(v*25+k)==v*17+k+.25f,"quad_original_attributes_changed");
      require(dv.get(v*25+21)==0 && dv.get(v*25+22)==.3f && dv.get(v*25+23)==.7f
          && dv.get(v*25+24)==1,"dynamic_four_channels_or_zero_lost");
    }
    require(di.get(0)==0 && di.get(3)==2 && di.get(5)==0,"quad_topology_changed");
    int vp=dv.position(),ip=di.position();quad.put(3,Float.NaN);
    boolean badQuad=false;
    try{dynamic.appendCurrentDynamicQuads(quad,0,1,1,1,1,1);}catch(IllegalArgumentException expected){badQuad=true;}
    require(badQuad && dv.position()==vp && di.position()==ip,"invalid_quad_partially_applied");
    quad.put(3,3.25f);
    require(dynamic.appendCurrentDynamicQuads(quad,0,1,1,2,3,4)==6,"second_quad_append");
    require(dynamic.appendCurrentDynamicQuads(quad,0,1,1,2,3,4)<0
        && dv.position()==8*25 && di.position()==12,"quad_capacity_not_atomic");
    System.out.println("SOLUM_VFX_INDEXED_MESH_CONTRACT=PASS");
  }
  static void verifyLitSurfaceFrames() {
    float[] mesh={0,0,0,0,0, -.4472136f,.8944272f,0,
        1,.5f,0,1,0, -.4472136f,.8944272f,0,
        0,0,-1,0,1, 0,1,0};
    short[] index={0,1,2};float[] original=mesh.clone();
    float[] frames=SolumVfxTangentFrame.deriveUv(mesh,index);
    require(frames!=null && frames.length==12,"uv_frame_derivation");
    require(java.util.Arrays.equals(original,mesh),"normal_source_mutated");
    require(Math.abs(frames[0]-.8944272f)<.0001f
        && Math.abs(frames[1]-.4472136f)<.0001f && frames[3]==1,"uv_tangent_direction");
    FloatBuffer out=ByteBuffer.allocateDirect(6*25*4).order(ByteOrder.nativeOrder()).asFloatBuffer();
    IntBuffer indices=ByteBuffer.allocateDirect(6*4).order(ByteOrder.nativeOrder()).asIntBuffer();
    SolumVfxIndexedMeshBatch batch=new SolumVfxIndexedMeshBatch(out,indices,6,6);
    SolumVfxSurfaceNative.Resource resource=new SolumVfxSurfaceNative.Resource(mesh,frames,null,index);
    int first=batch.appendIndexedLitDynamic(resource,
        0,0,0, 2,0,0,0,1,0,0,0,3, 1,1,1,1,0,0,0,.1f,.2f,.3f,.4f,.5f);
    require(first==0,"lit_surface_append");
    float qx=out.get(13),qy=out.get(14),qz=out.get(15),qw=out.get(16);
    require(Math.abs(2*(qx*qz+qw*qy)+.2425356f)<.0001f
        && Math.abs(2*(qy*qz-qw*qx)-.9701425f)<.0001f,
        "derived_normal_inverse_transpose");
    qx=out.get(2*25+13);qy=out.get(2*25+14);qz=out.get(2*25+15);qw=out.get(2*25+16);
    require(Math.abs(2*(qy*qz-qw*qx)-1)<.0001f,"pervertex_normal_not_flattened");
    require(out.get(21)==.2f && out.get(24)==.5f && out.get(25)==2,
        "lit_dynamic_or_position_changed");
    int vp=out.position(),ip=indices.position();boolean singular=false;
    try {singular=batch.appendIndexedLitDynamic(resource,
        0,0,0,0,0,0,0,1,0,0,0,3,1,1,1,1,0,0,0,.1f,0,0,0,0)==-2;}
    catch(IllegalArgumentException expected){singular=true;}
    require(singular && out.position()==vp && indices.position()==ip && batch.vertexCount()==3,
        "lit_invalid_transform_not_atomic");
    batch.appendIndexedLitDynamic(resource,
        0,0,0,-2,0,0,0,1,0,0,0,3,1,1,1,1,0,0,0,.1f,0,0,0,0);
    qx=out.get(3*25+13);qy=out.get(3*25+14);qz=out.get(3*25+15);qw=out.get(3*25+16);
    require(Math.abs(2*(qx*qz+qw*qy)-.2425356f)<.0001f,"reflected_normal_direction");
    // Existing Filament packing uses negative w for a right-handed frame.
    require(qw>0,"derived_frame_reflection_sign");
    float[] xy={0,0,0,0,0,0,0,1, 1,0,0,1,0,0,0,1, 0,1,0,0,1,0,0,1};
    float[] flat=SolumVfxTangentFrame.deriveUv(xy,index);
    require(flat!=null && flat[0]==1 && flat[3]==1,"independent_XY_plane_frame");
    for(int v=0;v<3;v++){xy[v*8+3]=0;xy[v*8+4]=0;}
    require(SolumVfxTangentFrame.deriveUv(xy,index)==null,"degenerate_uv_not_diagnosed");
    require(batch.appendIndexedLitDynamic(resource,
        0,0,0,1,0,0,0,1,0,0,0,1,1,1,1,1,0,0,0,.1f,0,0,0,0)<0
        && batch.vertexCount()==6,"lit_capacity_changed");
  }
  static void require(boolean value, String reason) {
    if (!value) throw new AssertionError(reason);
  }
}
'''


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="solum_vfx_indexed_mesh_") as temp:
        root = pathlib.Path(temp)
        source = root / "tiny.glb"
        output = root / "tiny.svxm2"
        tiny_glb(source)
        subprocess.run(["python3", str(CONVERTER), str(source), str(output)], check=True)
        payload = output.read_bytes()
        assert payload[:8] == b"SVXMESH3"
        assert struct.unpack_from("<IIIII", payload, 8) == (3, 3, 3, 8, 1)
        native_path = pathlib.Path(os.environ.get("SOLUM_VFX_NATIVE_FACING_LIBRARY", ""))
        if not native_path.is_file():
            subprocess.run(["python3",str(ROOT/"tools/build_vfx_surface_native.py"),"--output",str(root/"native")],check=True)
            native_path=root/"native/libsolum-vfx-facing.so"
        else:
            # Android dlopen cannot consume a proot-only /root pathname.
            # Copy the exact candidate into the existing Termux test temp root.
            copied=root/"native/libsolum-vfx-facing.so";copied.parent.mkdir()
            shutil.copyfile(native_path,copied);native_path=copied
        java=["java","-Djava.library.path="+str(native_path.resolve().parent)]
        harness = root / "IndexedMeshHarness.java"
        harness.write_text(HARNESS, encoding="utf-8")
        subprocess.run(["javac", "-d", str(root), str(JAVA), str(BATCH), str(FRAME), str(NATIVE), str(harness)], check=True)
        subprocess.run(java+[ "-cp", str(root), "com.solum.engine.vfx.IndexedMeshHarness", str(output)
        ], check=True)
        tiny_glb(source, colored=True)
        subprocess.run(["python3", str(CONVERTER), str(source), str(output), "--require-color"], check=True)
        subprocess.run(java+[ "-cp", str(root), "com.solum.engine.vfx.IndexedMeshHarness", str(output), "colored"
        ], check=True)
        tiny_glb(source, colored=True, tangent=True)
        subprocess.run(['python3',str(CONVERTER),str(source),str(output)], check=True)
        assert output.read_bytes()[:8] == b'SVXMESH4'
        subprocess.run(java+['-cp',str(root),'com.solum.engine.vfx.IndexedMeshHarness',
                        str(output),'colored','tangent'], check=True)
        tiny_glb(source,tangent=True)
        subprocess.run(['python3',str(CONVERTER),str(source),str(output)],check=True)
        subprocess.run(java+['-cp',str(root),'com.solum.engine.vfx.IndexedMeshHarness',
                        str(output),'uncolored','tangent'],check=True)
        # Legacy V2 stays accepted; header explicitly preserves unknown UV/color provenance.
        legacy = struct.pack("<8sIIII", b"SVXMESH2", 2, 3, 3, 8) + payload[28:]
        legacy_file = root / "legacy.svxm2"
        legacy_file.write_bytes(legacy)
        legacy_harness = root / "LegacyMeshHarness.java"
        legacy_harness.write_text('''package com.solum.engine.vfx;
import java.nio.file.*;
public class LegacyMeshHarness { public static void main(String[] a) throws Exception {
SolumVfxIndexedMesh m=SolumVfxIndexedMesh.decode(Files.readAllBytes(Paths.get(a[0])),3,3);
if(m.sourceColors!=null || m.uvConvention!=0) throw new AssertionError("legacy provenance");
System.out.println("LEGACY_MESH=PASS"); }}''')
        subprocess.run(["javac", "-cp", str(root), "-d", str(root), str(legacy_harness)], check=True)
        subprocess.run(java+[ "-cp", str(root), "com.solum.engine.vfx.LegacyMeshHarness", str(legacy_file)], check=True)
        # Actual built UE frames are signed-byte quantized. V5 admits only
        # that grid/error envelope; V4 authored-float strictness stays intact.
        built_harness=root/'BuiltMeshHarness.java'
        built_harness.write_text('''package com.solum.engine.vfx;
import java.nio.*;import java.nio.file.*;
public class BuiltMeshHarness {public static void main(String[] args)throws Exception{
if(args.length>0){SolumVfxIndexedMesh m=SolumVfxIndexedMesh.decode(Files.readAllBytes(Paths.get(args[0])),930,4320);
if(m.sourceTangents==null||m.sourceColors==null)throw new AssertionError("built source attributes");
System.out.println("ACTUAL_BUILT_LOD_DECODE=PASS");return;}
ByteBuffer b=ByteBuffer.allocate(28+3*64+6).order(ByteOrder.LITTLE_ENDIAN);
b.put("SVXMESH5".getBytes("US-ASCII")).putInt(5).putInt(3).putInt(3).putInt(16).putInt(2);
for(int i=0;i<3;i++)b.putFloat(i).putFloat(0).putFloat(0).putFloat(0).putFloat(0)
.putFloat(0).putFloat(0).putFloat(1).putFloat(1).putFloat(1).putFloat(1).putFloat(1)
.putFloat(1).putFloat(0).putFloat(1f/127).putFloat(1);
b.putShort((short)0).putShort((short)1).putShort((short)2);byte[] p=b.array();
SolumVfxIndexedMesh.decode(p,3,3);
byte[] v4=p.clone();v4[7]='4';ByteBuffer.wrap(v4).order(ByteOrder.LITTLE_ENDIAN).putInt(8,4);
try{SolumVfxIndexedMesh.decode(v4,3,3);throw new AssertionError("V4 frame relaxed");}
catch(IllegalArgumentException expected){}
ByteBuffer.wrap(p).order(ByteOrder.LITTLE_ENDIAN).putFloat(28+14*4,.0081f);
try{SolumVfxIndexedMesh.decode(p,3,3);throw new AssertionError("off grid admitted");}
catch(IllegalArgumentException expected){}
System.out.println("BUILT_FRAME_GRID_AND_LEGACY_GUARDS=PASS");}}''')
        subprocess.run(['javac','-cp',str(root),'-d',str(root),str(built_harness)],check=True)
        subprocess.run(java+['-cp',str(root),'com.solum.engine.vfx.BuiltMeshHarness'],check=True)
    presenter = PRESENTER.read_text(encoding="utf-8")
    required_executor_contract = (
        "SolumVfxIndexedMeshBatch[] indexedBatches",
        "indexedVertices.setBufferAt",
        "indexedIndices.setBuffer",
        "recordIndexedSpan(",
        "INDEXED_MESH_V2_ACTUAL_",
        "INDEXED_MESH_WORLD_BASIS_ACTUAL_",
        "INDEXED_MESH_UE_BASIS_ACTUAL_",
        "MeshCoordinateBasis.UE_Z_UP",
        "spacePose.rightX",
        "spacePose.forwardX",
    )
    missing = [token for token in required_executor_contract if token not in presenter]
    assert not missing, "Filament indexed executor missing: " + ", ".join(missing)


if __name__ == "__main__":
    main()
