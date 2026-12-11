package com.solum.engine.runtime.testing;

import java.util.Arrays;
import java.util.Collections;
import java.util.EnumSet;
import java.util.List;

/** Small reusable, data-driven scenario contract for SOLUM runtime diagnostics. */
public final class SolumTestScenarioV1 {
    public enum SystemTarget {
        FIELD, SENSUS, TESSERA, CONDUCTOR, CARDINAL, CLOUD, SHADOW
    }

    public enum Phase {
        STATIC, WALK, RUN, CAMERA_SLOW_ROTATE, CAMERA_FAST_ROTATE,
        CAMERA_CUT, SETTLE
    }

    public enum CameraAction { HOLD, MOVE_PATH, ROTATE_SLOW, ROTATE_FAST, CUT }
    public enum ActorAction { NONE, GENERIC_ACTOR_WALK, GENERIC_ACTOR_RUN, GENERIC_ANIMATED_ACTOR }
    public enum TimeAction { HOLD, DAY, SUNSET, NIGHT }
    public enum RestorePolicy { SOURCE_AND_SCENE, PREVIOUS_STATE }

    public static final class Step {
        public final Phase phase;
        public final long durationMs;
        public final CameraAction camera;
        public final ActorAction actor;
        public final TimeAction time;
        public final boolean capture;

        public Step(Phase phase, long durationMs, CameraAction camera,
                ActorAction actor, TimeAction time, boolean capture) {
            this.phase = phase;
            this.durationMs = Math.max(250L, durationMs);
            this.camera = camera;
            this.actor = actor;
            this.time = time;
            this.capture = capture;
        }
    }

    public final String id;
    public final EnumSet<SystemTarget> targets;
    public final List<Step> steps;
    public final RestorePolicy restorePolicy;

    public SolumTestScenarioV1(String id, EnumSet<SystemTarget> targets,
            RestorePolicy restorePolicy, Step... steps) {
        this.id = id;
        this.targets = targets.clone();
        this.restorePolicy = restorePolicy;
        this.steps = Collections.unmodifiableList(Arrays.asList(steps));
    }

    public long durationMs() {
        long total = 0L;
        for (Step step : steps) total += step.durationMs;
        return total;
    }

    public static final SolumTestScenarioV1 QUICK_STACK = new SolumTestScenarioV1(
        "QUICK_STACK",
        EnumSet.of(SystemTarget.FIELD, SystemTarget.SENSUS,
            SystemTarget.TESSERA, SystemTarget.CONDUCTOR, SystemTarget.CARDINAL),
        RestorePolicy.SOURCE_AND_SCENE,
        step(Phase.STATIC, 3_000, CameraAction.HOLD, ActorAction.NONE),
        step(Phase.WALK, 3_000, CameraAction.MOVE_PATH, ActorAction.GENERIC_ACTOR_WALK),
        step(Phase.RUN, 4_000, CameraAction.MOVE_PATH, ActorAction.GENERIC_ACTOR_RUN),
        step(Phase.CAMERA_FAST_ROTATE, 3_000, CameraAction.ROTATE_FAST,
            ActorAction.GENERIC_ANIMATED_ACTOR),
        new Step(Phase.STATIC, 3_000, CameraAction.HOLD,
            ActorAction.NONE, TimeAction.SUNSET, true),
        new Step(Phase.STATIC, 3_000, CameraAction.HOLD,
            ActorAction.NONE, TimeAction.DAY, true),
        step(Phase.SETTLE, 3_000, CameraAction.HOLD, ActorAction.NONE));

    public static final SolumTestScenarioV1 MOTION_STRESS = new SolumTestScenarioV1(
        "MOTION_STRESS",
        EnumSet.of(SystemTarget.FIELD, SystemTarget.SENSUS,
            SystemTarget.TESSERA, SystemTarget.CARDINAL),
        RestorePolicy.SOURCE_AND_SCENE,
        step(Phase.RUN, 5_000, CameraAction.MOVE_PATH, ActorAction.GENERIC_ACTOR_RUN),
        step(Phase.CAMERA_SLOW_ROTATE, 4_000, CameraAction.ROTATE_SLOW,
            ActorAction.GENERIC_ACTOR_RUN),
        step(Phase.CAMERA_FAST_ROTATE, 4_000, CameraAction.ROTATE_FAST,
            ActorAction.GENERIC_ANIMATED_ACTOR),
        step(Phase.SETTLE, 3_000, CameraAction.HOLD, ActorAction.NONE));

    public static final SolumTestScenarioV1 TESSERA_VALIDITY = new SolumTestScenarioV1(
        "TESSERA_VALIDITY", EnumSet.of(SystemTarget.TESSERA, SystemTarget.FIELD),
        RestorePolicy.SOURCE_AND_SCENE,
        step(Phase.STATIC, 4_000, CameraAction.HOLD, ActorAction.NONE),
        step(Phase.CAMERA_SLOW_ROTATE, 4_000, CameraAction.ROTATE_SLOW,
            ActorAction.NONE),
        step(Phase.RUN, 4_000, CameraAction.HOLD, ActorAction.GENERIC_ACTOR_RUN),
        step(Phase.SETTLE, 4_000, CameraAction.HOLD, ActorAction.NONE));

    public static final SolumTestScenarioV1 SENSUS_ADMISSION = new SolumTestScenarioV1(
        "SENSUS_ADMISSION", EnumSet.of(SystemTarget.SENSUS,
            SystemTarget.CONDUCTOR, SystemTarget.CARDINAL),
        RestorePolicy.SOURCE_AND_SCENE,
        step(Phase.STATIC, 4_000, CameraAction.HOLD, ActorAction.NONE),
        step(Phase.CAMERA_SLOW_ROTATE, 5_000, CameraAction.ROTATE_SLOW,
            ActorAction.NONE),
        step(Phase.CAMERA_FAST_ROTATE, 4_000, CameraAction.ROTATE_FAST,
            ActorAction.NONE),
        step(Phase.SETTLE, 3_000, CameraAction.HOLD, ActorAction.NONE));

    public static final SolumTestScenarioV1 VISUAL_DAY_NIGHT = new SolumTestScenarioV1(
        "VISUAL_DAY_NIGHT", EnumSet.of(SystemTarget.FIELD, SystemTarget.CLOUD,
            SystemTarget.SHADOW), RestorePolicy.SOURCE_AND_SCENE,
        new Step(Phase.STATIC, 4_000, CameraAction.HOLD,
            ActorAction.NONE, TimeAction.DAY, true),
        new Step(Phase.STATIC, 4_000, CameraAction.HOLD,
            ActorAction.NONE, TimeAction.SUNSET, true),
        new Step(Phase.STATIC, 4_000, CameraAction.HOLD,
            ActorAction.NONE, TimeAction.NIGHT, true),
        step(Phase.SETTLE, 3_000, CameraAction.HOLD, ActorAction.NONE));

    public static final List<SolumTestScenarioV1> PREPARED =
        Collections.unmodifiableList(Arrays.asList(
            QUICK_STACK, MOTION_STRESS, TESSERA_VALIDITY,
            SENSUS_ADMISSION, VISUAL_DAY_NIGHT));

    private static Step step(Phase phase, long durationMs,
            CameraAction camera, ActorAction actor) {
        return new Step(phase, durationMs, camera, actor, TimeAction.HOLD, true);
    }
}
