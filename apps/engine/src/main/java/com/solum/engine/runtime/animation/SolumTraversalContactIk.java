package com.solum.engine.runtime.animation;

import com.solum.engine.runtime.locomotion.SolumTraversalActionProfile;
import com.solum.engine.runtime.locomotion.SolumTraversalObstacle;
import com.solum.engine.runtime.locomotion.SolumTraversalQuery;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Bounded SOLUM traversal-contact owner.
 *
 * <p>Targets come from the measured obstacle/landing surface and the already-authored pose.
 * This class does not move the character root and does not claim UE Control Rig equivalence.</p>
 */
public final class SolumTraversalContactIk {
    public static final String ID = "SOLUM_TRAVERSAL_CONTACT_IK_V1";
    public static final float MAXIMUM_STRETCH_RATIO = 1.03f;
    private static final float CONTACT_RESPONSE_PER_SECOND = 10.0f;
    private static final float LANDING_PHASE_START = 0.65f;
    private static final float CONTACT_LOCK_THRESHOLD = 0.05f;

    public static final class ChainPose {
        public final String id;
        public final float rootX, rootY, rootZ;
        public final float jointX, jointY, jointZ;
        public final float endX, endY, endZ;
        public final float upperLength, lowerLength;

        public ChainPose(String id,
                float rootX, float rootY, float rootZ,
                float jointX, float jointY, float jointZ,
                float endX, float endY, float endZ) {
            this.id = text(id, "chain_id");
            requireFinite(rootX, rootY, rootZ, jointX, jointY, jointZ,
                endX, endY, endZ);
            this.rootX = rootX; this.rootY = rootY; this.rootZ = rootZ;
            this.jointX = jointX; this.jointY = jointY; this.jointZ = jointZ;
            this.endX = endX; this.endY = endY; this.endZ = endZ;
            upperLength = distance(rootX, rootY, rootZ, jointX, jointY, jointZ);
            lowerLength = distance(jointX, jointY, jointZ, endX, endY, endZ);
            if (!(upperLength > 1.0e-4f) || !(lowerLength > 1.0e-4f)) {
                throw new IllegalArgumentException("chain_length_invalid_" + id);
            }
        }
    }

    public static final class LimbResult {
        public final String id;
        public final float weight;
        public final boolean locked;
        public final SolumContactTarget target;
        public final SolumTwoBoneIkSolver.Result solve;

        private LimbResult(String id, float weight, boolean locked,
                SolumContactTarget target, SolumTwoBoneIkSolver.Result solve) {
            this.id = id;
            this.weight = weight;
            this.locked = locked;
            this.target = target;
            this.solve = solve;
        }

        public boolean active() {
            return weight > 0.0f && target != null && solve != null
                && solve.status == SolumTwoBoneIkSolver.Status.SOLVED;
        }
    }

    public static final class Frame {
        public final LimbResult leftHand, rightHand, leftFoot, rightFoot;
        public final float pelvisOffsetY;
        public final String status;

        private Frame(LimbResult leftHand, LimbResult rightHand,
                LimbResult leftFoot, LimbResult rightFoot,
                float pelvisOffsetY, String status) {
            this.leftHand = leftHand; this.rightHand = rightHand;
            this.leftFoot = leftFoot; this.rightFoot = rightFoot;
            this.pelvisOffsetY = pelvisOffsetY;
            this.status = status;
        }

        public int activeLimbCount() {
            int count = 0;
            if (leftHand.active()) count++;
            if (rightHand.active()) count++;
            if (leftFoot.active()) count++;
            if (rightFoot.active()) count++;
            return count;
        }

        /** Local transforms intentionally touched by the final adapter. */
        public List<String> intendedBoneWrites() {
            ArrayList<String> result = new ArrayList<>();
            addChain(result, leftHand, "upperarm_l", "lowerarm_l");
            addChain(result, rightHand, "upperarm_r", "lowerarm_r");
            addChain(result, leftFoot, "thigh_l", "calf_l");
            addChain(result, rightFoot, "thigh_r", "calf_r");
            if (Math.abs(pelvisOffsetY) > 1.0e-6f) result.add("pelvis");
            return Collections.unmodifiableList(result);
        }

        private static void addChain(
                List<String> output, LimbResult result, String upper, String lower) {
            if (result.active()) { output.add(upper); output.add(lower); }
        }
    }

    private static final class Lock {
        float x, y, z, weight;
        boolean active;

        void reset() { active = false; weight = 0.0f; }
    }

    private final SolumTwoBoneIkSolver solver = new SolumTwoBoneIkSolver();
    private final Lock leftHandLock = new Lock();
    private final Lock rightHandLock = new Lock();
    private final Lock leftFootLock = new Lock();
    private final Lock rightFootLock = new Lock();

    public void reset() {
        leftHandLock.reset(); rightHandLock.reset();
        leftFootLock.reset(); rightFootLock.reset();
    }

    public Frame update(
            SolumTraversalQuery.Action action,
            SolumTraversalActionProfile.LandingPolicy landingPolicy,
            SolumTraversalObstacle obstacle,
            float normalizedPhase,
            float landingX, float landingY, float landingZ,
            ChainPose leftArm, ChainPose rightArm,
            ChainPose leftLeg, ChainPose rightLeg,
            float deltaSeconds) {
        requireFinite(normalizedPhase, landingX, landingY, landingZ, deltaSeconds);
        if (action == null || action == SolumTraversalQuery.Action.NONE
                || landingPolicy == null || obstacle == null
                || leftArm == null || rightArm == null
                || leftLeg == null || rightLeg == null
                || deltaSeconds < 0.0f) {
            reset();
            return inactive("invalid_or_inactive_traversal");
        }
        float phase = clamp(normalizedPhase, 0.0f, 1.0f);
        boolean handsEligible = action == SolumTraversalQuery.Action.VAULT
            || action == SolumTraversalQuery.Action.MANTLE
            || action == SolumTraversalQuery.Action.CLIMB;
        float handEnvelope = handsEligible
            ? (float)Math.sin(Math.PI * phase) : 0.0f;
        float landingEnvelope = clamp(
            (phase - LANDING_PHASE_START) / (1.0f - LANDING_PHASE_START),
            0.0f, 1.0f);

        LimbResult leftHand = solveTop(
            leftArm, leftHandLock, obstacle, handEnvelope, deltaSeconds);
        LimbResult rightHand = solveTop(
            rightArm, rightHandLock, obstacle, handEnvelope, deltaSeconds);
        LimbResult leftFoot = solveLanding(
            leftLeg, leftFootLock, landingPolicy, obstacle,
            landingY, landingEnvelope, deltaSeconds);
        LimbResult rightFoot = solveLanding(
            rightLeg, rightFootLock, landingPolicy, obstacle,
            landingY, landingEnvelope, deltaSeconds);
        float pelvis = recommendedPelvisOffset(
            leftLeg, rightLeg, landingY, landingEnvelope);
        int active = (leftHand.active() ? 1 : 0) + (rightHand.active() ? 1 : 0)
            + (leftFoot.active() ? 1 : 0) + (rightFoot.active() ? 1 : 0);
        return new Frame(leftHand, rightHand, leftFoot, rightFoot, pelvis,
            active == 0 ? "active_no_contact_in_authored_pose"
                : "active_bounded_contacts_" + active);
    }

    public float previewPelvisOffset(
            ChainPose leftLeg, ChainPose rightLeg,
            float landingY, float normalizedPhase) {
        requireFinite(landingY, normalizedPhase);
        float landingEnvelope = clamp(
            (clamp(normalizedPhase, 0.0f, 1.0f) - LANDING_PHASE_START)
                / (1.0f - LANDING_PHASE_START), 0.0f, 1.0f);
        return recommendedPelvisOffset(leftLeg, rightLeg, landingY, landingEnvelope);
    }

    private LimbResult solveTop(ChainPose pose, Lock lock,
            SolumTraversalObstacle obstacle, float envelope, float dt) {
        float x = clamp(pose.endX, obstacle.minX, obstacle.maxX);
        float y = obstacle.maxY;
        float z = clamp(pose.endZ, obstacle.minZ, obstacle.maxZ);
        return solve(pose, lock, x, y, z, 0.0f, 1.0f, 0.0f, envelope, dt);
    }

    private LimbResult solveLanding(ChainPose pose, Lock lock,
            SolumTraversalActionProfile.LandingPolicy policy,
            SolumTraversalObstacle obstacle, float landingY,
            float envelope, float dt) {
        float x = pose.endX;
        float z = pose.endZ;
        float y = landingY;
        if (policy == SolumTraversalActionProfile.LandingPolicy.PLATFORM_TOP) {
            x = clamp(x, obstacle.minX, obstacle.maxX);
            z = clamp(z, obstacle.minZ, obstacle.maxZ);
            y = obstacle.maxY;
        }
        return solve(pose, lock, x, y, z, 0.0f, 1.0f, 0.0f, envelope, dt);
    }

    private LimbResult solve(ChainPose pose, Lock lock,
            float targetX, float targetY, float targetZ,
            float normalX, float normalY, float normalZ,
            float envelope, float dt) {
        float endDistance = distance(
            pose.endX, pose.endY, pose.endZ, targetX, targetY, targetZ);
        float proximity = clamp(1.0f - endDistance / pose.lowerLength, 0.0f, 1.0f);
        float requested = envelope * proximity;
        if (!lock.active && requested >= CONTACT_LOCK_THRESHOLD) {
            lock.active = true;
            lock.x = targetX; lock.y = targetY; lock.z = targetZ;
        }
        if (envelope <= 1.0e-4f || requested <= 1.0e-4f) lock.active = false;
        float x = lock.active ? lock.x : targetX;
        float y = lock.active ? lock.y : targetY;
        float z = lock.active ? lock.z : targetZ;
        SolumTwoBoneIkSolver.Result result = solver.solve(
            pose.rootX, pose.rootY, pose.rootZ, x, y, z,
            pose.jointX, pose.jointY + pose.upperLength, pose.jointZ,
            pose.upperLength, pose.lowerLength, MAXIMUM_STRETCH_RATIO);
        if (result.status != SolumTwoBoneIkSolver.Status.SOLVED) {
            requested = 0.0f;
            lock.active = false;
        }
        lock.weight = moveTowards(
            lock.weight, requested, CONTACT_RESPONSE_PER_SECOND * dt);
        SolumContactTarget target = new SolumContactTarget(
            pose.id, x, y, z, normalX, normalY, normalZ, lock.weight);
        return new LimbResult(pose.id, lock.weight, lock.active, target, result);
    }

    private static float recommendedPelvisOffset(
            ChainPose left, ChainPose right, float landingY, float envelope) {
        if (envelope <= 0.0f) return 0.0f;
        float leftExcess = verticalReachExcess(left, landingY);
        float rightExcess = verticalReachExcess(right, landingY);
        float excess = Math.max(0.0f, Math.max(leftExcess, rightExcess));
        float averageLeg = (left.upperLength + left.lowerLength
            + right.upperLength + right.lowerLength) * 0.25f;
        return -Math.min(excess, averageLeg * 0.05f) * envelope;
    }

    private static float verticalReachExcess(ChainPose pose, float landingY) {
        float targetDistance = distance(
            pose.rootX, pose.rootY, pose.rootZ,
            pose.endX, landingY, pose.endZ);
        return targetDistance
            - (pose.upperLength + pose.lowerLength) * MAXIMUM_STRETCH_RATIO;
    }

    private Frame inactive(String status) {
        LimbResult none = new LimbResult("none", 0.0f, false, null, null);
        return new Frame(none, none, none, none, 0.0f, status);
    }

    private static float moveTowards(float value, float target, float maximumDelta) {
        if (value < target) return Math.min(target, value + maximumDelta);
        return Math.max(target, value - maximumDelta);
    }

    private static float distance(
            float ax, float ay, float az, float bx, float by, float bz) {
        float x = bx - ax, y = by - ay, z = bz - az;
        return (float)Math.sqrt(x * x + y * y + z * z);
    }

    private static float clamp(float value, float minimum, float maximum) {
        return Math.max(minimum, Math.min(maximum, value));
    }

    private static String text(String value, String label) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + "_missing");
        }
        return value;
    }

    private static void requireFinite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) {
            throw new IllegalArgumentException("traversal_contact_non_finite");
        }
    }
}
