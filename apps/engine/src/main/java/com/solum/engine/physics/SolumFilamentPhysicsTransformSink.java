package com.solum.engine.physics;

import com.google.android.filament.Engine;
import com.google.android.filament.TransformManager;

import java.util.HashMap;
import java.util.Map;

/**
 * Filament endpoint for {@link SolumPhysicsSceneBridge}. Registration is deliberately explicit:
 * it cannot acquire a stage/character entity by name or mutate a non-P2 transform.
 */
public final class SolumFilamentPhysicsTransformSink
        implements SolumPhysicsSceneBridge.TransformSink {
    private final Engine engine;
    private final Map<String, Registration> registrations = new HashMap<>();
    private String status = "CREATED";
    private long writes;

    public SolumFilamentPhysicsTransformSink(Engine engine) {
        if (engine == null) throw new IllegalArgumentException("physics_filament_engine_missing");
        this.engine = engine;
    }

    /** The caller must supply an entity created for this physics fixture, never an inferred one. */
    public void registerOwnedFixture(SolumPhysicsSceneBridge.FixtureBinding binding, int entity) {
        if (binding == null || entity == 0) {
            throw new IllegalArgumentException("physics_filament_registration_invalid");
        }
        if (registrations.containsKey(binding.stableId)) {
            throw new IllegalStateException("physics_filament_registration_duplicate");
        }
        TransformManager manager = engine.getTransformManager();
        if (manager.getInstance(entity) == 0) {
            throw new IllegalStateException("physics_filament_transform_instance_missing");
        }
        registrations.put(binding.stableId, new Registration(binding, entity));
        status = "FIXTURE_REGISTERED";
    }

    @Override public void writePhysicsSnapshot(
            SolumPhysicsSceneBridge.FixtureBinding binding,
            SolumPhysicsSceneBridge.Snapshot snapshot) {
        Registration registration = requireExactRegistration(binding);
        if (snapshot == null || snapshot.bodyId != binding.body.bodyId
                || snapshot.bodyGeneration != binding.body.bodyGeneration
                || snapshot.worldGeneration != binding.worldGeneration) {
            status = "OWNER=FilamentSink;REASON=SNAPSHOT_BINDING_MISMATCH;ACTION=LAST_VALID";
            return;
        }
        TransformManager manager = engine.getTransformManager();
        int instance = manager.getInstance(registration.entity);
        if (instance == 0) {
            status = "OWNER=FilamentSink;REASON=TRANSFORM_INSTANCE_MISSING;ACTION=LAST_VALID";
            return;
        }
        manager.setTransform(instance, snapshot.transform.matrix);
        writes++;
        status = "PHYSICS_SNAPSHOT_WRITTEN";
    }

    @Override public void clearPhysicsFixture(SolumPhysicsSceneBridge.FixtureBinding binding) {
        if (binding == null) return;
        Registration registration = registrations.remove(binding.stableId);
        if (registration == null || registration.binding != binding) {
            status = "OWNER=FilamentSink;REASON=CLEAR_UNREGISTERED;ACTION=NOOP";
            return;
        }
        // The bridge owns neither model lifetime nor Scene membership. Its fixture owner removes
        // the explicitly registered entity at the same safe boundary after this callback.
        status = "FIXTURE_UNREGISTERED_NO_SCENE_MUTATION";
    }

    public String status() { return status; }
    public long writes() { return writes; }
    public boolean ownsFixture(String stableId) { return registrations.containsKey(stableId); }

    private Registration requireExactRegistration(SolumPhysicsSceneBridge.FixtureBinding binding) {
        if (binding == null) throw new IllegalArgumentException("physics_filament_binding_missing");
        Registration registration = registrations.get(binding.stableId);
        if (registration == null || registration.binding != binding) {
            throw new IllegalStateException("physics_filament_binding_not_owned");
        }
        return registration;
    }

    private static final class Registration {
        final SolumPhysicsSceneBridge.FixtureBinding binding;
        final int entity;
        Registration(SolumPhysicsSceneBridge.FixtureBinding binding, int entity) {
            this.binding = binding;
            this.entity = entity;
        }
    }
}
