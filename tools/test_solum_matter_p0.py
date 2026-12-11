#!/usr/bin/env python3
"""Bounded real Java value-contract test, not a physics simulation."""
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
HARNESS = r'''
import com.solum.engine.matter.*;
import java.io.*;
public final class MatterP0 {
  static void check(boolean v) { if (!v) throw new AssertionError(); }
  static void rejected(Runnable r) {
    try { r.run(); } catch (IllegalArgumentException | IllegalStateException expected) { return; }
    throw new AssertionError("invalid accepted");
  }
  public static void main(String[] args) throws Exception {
    SolumMatterProfile p = new SolumMatterProfile("matter.test",1,1000,.4f,.2f,"authored fixture SI");
    ByteArrayOutputStream bytes = new ByteArrayOutputStream();
    p.write(new DataOutputStream(bytes));
    SolumMatterProfile q = SolumMatterProfile.read(new DataInputStream(new ByteArrayInputStream(bytes.toByteArray())));
    check(q.id.equals(p.id) && q.revision == 1 && q.densityKgM3 == 1000
      && q.friction == p.friction && q.restitution == p.restitution && q.provenance.equals(p.provenance));
    for (double bad : new double[]{0,-1,Double.NaN,Double.POSITIVE_INFINITY})
      rejected(() -> new SolumMatterProfile("a",1,bad,.4f,.2f,"x"));
    for (float bad : new float[]{-1,1.1f,Float.NaN,Float.POSITIVE_INFINITY}) {
      rejected(() -> new SolumMatterProfile("a",1,1,bad,.2f,"x"));
      rejected(() -> new SolumMatterProfile("a",1,1,.2f,bad,"x"));
    }
    rejected(() -> new SolumMatterProfile("a",0,1,.2f,.2f,"x"));
    rejected(() -> new SolumMatterProfile("a",1,1,.2f,.2f,""));
    rejected(() -> SolumBodyMatterBinding.solid(p,1,false));
    rejected(() -> SolumBodyMatterBinding.explicit(p,Double.NaN));
    SolumBodyMatterBinding solid = SolumBodyMatterBinding.solid(p,.008,true);
    SolumBodyMatterBinding override = SolumBodyMatterBinding.explicit(p,2);
    check(solid.massKg == 8 && override.massKg == 2 && override.instanceMassOverride
      && !solid.instanceMassOverride && solid.profile == override.profile);
    SolumMatterProfile edited = p.edited(500,.6f,.1f);
    check(edited.revision == 2 && p.revision == 1 && solid.massKg == 8);
    rejected(() -> solid.requireEditable(true));
    solid.requireEditable(false);
    System.out.println("MATTER_P0=PASS SERIALIZATION=true INVALID_REJECT=true SI_MASS=true REVISION=true SHARED_OVERRIDE=true LIVE_EDIT_REJECT=true BACKEND=NOT_CONNECTED");
  }
}
'''
with tempfile.TemporaryDirectory(prefix="solum-matter-p0-") as temp:
    path = pathlib.Path(temp)
    (path / "MatterP0.java").write_text(HARNESS)
    sources = list((ROOT / "apps/engine/src/main/java/com/solum/engine/matter").glob("*.java"))
    subprocess.run(["javac", "-d", temp, *map(str, sources), str(path / "MatterP0.java")], check=True)
    subprocess.run(["java", "-Djava.library.path=" + str(ROOT / "apps/engine/src/main/jniLibs/arm64-v8a"), "-cp", temp, "MatterP0"], check=True)
