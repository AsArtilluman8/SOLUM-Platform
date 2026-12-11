#!/usr/bin/env python3
"""Small host contract for P2 bridge lifecycle; its fake Backend is test-only, never a solver claim."""
import pathlib
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "apps/engine/src/main/java/com/solum/engine/physics/SolumPhysicsSceneBridge.java"
MATTER_PROFILE = ROOT / "apps/engine/src/main/java/com/solum/engine/matter/SolumMatterProfile.java"
MATTER_BINDING = ROOT / "apps/engine/src/main/java/com/solum/engine/matter/SolumBodyMatterBinding.java"

TEST = r'''
import com.solum.engine.physics.SolumPhysicsSceneBridge;
import com.solum.engine.matter.SolumMatterProfile;
import com.solum.engine.matter.SolumBodyMatterBinding;
import java.util.*;

public final class SolumPhysicsP2HostTest {
  static void check(boolean v, String code) { if (!v) throw new AssertionError(code); }
  static void rejected(Runnable f, String code) {
    try { f.run(); throw new AssertionError(code + "_accepted"); }
    catch (IllegalStateException expected) { }
  }
  static final class Backend implements SolumPhysicsSceneBridge.Backend {
    long nextId = 1, tick; boolean ready = true, staleSnapshot; int steps, kinematicTargets, staticRebuilds;
    final Map<Long, SolumPhysicsSceneBridge.BodyRef> bodies = new HashMap<>();
    final ArrayDeque<SolumPhysicsSceneBridge.Contact> contacts = new ArrayDeque<>();
    public boolean isReady() { return ready; }
    public SolumPhysicsSceneBridge.BodyRef createFixture(SolumPhysicsSceneBridge.FixtureSpec s) {
      SolumPhysicsSceneBridge.BodyRef b = new SolumPhysicsSceneBridge.BodyRef(nextId++, 1);
      bodies.put(b.bodyId, b); return b;
    }
    public void destroyBody(SolumPhysicsSceneBridge.BodyRef b) { bodies.remove(b.bodyId); }
    public void step(float dt) { check(dt == SolumPhysicsSceneBridge.FIXED_STEP_SECONDS, "fixed_dt"); steps++; tick++; }
    public SolumPhysicsSceneBridge.Snapshot readCommittedSnapshot(SolumPhysicsSceneBridge.BodyRef b) {
      long world = staleSnapshot ? 99 : 1;
      float[] m = SolumPhysicsSceneBridge.RigidTransform.identity().matrix.clone();
      m[13] = tick * .01f;
      return new SolumPhysicsSceneBridge.Snapshot(world, b.bodyId, b.bodyGeneration, tick,
        new SolumPhysicsSceneBridge.RigidTransform(m));
    }
    public List<SolumPhysicsSceneBridge.Contact> drainCommittedContacts() {
      List<SolumPhysicsSceneBridge.Contact> out = new ArrayList<>(contacts); contacts.clear(); return out;
    }
    public void queueKinematicTarget(SolumPhysicsSceneBridge.BodyRef b, SolumPhysicsSceneBridge.RigidTransform t) { kinematicTargets++; }
    public void queueStaticRebuild(SolumPhysicsSceneBridge.BodyRef b, SolumPhysicsSceneBridge.RigidTransform t) { staticRebuilds++; }
  }
  static final class Sink implements SolumPhysicsSceneBridge.TransformSink {
    int writes, clears; final List<String> order = new ArrayList<>();
    public void writePhysicsSnapshot(SolumPhysicsSceneBridge.FixtureBinding b, SolumPhysicsSceneBridge.Snapshot s) { writes++; order.add(b.stableId); }
    public void clearPhysicsFixture(SolumPhysicsSceneBridge.FixtureBinding b) { clears++; }
  }
  static final class ContactSink implements SolumPhysicsSceneBridge.ContactSink {
    int batches, contacts; public void onCommittedContacts(List<SolumPhysicsSceneBridge.Contact> c, long world, long rev) { batches++; contacts += c.size(); }
  }
  static SolumPhysicsSceneBridge.FixtureSpec spec(String name, SolumPhysicsSceneBridge.BodyKind kind) {
    SolumMatterProfile profile = new SolumMatterProfile("matter." + name, 1, 1000, .4f, 0, "P2 host fixture");
    SolumBodyMatterBinding binding = kind == SolumPhysicsSceneBridge.BodyKind.DYNAMIC
      ? SolumBodyMatterBinding.explicit(profile, 8) : null;
    return new SolumPhysicsSceneBridge.FixtureSpec(name, "fixture." + name, kind,
      SolumPhysicsSceneBridge.RigidTransform.identity(),
      new SolumPhysicsSceneBridge.BoxCollider(.1f, .1f, .1f), profile, binding);
  }
  static SolumPhysicsSceneBridge.Contact contact(SolumPhysicsSceneBridge.BodyRef a, SolumPhysicsSceneBridge.BodyRef b, long world) {
    return new SolumPhysicsSceneBridge.Contact(SolumPhysicsSceneBridge.ContactPhase.BEGIN, world, 1,
      a.bodyId, a.bodyGeneration, b.bodyId, b.bodyGeneration, new float[]{0,0,0}, new float[]{0,1,0}, Float.NaN);
  }
  public static void main(String[] args) {
    Backend backend = new Backend(); Sink sink = new Sink(); ContactSink contacts = new ContactSink();
    SolumPhysicsSceneBridge bridge = new SolumPhysicsSceneBridge(backend, sink, contacts);
    SolumPhysicsSceneBridge.FixtureBinding dynamic = bridge.createFixture(spec("dynamic", SolumPhysicsSceneBridge.BodyKind.DYNAMIC));
    SolumPhysicsSceneBridge.FixtureBinding kinematic = bridge.createFixture(spec("kinematic", SolumPhysicsSceneBridge.BodyKind.KINEMATIC));
    SolumPhysicsSceneBridge.FixtureBinding statik = bridge.createFixture(spec("static", SolumPhysicsSceneBridge.BodyKind.STATIC));
    bridge.queueStaticRebuild("static", SolumPhysicsSceneBridge.RigidTransform.identity());
    bridge.commitPausedStaticRebuilds(); check(backend.staticRebuilds == 1, "paused_static_safe_boundary");
    bridge.resume(0); bridge.queueKinematicTarget("kinematic", SolumPhysicsSceneBridge.RigidTransform.identity());
    rejected(() -> bridge.queueStaticRebuild("static", SolumPhysicsSceneBridge.RigidTransform.identity()), "live_static_edit");
    bridge.advance(0); bridge.advance(34_000_000L);
    check(backend.steps == 2, "bounded_fixed_steps"); check(backend.kinematicTargets == 1, "kinematic_queued_to_step");
    check(sink.writes == 6 && bridge.readback().transformWrites == 6, "one_write_per_fixture_per_snapshot");
    backend.contacts.add(contact(dynamic.body, statik.body, 1)); bridge.advance(51_000_000L);
    check(contacts.contacts == 1, "committed_contact_delivered");
    backend.contacts.add(contact(dynamic.body, statik.body, 99)); bridge.advance(68_000_000L);
    check(contacts.contacts == 1 && bridge.readback().staleContactsRejected == 1, "stale_contact_rejected");
    int beforeStale = sink.writes; backend.staleSnapshot = true; bridge.advance(85_000_000L);
    check(sink.writes == beforeStale && bridge.readback().status == SolumPhysicsSceneBridge.Status.SNAPSHOT_REJECTED_STALE && bridge.readback().staleSnapshotsRejected == 3, "stale_snapshot_last_valid");
    backend.staleSnapshot = false; bridge.pause(); bridge.resume(100_000_000L); bridge.advance(1_500_000_000L);
    check(bridge.readback().discardedWallSeconds > 1.0f && bridge.readback().backlogSeconds <= SolumPhysicsSceneBridge.MAX_BACKLOG_SECONDS, "wall_backlog_bounded");
    bridge.removeFixture("dynamic"); check(sink.clears == 1, "fixture_clear");
    bridge.removeFixture("kinematic"); bridge.removeFixture("static"); bridge.resetWorldGeneration();
    float[] scaled = SolumPhysicsSceneBridge.RigidTransform.identity().matrix.clone(); scaled[0] = 2;
    try { new SolumPhysicsSceneBridge.RigidTransform(scaled); throw new AssertionError("scale_silent"); }
    catch (IllegalArgumentException expected) { }
    System.out.println("PHYSICS_P2_HOST=PASS FIXED_STEP=true ONE_TRANSFORM_WRITER=true PAUSE_BACKLOG=true STALE_CONTACT=true SOURCE_LAST_VALID=true NO_SOLVER_CLAIM=true");
  }
}
'''

def main():
    with tempfile.TemporaryDirectory(prefix="solum_physics_p2_") as temp:
        temp = pathlib.Path(temp)
        source_out = temp / "com/solum/engine/physics/SolumPhysicsSceneBridge.java"
        source_out.parent.mkdir(parents=True)
        shutil.copy2(SOURCE, source_out)
        matter_out = temp / "com/solum/engine/matter"
        matter_out.mkdir(parents=True)
        shutil.copy2(MATTER_PROFILE, matter_out / MATTER_PROFILE.name)
        shutil.copy2(MATTER_BINDING, matter_out / MATTER_BINDING.name)
        shutil.copy2(MATTER_PROFILE.with_name("SolumMatterNative.java"), matter_out / "SolumMatterNative.java")
        test_file = temp / "SolumPhysicsP2HostTest.java"
        test_file.write_text(TEST)
        subprocess.run(["javac", "-d", str(temp), str(source_out),
                        str(matter_out / MATTER_PROFILE.name),
                        str(matter_out / MATTER_BINDING.name), str(matter_out / "SolumMatterNative.java"), str(test_file)], check=True)
        subprocess.run(["java", "-Djava.library.path=" + str(ROOT / "apps/engine/src/main/jniLibs/arm64-v8a"), "-cp", str(temp), "SolumPhysicsP2HostTest"], check=True)

if __name__ == "__main__":
    main()
