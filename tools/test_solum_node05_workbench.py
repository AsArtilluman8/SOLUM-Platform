#!/usr/bin/env python3
"""Bounded host mechanics for Node05; Android layout/visual acceptance stays explicit."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'apps/engine/src/main/java/com/solum/engine'
MODEL = SRC / 'editor/SolumAdaptiveWorkbenchV1.java'

CODE = r'''
import com.solum.engine.editor.SolumAdaptiveWorkbenchV1;
public final class Node05WorkbenchHost {
  static void ok(boolean value, String reason) {
    if (!value) throw new AssertionError(reason);
  }
  public static void main(String[] args) {
    SolumAdaptiveWorkbenchV1.Layout portrait = SolumAdaptiveWorkbenchV1.resolve(
      1080, 2400, 3f, 0, 90, 0, 120, false);
    ok(portrait.sizeClass == SolumAdaptiveWorkbenchV1.SizeClass.COMPACT_PORTRAIT,
      "portrait_class");
    ok(portrait.dock == SolumAdaptiveWorkbenchV1.Dock.BOTTOM, "portrait_bottom");
    ok(portrait.panelWidthPx + portrait.marginLeftPx + portrait.marginRightPx <= 1080,
      "portrait_safe_width");
    ok(portrait.panelHeightPx + portrait.marginTopPx + portrait.marginBottomPx <= 2400,
      "portrait_safe_height");

    SolumAdaptiveWorkbenchV1.Layout landscape = SolumAdaptiveWorkbenchV1.resolve(
      2400, 1080, 3f, 60, 0, 80, 40, false);
    ok(landscape.sizeClass == SolumAdaptiveWorkbenchV1.SizeClass.COMPACT_LANDSCAPE,
      "landscape_class");
    ok(landscape.dock == SolumAdaptiveWorkbenchV1.Dock.END, "landscape_end");
    ok(landscape.panelWidthPx + landscape.marginLeftPx + landscape.marginRightPx <= 2400,
      "landscape_safe_width");
    ok(landscape.panelHeightPx + landscape.marginTopPx + landscape.marginBottomPx <= 1080,
      "landscape_safe_height");

    SolumAdaptiveWorkbenchV1.Layout tablet = SolumAdaptiveWorkbenchV1.resolve(
      2560, 1600, 2f, 0, 40, 0, 40, false);
    ok(tablet.sizeClass == SolumAdaptiveWorkbenchV1.SizeClass.EXPANDED,
      "tablet_class");
    ok(tablet.twoPaneEditor, "tablet_two_pane_capability");
    SolumAdaptiveWorkbenchV1.Layout collapsed = SolumAdaptiveWorkbenchV1.resolve(
      1080, 2400, 3f, 0, 90, 0, 120, true);
    ok(collapsed.panelHeightPx < portrait.panelHeightPx, "collapsed_smaller");
    System.out.println("NODE05_ADAPTIVE_LAYOUT=PASS");
    System.out.println("PORTRAIT_BOTTOM=PASS LANDSCAPE_END=PASS TABLET_EXPANDED=PASS");
    System.out.println("SAFE_INSETS=PASS");
  }
}
'''

with tempfile.TemporaryDirectory(prefix='solum-node05-') as temp:
    root = Path(temp)
    source = root / 'Node05WorkbenchHost.java'
    source.write_text(CODE)
    subprocess.run(['javac', '-d', temp, str(MODEL), str(source)], check=True)
    subprocess.run(['java', '-cp', temp, 'Node05WorkbenchHost'], check=True)

activity = (SRC / 'FilamentGlbPreviewActivity.java').read_text()
for needle in [
    'SolumAdaptiveWorkbenchV1.SemanticId.VIEWPORT',
    'SolumAdaptiveWorkbenchV1.SemanticId.OUTLINER',
    'SolumAdaptiveWorkbenchV1.SemanticId.INSPECTOR',
    'SolumAdaptiveWorkbenchV1.SemanticId.ASSETS_ENTRY',
    'root.setOnApplyWindowInsetsListener',
    'applyAdaptiveWorkbenchLayout()',
    'activeRoomId.equals(fixture.roomId)',
    'coliseumController.selectFixture(fixtureId)',
    'applyColiseumNumericTransform()',
    'EditorInfo.IME_ACTION_DONE',
]:
    assert needle in activity, needle

controller = (SRC / 'coliseum/SolumColiseumController.java').read_text()
assert 'displayName()' in controller
assert 'selected.displayName()' in activity
assert 'coliseumAuthoringDispatcher.execute(' in activity
print('NODE05_CANONICAL_ADAPTER_WIRING=PASS ANDROID_VISUAL=NOT_TESTED')
