"""Bounded edit/history soak in a64MiB JVM; NOT a universal leak proof."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
HARNESS=r'''
package com.solum.engine.vfx;
public class AuthoringStabilityProof {
 static void check(boolean value,String reason){if(!value)throw new AssertionError(reason);}
 static long heap(){System.gc();return Runtime.getRuntime().totalMemory()-Runtime.getRuntime().freeMemory();}
 public static void main(String[]args){
  SolumVfxAuthoringApi api=new SolumVfxAuthoringApi();String id=api.recipe().system.layers[0].id;
  long warm=0;
  for(int i=0;i<1200;i++){
   check(api.setLayerSizeSource(id,SolumVfxParameterSource.constant(.2f+(i%8)*.1f)),api.status());
   check(api.undoDepth()<=32&&api.redoDepth()==0,"history capacity violated");
   if(i%20==0){String exact=api.exportDocument();check(api.undo(),"undo");check(api.redo(),"redo");check(exact.equals(api.exportDocument()),"history state mismatch");}
   if(i==199)warm=heap();
  }
  long end=heap();
  check(api.undoDepth()==32,"history not bounded to32");
  String document=api.exportDocument();long revision=api.documentRevision();
  check(!api.applyIfRevision(revision-1,api.recipe()),"stale accepted");
  check(document.equals(api.exportDocument()),"stale mutated document");
  System.out.println("AUTHORING_SOAK=PASS EDITS=1200 UNDO_REDO_ROUNDS=60 HISTORY=32 HEAP_CAP_MIB=64 WARM_HEAP_BYTES="+warm+" END_HEAP_BYTES="+end+" GPU=NOT_RUN LEAK_FREE_UNIVERSAL=NOT_CLAIMED");
 }
}
'''


class StabilityTests(unittest.TestCase):
    def test_bounded_owner_history_long_edit_run(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'AuthoringStabilityProof.java';source.write_text(HARNESS)
            compile=subprocess.run(['javac','-J-Xmx256m','-sourcepath',str(ROOT/'apps/engine/src/main/java'),
                '-d',str(root),str(source)],capture_output=True,text=True,timeout=60)
            self.assertEqual(compile.returncode,0,compile.stderr[-3000:])
            result=subprocess.run(['java','-Xmx64m','-cp',str(root),'com.solum.engine.vfx.AuthoringStabilityProof'],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr[-3000:])
            self.assertIn('AUTHORING_SOAK=PASS',result.stdout);print(result.stdout.strip())

if __name__=='__main__':unittest.main()
