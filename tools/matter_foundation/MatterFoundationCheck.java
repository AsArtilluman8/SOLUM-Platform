package com.solum.engine.physics;

import com.solum.engine.matter.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;

/** Host contracts plus optional real Jolt/JNI checks. Never an Android UI/render proof. */
public final class MatterFoundationCheck {
    static int checks;
    static void check(boolean condition, String name) {
        if (!condition) throw new AssertionError(name);
        checks++; System.out.println("PASS " + name);
    }
    interface Attempt { void run() throws Exception; }
    static void reject(Attempt operation, String name) throws Exception {
        try { operation.run(); }
        catch (IOException | IllegalArgumentException | UnsupportedOperationException expected) { check(true, name); return; }
        throw new AssertionError("UNEXPECTED_ACCEPT:" + name);
    }
    static SolumPhysicsSceneBridge.RigidTransform at(float y) {
        float[] m = SolumPhysicsSceneBridge.RigidTransform.identity().matrix;
        m[13] = y; return new SolumPhysicsSceneBridge.RigidTransform(m);
    }
    static SolumPhysicsSceneBridge.FixtureSpec solid(String id, SolumMatterProfile p, float half) {
        return SolumPhysicsSceneBridge.FixtureSpec.solidBox(id, id + ".visual",
            SolumPhysicsSceneBridge.BodyKind.DYNAMIC, at(2),
            new SolumPhysicsSceneBridge.BoxCollider(half, half, half), p);
    }
    static final class Sink implements SolumPhysicsSceneBridge.TransformSink, SolumPhysicsSceneBridge.ContactSink {
        float y = Float.NaN; int contacts, writes; double postContactPeak;
        public void writePhysicsSnapshot(SolumPhysicsSceneBridge.FixtureBinding binding,
                SolumPhysicsSceneBridge.Snapshot snapshot) {
            if (!binding.stableId.equals("dynamic")) return;
            y = snapshot.transform.matrix[13]; writes++;
            if (contacts > 0) postContactPeak = Math.max(postContactPeak, y);
        }
        public void clearPhysicsFixture(SolumPhysicsSceneBridge.FixtureBinding binding) { }
        public void onCommittedContacts(List<SolumPhysicsSceneBridge.Contact> events, long world, long revision) {
            contacts += events.size();
        }
    }

    public static void main(String[] args) throws Exception {
        Path out = Paths.get(args[0]); Files.createDirectories(out);
        boolean nativeRun = args.length > 1 && args[1].equals("--native");
        check(SolumMatterCatalog.entries().size() == 8, "catalogue_eight");
        reject(() -> SolumMatterCatalog.require("missing"), "unknown_no_silent_fallback");
        reject(() -> SolumMatterCatalog.entries().clear(), "catalogue_immutable");
        Set<String> ids = new HashSet<>();
        for (SolumMatterCatalog.Entry e : SolumMatterCatalog.entries()) {
            SolumMatterProfile p = e.profile;
            check(ids.add(p.id) && SolumMatterCatalog.require(p.id).profile == p, "stable_id_" + p.id);
            SolumPhysicsSceneBridge.FixtureSpec small = solid("small", p, .1f);
            SolumPhysicsSceneBridge.FixtureSpec large = solid("large", p, .2f);
            double mass = small.dynamicMatterBinding.massKg;
            check(Math.abs(mass - p.densityKgM3 * small.collider.solidVolumeM3()) < 1e-9,
                "same_collider_volume_" + p.id);
            check(Math.abs(large.dynamicMatterBinding.massKg / mass - 8) < 1e-9,
                "double_dimensions_eight_mass_" + p.id);
            Path file = out.resolve(p.id + ".smb");
            Files.write(file, SolumPhysicsFixtureCodec.encode(small));
            SolumPhysicsSceneBridge.FixtureSpec restored = SolumPhysicsFixtureCodec.decode(Files.readAllBytes(file));
            check(restored.stableId.equals("small") && restored.rendererFixtureId.equals("small.visual")
                && restored.matterProfile.id.equals(p.id) && restored.matterProfile.revision == p.revision
                && restored.matterProfile.provenance.equals(p.provenance)
                && restored.dynamicMatterBinding.massKg == mass && restored.initialTransform.matrix[13] == 2,
                "disk_reopen_" + p.id);
        }
        SolumMatterProfile base = SolumMatterCatalog.require("solum.wood.oak.dry").profile;
        SolumMatterProfile custom = base.edited(750, .61f, .12f);
        SolumPhysicsSceneBridge.FixtureSpec override = new SolumPhysicsSceneBridge.FixtureSpec("custom", "custom.visual",
            SolumPhysicsSceneBridge.BodyKind.DYNAMIC, at(2), new SolumPhysicsSceneBridge.BoxCollider(.1f,.1f,.1f),
            custom, SolumBodyMatterBinding.explicit(custom, 3.75));
        SolumPhysicsSceneBridge.FixtureSpec restored = SolumPhysicsFixtureCodec.decode(SolumPhysicsFixtureCodec.encode(override));
        check(restored.matterProfile.revision == 2 && restored.matterProfile.densityKgM3 == 750
            && restored.matterProfile.friction == .61f && restored.matterProfile.restitution == .12f
            && restored.dynamicMatterBinding.instanceMassOverride && restored.dynamicMatterBinding.massKg == 3.75
            && base.revision == 1 && base.densityKgM3 == 700, "custom_snapshot_and_override_not_replaced_by_catalogue");
        reject(() -> new SolumPhysicsSceneBridge.FixtureSpec("bad", "bad.visual", SolumPhysicsSceneBridge.BodyKind.DYNAMIC,
            at(2), new SolumPhysicsSceneBridge.BoxCollider(.2f,.2f,.2f), base,
            SolumBodyMatterBinding.solid(base, .008, true)), "stale_scaled_mass_rejected_before_backend");
        byte[] encoded = SolumPhysicsFixtureCodec.encode(override);
        reject(() -> SolumPhysicsFixtureCodec.decode(Arrays.copyOf(encoded, encoded.length - 1)), "truncation_rejected");
        reject(() -> SolumPhysicsFixtureCodec.decode(Arrays.copyOf(encoded, encoded.length + 1)), "trailing_bytes_rejected");
        reject(() -> SolumPhysicsFixtureCodec.decode(new byte[16385]), "decode_budget");
        byte[] newer = encoded.clone(); newer[7] = 2;
        reject(() -> SolumPhysicsFixtureCodec.decode(newer), "newer_schema_rejected");
        byte[] corrupt = encoded.clone(); corrupt[0] = 0;
        reject(() -> SolumPhysicsFixtureCodec.decode(corrupt), "corrupt_magic_rejected");
        SolumPhysicsSceneBridge.FixtureSpec stationary = SolumPhysicsSceneBridge.FixtureSpec.solidBox("ground", "ground.visual",
            SolumPhysicsSceneBridge.BodyKind.STATIC, at(-.1f), new SolumPhysicsSceneBridge.BoxCollider(5,.1f,5), base);
        check(SolumPhysicsFixtureCodec.decode(SolumPhysicsFixtureCodec.encode(stationary)).dynamicMatterBinding == null,
            "static_no_fake_mass");
        byte[] first = SolumPhysicsFixtureCodec.encode(solid("solid", base, .1f));
        check(Arrays.equals(first, SolumPhysicsFixtureCodec.encode(SolumPhysicsFixtureCodec.decode(first))), "canonical_roundtrip");
        override.initialTransform.matrix[0] = 2;
        reject(() -> SolumPhysicsFixtureCodec.encode(override), "mutated_nonrigid_transform_rejected");

        if (nativeRun) runNative(out);
        System.out.println("MATTER_FOUNDATION checks=" + checks + " native=" + nativeRun
            + " APK_UI=NOT_RUN RENDER=NOT_RUN");
    }

    static void runNative(Path out) throws Exception {
        double stonePeak = 0, rubberPeak = 0;
        try (BufferedWriter csv = Files.newBufferedWriter(out.resolve("native_properties.csv"))) {
            csv.write("profile,mass_kg,friction,restitution,contacts,rest_y,post_contact_peak\n");
            for (SolumMatterCatalog.Entry e : SolumMatterCatalog.entries()) {
                Sink sink = new Sink();
                try (SolumJoltPhysicsBackend backend = new SolumJoltPhysicsBackend()) {
                    check(backend.isReady(), "jolt_ready_" + e.profile.id);
                    SolumPhysicsSceneBridge bridge = new SolumPhysicsSceneBridge(backend, sink, sink);
                    SolumPhysicsSceneBridge.FixtureSpec ground = SolumPhysicsSceneBridge.FixtureSpec.solidBox(
                        "ground", "ground.visual", SolumPhysicsSceneBridge.BodyKind.STATIC, at(-.1f),
                        new SolumPhysicsSceneBridge.BoxCollider(5,.1f,5), SolumMatterCatalog.require("solum.stone").profile);
                    bridge.createFixture(ground);
                    // Reopen an actual per-body file BEFORE creating the Jolt body.
                    SolumPhysicsSceneBridge.FixtureSpec spec = solid("dynamic", e.profile, .1f);
                    Path bodyFile = out.resolve("native." + e.profile.id + ".smb");
                    Files.write(bodyFile, SolumPhysicsFixtureCodec.encode(spec));
                    spec = SolumPhysicsFixtureCodec.decode(Files.readAllBytes(bodyFile));
                    SolumPhysicsSceneBridge.FixtureBinding binding = bridge.createFixture(spec);
                    double[] actual = backend.readActualBodyProperties(binding.body);
                    check(Math.abs(actual[0] - spec.dynamicMatterBinding.massKg) < Math.max(.001, actual[0]*1e-5)
                        && Math.abs(actual[1]-e.profile.friction) < 1e-5
                        && Math.abs(actual[2]-e.profile.restitution) < 1e-5, "jolt_actual_properties_" + e.profile.id);
                    bridge.resume(0);
                    for (int tick = 1; tick <= 360; tick++) bridge.advance(tick * 16_666_667L);
                    check(sink.contacts > 0 && sink.writes > 0 && Float.isFinite(sink.y)
                        && sink.y > .05 && sink.y < .2 && bridge.readback().backendFailures == 0,
                        "jolt_drop_contacts_rest_" + e.profile.id);
                    csv.write(String.format(Locale.ROOT,"%s,%.8f,%.6f,%.6f,%d,%.6f,%.6f%n",
                        e.profile.id,actual[0],actual[1],actual[2],sink.contacts,sink.y,sink.postContactPeak));
                    if(e.profile.id.equals("solum.stone")) stonePeak=sink.postContactPeak;
                    if(e.profile.id.equals("solum.rubber")) rubberPeak=sink.postContactPeak;
                    bridge.pause(); bridge.removeFixture("dynamic"); bridge.removeFixture("ground");
                }
            }
        }
        check(rubberPeak > stonePeak + .1, "jolt_rubber_bounce_exceeds_stone");
    }
}
