"""Actual renderer allocation calculation; host evidence, not source VFX parity."""
from pathlib import Path
import shutil
import re
import subprocess
import tempfile
import unittest


class ComponentCapacityTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK required")
    def test_actual_visibility_admits_indexed_source_sprite_without_mesh_sibling(self):
        root=Path(__file__).resolve().parents[3]
        text=(root/'apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java').read_text()
        expressions=re.findall(r'int visibleElements\s*=([^;]+);',text)
        self.assertEqual(len(expressions),2,'direct and shared consumers must both be covered')
        methods='\n'.join('static int path'+str(i)+'(int quadCount,int indexedMeshInstances,int spriteQuads,boolean sourceIndexedMaterialStream){return '+e+';}'
            for i,e in enumerate(expressions))
        code='public class VisibilityProof{'+methods+'''public static void main(String[] args){
            for(int path=0;path<2;path++)for(int q=0;q<2;q++)for(int m=0;m<2;m++)for(int s=0;s<3;s++)
            for(boolean source:new boolean[]{false,true}){
                int actual=path==0?path0(q,m,s,source):path1(q,m,s,source);
                if(actual!=q+m+(source?s:0))throw new AssertionError("source sprite omitted or legacy counted twice");
            }}}'''
        with tempfile.TemporaryDirectory(prefix='solum-source-sprite-visibility-') as directory:
            source=Path(directory)/'VisibilityProof.java';source.write_text(code)
            subprocess.run(['javac','-d',directory,str(source)],check=True,capture_output=True)
            subprocess.run(['java','-cp',directory,'VisibilityProof'],check=True,capture_output=True)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "JDK required")
    def test_actual_capacity_calculation_bounds_missing_and_indexed_resources(self):
        root = Path(__file__).resolve().parents[3]
        text = (root / "apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentHeroVfxPresenter.java").read_text()
        body = text[text.index("    static final class Capacity {"):text.index("    private static final float TAU")]
        compiler = (root / "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRecipeCompiler.java").read_text()
        indexed = (root / "apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxIndexedMeshBatch.java").read_text()
        maximum = int(re.search(r"MAX_OUTPUT_QUADS = (\d+)", compiler).group(1))
        stride = int(re.search(r"FLOATS_PER_VERTEX = (\d+)", indexed).group(1))
        source_stride = int(re.search(r"SOURCE_FLOATS_PER_VERTEX = (\d+)", indexed).group(1))
        harness = r'''
public class ComponentCapacityProof {
    static final int MAX_QUADS=QUAD_LIMIT, MAX_INDEXED_VERTICES=98304, MAX_INDEXED_INDICES=98304;
    static final int MAX_RECORDED_INDEXED_ELEMENTS=393216;
    static final int RING_SIZE=3, VERTICES_PER_QUAD=4, BYTES_PER_VERTEX=68;
BODY
    static void denied(Runnable r) {
        try {r.run();} catch(IllegalArgumentException expected) {return;}
        throw new AssertionError("invalid allocation admitted");
    }
    public static void main(String[] args) {
        denied(()->new Capacity(0,3,3)); denied(()->new Capacity(MAX_QUADS+1,3,3));
        denied(()->new Capacity(1,2,3)); denied(()->new Capacity(1,3,98305));
        denied(()->Capacity.forRecipe(null));
        SolumVfxCompiledRecipe r=new SolumVfxCompiledRecipe();r.maximumQuads=8;
        r.system=new SolumVfxSystem();r.system.layers=new SolumVfxSystem.Layer[0];
        Capacity q=Capacity.forRecipe(r);
        if(q.quads!=8 || q.vertices!=3 || q.indices!=3)throw new AssertionError("quad maximum clone");
        r.system.layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(5,12,2)};
        Capacity m=Capacity.forRecipe(r);
        if(m.vertices!=10 || m.indices!=24 || m.uploadBytes!=3L*(8*4*68+10*INDEXED_STRIDE*4+24*4))
            throw new AssertionError("indexed envelope mismatch");
        r.system.layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(5,12,2),new SolumVfxSystem.Layer(8,18,3)};
        m=Capacity.forRecipe(r);
        if(m.vertices!=34 || m.indices!=78)throw new AssertionError("layers not accumulated");
        r.system.layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(4,6,10)};
        Capacity indexedPlane=Capacity.forRecipe(r,true);
        if(indexedPlane.vertices!=40 || indexedPlane.indices!=60)
            throw new AssertionError("indexed four-vertex mesh omitted from source ring");
        Capacity extended=new Capacity(m.quads,m.vertices,m.indices,true);
        if(!extended.sourceIndexedMaterialStream || extended.uploadBytes-m.uploadBytes!=3L*34*(SOURCE_STRIDE-INDEXED_STRIDE)*4)
            throw new AssertionError("extended ABI upload cost missing");
        Capacity ceiling=new Capacity(1,98304,98304,true);
        Capacity legacy=new Capacity(1,98304,98304);
        if(ceiling.uploadBytes-legacy.uploadBytes!=3L*98304*(SOURCE_STRIDE-INDEXED_STRIDE)*4)
            throw new AssertionError("ring allocation delta missing");
        // The larger legal source mesh must still obey the total upload envelope.
        r.system.layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(38880,38880,1)};
        Capacity large=Capacity.forRecipe(r,true);
        if(large.vertices!=38880 ||large.indices!=38880)
            throw new AssertionError("large source mesh rejected");
        r.system.layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(38880,38880,3)};
        denied(()->Capacity.forRecipe(r,true));
        SolumVfxSystem.Layer sprite=new SolumVfxSystem.Layer(0,0,7);
        sprite.renderer=SolumVfxSystem.RendererType.SPRITE;
        r.system.layers=new SolumVfxSystem.Layer[]{sprite};
        Capacity sourceSprite=Capacity.forRecipe(r,true);
        if(sourceSprite.vertices!=28 ||sourceSprite.indices!=42
                ||sourceSprite.uploadBytes!=3L*(8*4*68+28*SOURCE_STRIDE*4+42*4))
            throw new AssertionError("source sprite indexed upload cost missing");
        sprite.budget=0;denied(()->Capacity.forRecipe(r,true));
        // Two different emitter peaks occur on different frames. Allocate the
        // maximum complete frame, not the sum of unrelated maxima.
        r.source.recordedStateSha256="sourceDigest";r.source.sourceIdentity=new Identity();
        r.source.sourceIdentity.asset="sourceAsset";
        r.system.layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(100,300,2),new SolumVfxSystem.Layer(200,600,2)};
        r.system.layers[0].id="a";r.system.layers[1].id="b";
        SolumVfxRecordedSource recorded=new SolumVfxRecordedSource();
        Capacity exact=Capacity.forRecordedRecipe(r,recorded);
        if(exact.vertices!=400 || exact.indices!=1200 || !exact.recordedCapacity
                || exact.uploadRingSize!=2 || q.uploadRingSize!=3
                || exact.uploadBytes!=2L*(8*4*68+400*SOURCE_STRIDE*4+1200*4))
            throw new AssertionError("finite recorded peaks must preserve complete frames");
        r.system.layers[1].budget=1;denied(()->Capacity.forRecordedRecipe(r,recorded));
        r.system.layers[1].budget=2;r.source.recordedStateSha256="wrong";
        denied(()->Capacity.forRecordedRecipe(r,recorded));r.source.recordedStateSha256=null;
        r.system.layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(100000,100000,2)};
        denied(()->Capacity.forRecipe(r));
        r.system.layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(-1,12,2)};
        denied(()->Capacity.forRecipe(r));
        r.system.layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(5,2,2)};
        denied(()->Capacity.forRecipe(r));
        r.system.layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(5,12,0)};
        denied(()->Capacity.forRecipe(r));
        System.out.println("ACTUAL_COMPONENT_CAPACITY_HOST=PASS");
    }
}
class SolumVfxIndexedMeshBatch {static final int FLOATS_PER_VERTEX=INDEXED_STRIDE,SOURCE_FLOATS_PER_VERTEX=SOURCE_STRIDE;}
class SolumVfxCompiledRecipe {SolumVfxSystem system;int maximumQuads;Source source=new Source();
    static class Source {String recordedStateSha256;Identity sourceIdentity;}}
class Identity {String asset;}
class SolumVfxRecordedSource {
    String system="sourceAsset";String recordedSourceDigest(){return "sourceDigest";}
    int recordedFrameCount(){return 2;}
    int recordedLayerCountAt(String id,int frame){return (id.equals("a")?frame==0:frame==1)?2:0;}
}
class SolumVfxSystem {
    Layer[] layers;boolean valid(){return true;}
    enum RendererType {MESH,SPRITE}
    static class Layer {
        RendererType renderer=RendererType.MESH;String meshResourceId,id;int budget;
        Layer(int vertices,int indices,int budget) {
            this.budget=budget;meshResourceId=vertices+":"+indices;
        }
    }
}
class SolumVfxResourceCatalog {
    static class Resource {int vertexCount,indexCount;}
    static Resource find(String id) {
        String[] p=id.split(":");if(p[0].equals("-1"))return null;
        Resource r=new Resource();r.vertexCount=Integer.parseInt(p[0]);r.indexCount=Integer.parseInt(p[1]);return r;
    }
}
'''.replace("BODY", body).replace("QUAD_LIMIT", str(maximum)).replace("INDEXED_STRIDE", str(stride)).replace("SOURCE_STRIDE",str(source_stride))
        with tempfile.TemporaryDirectory(prefix="solum-capacity-host-") as directory:
            source = Path(directory) / "ComponentCapacityProof.java"
            source.write_text(harness)
            subprocess.run(["javac", "-d", directory, str(source)], check=True, capture_output=True, text=True)
            result = subprocess.run(["java", "-cp", directory, "ComponentCapacityProof"], check=True, capture_output=True, text=True)
            self.assertIn("ACTUAL_COMPONENT_CAPACITY_HOST=PASS", result.stdout)
