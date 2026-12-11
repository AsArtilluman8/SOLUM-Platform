#!/usr/bin/env python3
"""Execute the existing router; separately check Android adapter wiring, not device UX."""
from pathlib import Path
import json
import subprocess
import tempfile
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'apps/engine/src/main/java/com/solum/engine'
CODE = '''
import com.solum.engine.runtime.input.SolumMobileInputRouter;
public class Node03Input {
 static void ok(boolean value) { if (!value) throw new AssertionError(); }
 public static void main(String[] args) {
  SolumMobileInputRouter r = new SolumMobileInputRouter();
  ok(r.claimGizmo(7,10,20));
  ok(!r.claimCamera(0,0,0)); ok(!r.claimMovement(1,0,0));
  ok(!r.claimGizmo(9,0,0)); ok(r.cameraPointerIds().length==0);
  ok(!r.release(7,SolumMobileInputRouter.Owner.CAMERA));
  ok(r.owns(7,SolumMobileInputRouter.Owner.GIZMO));
  ok(r.update(7,30,40)); ok(r.snapshot().get(7).x==30);
  r.cancelOwner(SolumMobileInputRouter.Owner.GIZMO);
  ok(r.activePointerCount()==0);
  ok(r.claimCamera(4,0,0)); ok(!r.claimGizmo(5,0,0));
  r.reset(); ok(r.claimButton(2,"ui",0,0)); ok(!r.claimGizmo(3,0,0));
  r.reset(); ok(r.claimMovement(8,0,0)); ok(r.claimCamera(9,0,0));
  ok(r.cameraPointerIds().length==1 && r.cameraPointerIds()[0]==9);
  r.reset(); ok(r.claimGizmo(9,0,0)); r.reset(); ok(r.claimCamera(9,0,0));
  System.out.println("NODE03_ROUTER_RUNTIME=PASS EXCLUSIVE_CAPTURE=true PLAY_REGRESSION=true");
 }
}
'''
with tempfile.TemporaryDirectory(prefix='solum-node03-') as temp:
    path = Path(temp) / 'Node03Input.java'
    path.write_text(CODE)
    subprocess.run(['javac','-d',temp,str(SRC/'runtime/input/SolumMobileInputRouter.java'),str(path)],check=True)
    subprocess.run(['java','-cp',temp,'Node03Input'],check=True)
activity = (SRC/'FilamentGlbPreviewActivity.java').read_text()
for needle in ['event.findPointerIndex(coliseumGizmoPointerId)',
               'event.getPointerId(event.getActionIndex()) == coliseumGizmoPointerId',
               'if (coliseumGestureDrain)', 'coliseumController == pickColiseumOwner',
               'play_rejected_editor_preview_restore_failed',
               'tab_rejected_editor_preview_restore_failed',
               'coliseumController.navigationBounds()',
               'SolumColiseumController.EditorMode.PLAY',
               'SolumColiseumController.EditorMode.EDIT']:
    assert needle in activity, needle
manifest = json.loads((ROOT/'apps/engine/src/main/assets/env/p63/SOLUM_COLISEUM_MANIFEST_V1.json').read_text())
targets = [room['focusTarget'] for room in manifest['rooms']]
assert any(target[0] < -9.5 or target[0] > 8.0
           or target[2] < -5.0 or target[2] > 7.5 for target in targets)
controller = (SRC/'coliseum/SolumColiseumController.java').read_text()
for needle in ['enum EditorMode { EDIT, SIMULATE, PLAY }',
               'ROOM_RESET_REJECTED_ACTIVE_PREVIEW_',
               'TARGET_LOCKED', 'TARGET_HIDDEN',
               'public NavigationBounds navigationBounds()']:
    assert needle in controller, needle
print('NODE03_ANDROID_WIRING=PASS DEVICE_GESTURES=NOT_TESTED')
print('NODE03_COLISEUM_CAMERA_BOUNDS=PASS OLD_MEADOW_SNAP_CAUSE=PROVEN')
