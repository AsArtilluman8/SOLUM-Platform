"""Source FRichCurve mode -> translator -> canonical Java curve consumer.

Host numerical evidence only, not a rendered effect or a Niagara LUT parity test.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from ueassettool.semantic_adapter import _curve


JAVA = r'''
import java.nio.file.Files;
import java.nio.file.Paths;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
public class ImportedCurveTest {
    public static void main(String[] args) throws Exception {
        float[][] expected = {{.25f,.5f,.75f}, {0f,0f,0f}, {.15625f,.5f,.84375f}};
        for (int mode = 0; mode < 3; mode++) {
            SolumCurveAssetV1 curve = SolumCurveAssetV1.fromSerialized(
                new String(Files.readAllBytes(Paths.get(args[mode])), "UTF-8"));
            for (int sample = 0; sample < 3; sample++) {
                float actual = curve.sample((sample + 1) * .25);
                if (Math.abs(actual - expected[mode][sample]) > 1e-6f)
                    throw new AssertionError("mode=" + mode + " sample=" + sample + " actual=" + actual);
            }
            if (curve.sample(1.0) != 1f) throw new AssertionError("endpoint");
        }
        System.out.println("IMPORTED_RICH_CURVE_CANONICAL_JAVA=PASS");
    }
}
'''


class ImportedCurveRuntimeTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "host JDK unavailable")
    def test_native_receiver_lookup_matches_source_vectors_and_requires_current_index(self):
        repo=Path(__file__).resolve().parents[3]
        harness=r'''
import com.solum.engine.runtime.authoring.SolumCurveAssetV1.NativeLookup;
import com.solum.engine.vfx.SolumVfxParameterSource;
public class NativeCurveTest {
    static void near(float a,float b) {
        if(Math.abs(a-b)>1e-6f)throw new AssertionError(a+" != "+b);
    }
    public static void main(String[] args) {
        String sha="0000000000000000000000000000000000000000000000000000000000000000";
        float[] values={0,4,2};
        NativeLookup lookup=new NativeLookup(values,1,0,1,2,sha);
        values[1]=1000; // receiver must retain its immutable original resource
        float[] times={-1,0,.25f,.5f,1,2}, expected={0,0,2,4,2,2};
        for(boolean gpu:new boolean[]{false,true})
            for(int i=0;i<times.length;i++)near(lookup.sample(times[i],0,gpu),expected[i]);
        NativeLookup vector=new NativeLookup(new float[]{0,1,2,4,3,2},3,0,1,1,sha);
        near(vector.sample(.25f,0,false),1); near(vector.sample(.25f,1,true),1.5f);
        near(vector.sample(.25f,2,false),2);
        NativeLookup color=new NativeLookup(new float[]{0,1,2,1,4,3,2,0},4,0,1,1,sha);
        near(color.sample(.25f,3,false),.75f); near(color.sample(.25f,0,true),1);
        NativeLookup domain=new NativeLookup(new float[]{0,4,2},1,10,.5f,2,sha);
        SolumVfxParameterSource source=SolumVfxParameterSource.nativeCurve(domain,0,false,"current_index");
        // Actual index 10.5, NOT the .99 normalized age supplied to sample().
        near(source.sample(.99f,0,0,0,0,(id,fallback)->10.5f),2);
        try {source.sample(.99f,0,0,0,0);throw new AssertionError("implicit age fallback");}
        catch(IllegalArgumentException required) { }
        try {source.sample(.99f,0,0,0,0,(id,fallback)->fallback);throw new AssertionError("missing current input");}
        catch(IllegalArgumentException required) { }
        if(!source.toCanonicalJson().contains("0x1.0p2"))throw new AssertionError("LUT values missing from recipe identity");
        NativeLookup changed=new NativeLookup(new float[]{0,5,2},1,10,.5f,2,sha);
        if(source.toCanonicalJson().equals(SolumVfxParameterSource.nativeCurve(changed,0,false,"current_index").toCanonicalJson()))
            throw new AssertionError("receiver binding identity lost");
        NativeLookup constant=new NativeLookup(new float[]{3},1,0,0,0,sha);
        near(constant.sample(12,0,true),3);
        System.out.println("NATIVE_CURVE_LOOKUP_PASS_NOT_FULL_DONOR_EXECUTION");
    }
}
'''
        with tempfile.TemporaryDirectory(prefix='solum_native_curve_') as directory:
            root=Path(directory);fixture=root/'NativeCurveTest.java';fixture.write_text(harness)
            owners=[repo/'apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java',
                repo/'apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxParameterSource.java']
            subprocess.run(['javac','-d',str(root),*(str(p) for p in owners),str(fixture)],
                check=True,capture_output=True,text=True,timeout=30)
            run=subprocess.run(['java','-cp',str(root),'NativeCurveTest'],
                check=True,capture_output=True,text=True,timeout=30)
            self.assertIn('NATIVE_CURVE_LOOKUP_PASS',run.stdout)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "host JDK unavailable")
    def test_source_modes_execute_linear_constant_and_cubic_not_swapped(self):
        repo = Path(__file__).resolve().parents[3]
        owner = repo / ("apps/engine/src/main/java/com/solum/engine/runtime/authoring/"
                        "SolumCurveAssetV1.java")
        with tempfile.TemporaryDirectory(prefix="solum_imported_curve_") as directory:
            root = Path(directory)
            harness = root / "ImportedCurveTest.java"
            harness.write_text(JAVA)
            paths = []
            for mode in range(3):
                channel = {"channel": "Curve", "keys": [
                    {"time": float(i), "value": float(i), "interp_mode": mode,
                     "arrive_tangent": 0.0, "leave_tangent": 0.0} for i in (0, 1)]}
                lowered = _curve(channel, 1.0, "fixture.rich_curve")
                lines = ["solum.curve/v1\t" + lowered["asset_id"] + "\t1\t2"]
                for key in lowered["keys"]:
                    lines.append("K\t" + "\t".join(str(key[name]) for name in (
                        "time", "value", "arrive_tangent", "leave_tangent", "interpolation")))
                path = root / (str(mode) + ".curve")
                path.write_text("\n".join(lines) + "\n")
                paths.append(str(path))
            subprocess.run(["javac", "-d", str(root), str(owner), str(harness)],
                           check=True, capture_output=True, text=True, timeout=30)
            result = subprocess.run(["java", "-cp", str(root), "ImportedCurveTest", *paths],
                                    check=True, capture_output=True, text=True, timeout=30)
            self.assertIn("IMPORTED_RICH_CURVE_CANONICAL_JAVA=PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
