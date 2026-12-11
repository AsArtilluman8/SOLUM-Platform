#!/usr/bin/env python3
"""Bounded mathematical checks of existing IK/TRS/retarget owners; no visual/game-feel claims."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import sys

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'apps/engine/src/main/java/com/solum/engine/runtime'
SOURCES = [JAVA / 'animation/SolumTwoBoneIkSolver.java',
           JAVA / 'animation/SolumPoseTransformMixer.java',
           JAVA / 'character/SolumRetargetProfile.java']
HARNESS = r'''
import com.solum.engine.runtime.animation.*;
import com.solum.engine.runtime.character.*;
import java.util.*;
public final class AnimationMathCheck {
    static int checks, failures;
    static void check(boolean value, String label) {
        checks++;
        if (!value) { failures++; if (failures <= 12) System.out.println("FAIL " + label); }
    }
    static double length(double x,double y,double z) { return Math.sqrt(x*x+y*y+z*z); }
    static float[] matrix(float angle, float x) {
        float c=(float)Math.cos(angle),s=(float)Math.sin(angle);
        return new float[]{c,s,0,0,-s,c,0,0,0,0,1,0,x,0,0,1};
    }
    static Map<String,String> bones() {
        Map<String,String> map=new LinkedHashMap<>();
        for(int i=0;i<8;i++)map.put("source"+i,"target"+i);
        return map;
    }
    public static void main(String[] args) {
        SolumTwoBoneIkSolver solver=new SolumTwoBoneIkSolver();
        Random random=new Random(0x534f4c55L);
        for(int i=0;i<2000;i++) {
            float upper=.1f+random.nextFloat()*2,lower=.1f+random.nextFloat()*2;
            float cap=1+random.nextFloat()*.1f;
            float x=.01f+random.nextFloat()*8,y=random.nextFloat()*3,z=random.nextFloat()*3;
            SolumTwoBoneIkSolver.Result r=solver.solve(0,0,0,x,y,z,0,4,0,upper,lower,cap);
            double u=length(r.jointX,r.jointY,r.jointZ),
                l=length(r.endX-r.jointX,r.endY-r.jointY,r.endZ-r.jointZ);
            double expectedScale=Math.max(1, Math.min(length(x,y,z)/(upper+lower),cap));
            check(r.status!=SolumTwoBoneIkSolver.Status.REJECTED
                && Math.abs(u/upper-expectedScale)<.0005 && Math.abs(l/lower-expectedScale)<.0005,
                "IK_uniform_bounded_segment_lengths_"+i);
            check(Float.isFinite(r.jointX)&&Float.isFinite(r.endX),"IK_finite_"+i);
        }
        SolumTwoBoneIkSolver.Result huge=solver.solve(Float.MAX_VALUE,0,0,-Float.MAX_VALUE,0,0,
            0,1,0,1,1,1);
        check(huge.status==SolumTwoBoneIkSolver.Status.REJECTED,"IK_derived_overflow_rejected");
        SolumTwoBoneIkSolver.Result tiny=solver.solve(0,0,0,.001f,0,0,0,1,0,1e-6f,1e-6f,1);
        check(Math.abs(length(tiny.endX,tiny.endY,tiny.endZ)-2e-6)<1e-9,"IK_tiny_limb_reach_bound");
        SolumTwoBoneIkSolver.Result fallback=solver.solve(0,0,0,1,0,0,2,0,0,1,1,1);
        check(fallback.status==SolumTwoBoneIkSolver.Status.SOLVED&&Float.isFinite(fallback.jointY),
            "IK_collinear_pole_stable");
        float[] out=new float[16];
        for(int i=0;i<1000;i++) {
            float angle=(random.nextFloat()-.5f)*6,weight=random.nextFloat();
            float[] base=matrix(0,0),action=matrix(angle,10);
            SolumPoseTransformMixer.mix(base,action,weight,180,out);
            check(Math.abs(out[12]-10*weight)<1e-5,"TRS_translation_"+i);
            check(Math.abs(out[0]*out[0]+out[1]*out[1]-1)<.0001
                &&Math.abs(out[0]*out[4]+out[1]*out[5])<.0001
                &&Math.abs(out[15]-1)<1e-6,"TRS_orthonormal_"+i);
            SolumPoseTransformMixer.mix(base,action,weight,180,base);
            check(Arrays.equals(base,out),"TRS_alias_base_"+i);
        }
        for(float invalid:new float[]{Float.NaN,Float.POSITIVE_INFINITY}) {
            Arrays.fill(out,123);
            boolean rejected=false;
            try { SolumPoseTransformMixer.mix(matrix(0,0),matrix(1,10),invalid,180,out); }
            catch(IllegalArgumentException expected){rejected=true;}
            check(rejected&&out[0]==123,"TRS_invalid_weight_atomic");
        }
        boolean rejected=false;
        try { SolumPoseTransformMixer.mix(matrix(0,0),matrix(1,10),.5f,-1,out); }
        catch(IllegalArgumentException expected){rejected=true;}
        check(rejected,"TRS_negative_angle_cap");
        float[] nonfinite=matrix(0,0);nonfinite[12]=Float.NaN;
        rejected=false;
        try { SolumPoseTransformMixer.mix(nonfinite,matrix(1,10),0,180,out); }
        catch(IllegalArgumentException expected){rejected=true;}
        check(rejected,"TRS_nonfinite_input_even_at_zero_weight");
        Map<String,String> map=bones();
        SolumRetargetProfile profile=new SolumRetargetProfile("test","source","target",1,1,map);
        map.put("source0","changed");
        check(profile.targetBone("source0").equals("target0"),"retarget_defensive_map_copy");
        try {profile.boneMap().clear();check(false,"retarget_immutable");}
        catch(UnsupportedOperationException expected){check(true,"retarget_immutable");}
        for(boolean invalidKey:new boolean[]{false,true}) {
            Map<String,String> invalid=bones();
            if(invalidKey)invalid.put(" ","target");else invalid.put("source0",null);
            rejected=false;
            try {new SolumRetargetProfile("test","source","target",1,1,invalid);}
            catch(IllegalArgumentException expected){rejected=true;}
            check(rejected,"retarget_missing_bone_name");
        }
        System.out.println("ANIMATION_MATH checks="+checks+" failures="+failures+" seed=1397705813");
        if(failures!=0)System.exit(2);
    }
}
'''


def main():
    out = ROOT / '_work/animation_math_20261112'
    if '--after' in sys.argv:
        out = out / 'after'
    out.mkdir(parents=True, exist_ok=True)
    report = dict(OWNER='ANIMATION_MATH_CHECK', stage='STARTED', visual='NOT_ASSESSED',
                  installed_apk='NOT_TOUCHED', seed_hex='534f4c55')
    try:
        with tempfile.TemporaryDirectory(prefix='solum-animation-math-') as temp:
            work = Path(temp)
            harness = work / 'AnimationMathCheck.java'
            harness.write_text(HARNESS)
            subprocess.run(['javac', '-J-Xmx128m', '-d', str(work), *map(str,SOURCES),str(harness)],
                           check=True, timeout=45, capture_output=True, text=True)
            result = subprocess.run(['java','-Xmx96m','-cp',str(work),'AnimationMathCheck'],
                                    capture_output=True, text=True, timeout=15)
            (out/'run.log').write_text(result.stdout+result.stderr)
            print(result.stdout+result.stderr,end='')
            report.update(stage='PASS' if result.returncode==0 else 'FAIL',exit=result.returncode,
                source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in SOURCES})
            if result.returncode:
                raise RuntimeError('MATHEMATICAL_INVARIANTS_FAILED')
    except Exception as error:
        report.update(stage='FAIL',REASON_CODE=type(error).__name__,INPUT_STATE='fixed_seed_math_cases',
            EXPECTED='bounded_correct_IK_TRS_and_retarget_inputs',ACTUAL=str(error),
            ACTION_TAKEN='NO_VISUAL_OR_RUNTIME_COMPLETION_CLAIM')
        raise
    finally:
        (out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
