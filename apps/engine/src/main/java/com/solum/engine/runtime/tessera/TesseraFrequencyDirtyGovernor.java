package com.solum.engine.runtime.tessera;

/**
 * Shared two-phase cadence / dirty-state gate for expensive reusable work.
 *
 * <p>The owner must record a successful update before reuse is possible. Dirty keys, forced
 * refresh, time reversal and reuse failure always fail open to the current full update path.
 * Bounded policies also enforce age/cadence limits; an explicit dirty-only policy may retain a
 * verified immutable snapshot until its authoritative key changes. A decision never pretends
 * that GPU work completed.</p>
 */
public final class TesseraFrequencyDirtyGovernor {
    public enum Decision { UPDATE, REUSE }

    public static final class Policy {
        public final String owner;
        public final long minimumUpdateIntervalNanos;
        public final long maximumStaleNanos;
        public final int maximumConsecutiveReuse;
        public final boolean reuseUntilDirty;

        public Policy(
                String owner,
                long minimumUpdateIntervalNanos,
                long maximumStaleNanos,
                int maximumConsecutiveReuse) {
            this(owner, minimumUpdateIntervalNanos, maximumStaleNanos,
                maximumConsecutiveReuse, false);
        }

        public Policy(
                String owner,
                long minimumUpdateIntervalNanos,
                long maximumStaleNanos,
                int maximumConsecutiveReuse,
                boolean reuseUntilDirty) {
            if (owner == null || owner.trim().isEmpty()) {
                throw new IllegalArgumentException("frequency_dirty_owner_missing");
            }
            if (minimumUpdateIntervalNanos < 0L
                    || maximumStaleNanos < minimumUpdateIntervalNanos
                    || maximumConsecutiveReuse < 0) {
                throw new IllegalArgumentException("frequency_dirty_policy_invalid");
            }
            this.owner = owner;
            this.minimumUpdateIntervalNanos = minimumUpdateIntervalNanos;
            this.maximumStaleNanos = maximumStaleNanos;
            this.maximumConsecutiveReuse = maximumConsecutiveReuse;
            this.reuseUntilDirty = reuseUntilDirty;
        }
    }

    public static final class Snapshot {
        public final String owner;
        public final long updateCount;
        public final long reuseCount;
        public final long forcedUpdateCount;
        public final long failedUpdateCount;
        public final int consecutiveReuse;
        public final long lastSuccessfulUpdateNanos;
        public final long lastDirtyKey;
        public final String status;

        Snapshot(
                Policy policy,
                long updateCount,
                long reuseCount,
                long forcedUpdateCount,
                long failedUpdateCount,
                int consecutiveReuse,
                long lastSuccessfulUpdateNanos,
                long lastDirtyKey,
                String status) {
            owner = policy.owner;
            this.updateCount = updateCount;
            this.reuseCount = reuseCount;
            this.forcedUpdateCount = forcedUpdateCount;
            this.failedUpdateCount = failedUpdateCount;
            this.consecutiveReuse = consecutiveReuse;
            this.lastSuccessfulUpdateNanos = lastSuccessfulUpdateNanos;
            this.lastDirtyKey = lastDirtyKey;
            this.status = status;
        }
    }

    private final Policy policy;
    private long updateCount;
    private long reuseCount;
    private long forcedUpdateCount;
    private long failedUpdateCount;
    private int consecutiveReuse;
    private long lastSuccessfulUpdateNanos = -1L;
    private long lastDirtyKey = Long.MIN_VALUE;
    private String status = "created_waiting_for_first_update";

    public TesseraFrequencyDirtyGovernor(Policy policy) {
        if (policy == null) {
            throw new IllegalArgumentException("frequency_dirty_policy_missing");
        }
        this.policy = policy;
    }

    public synchronized Decision decide(
            long nowNanos,
            long dirtyKey,
            boolean reusableSnapshotReady,
            boolean forceRefresh) {
        String updateReason = null;
        if (lastSuccessfulUpdateNanos < 0L || !reusableSnapshotReady) {
            updateReason = "snapshot_not_ready";
        } else if (nowNanos < lastSuccessfulUpdateNanos) {
            updateReason = "clock_reversed";
        } else if (dirtyKey != lastDirtyKey) {
            updateReason = "dirty_key_changed";
        } else if (forceRefresh) {
            updateReason = "forced_refresh";
        } else if (policy.reuseUntilDirty) {
            status = "reuse_verified_snapshot_until_dirty";
            return Decision.REUSE;
        } else {
            long ageNanos = nowNanos - lastSuccessfulUpdateNanos;
            if (ageNanos >= policy.maximumStaleNanos) {
                updateReason = "maximum_stale_age";
            } else if (consecutiveReuse >= policy.maximumConsecutiveReuse) {
                updateReason = "maximum_consecutive_reuse";
            } else if (ageNanos >= policy.minimumUpdateIntervalNanos) {
                updateReason = "cadence_due";
            }
        }
        if (updateReason != null) {
            if (forceRefresh) forcedUpdateCount++;
            status = "update_" + updateReason;
            return Decision.UPDATE;
        }
        status = "reuse_within_frequency_and_stale_limits";
        return Decision.REUSE;
    }

    public synchronized void recordUpdate(
            long nowNanos, long dirtyKey, boolean success) {
        consecutiveReuse = 0;
        if (!success) {
            failedUpdateCount++;
            status = "update_failed_fail_open_next_frame";
            return;
        }
        updateCount++;
        lastSuccessfulUpdateNanos = nowNanos;
        lastDirtyKey = dirtyKey;
        status = "updated_current_work";
    }

    public synchronized void recordReuse(boolean success) {
        if (!success) {
            consecutiveReuse = 0;
            status = "reuse_failed_fail_open_current_update";
            return;
        }
        reuseCount++;
        if (consecutiveReuse < Integer.MAX_VALUE) consecutiveReuse++;
        status = "reused_verified_snapshot";
    }

    public synchronized void reset(String reason) {
        consecutiveReuse = 0;
        lastSuccessfulUpdateNanos = -1L;
        lastDirtyKey = Long.MIN_VALUE;
        status = "reset_" + safe(reason);
    }

    public synchronized Snapshot snapshot() {
        return new Snapshot(
            policy, updateCount, reuseCount, forcedUpdateCount,
            failedUpdateCount, consecutiveReuse,
            lastSuccessfulUpdateNanos, lastDirtyKey, status);
    }

    private static String safe(String value) {
        if (value == null || value.isEmpty()) return "unknown";
        return value.replace(' ', '_').replace('/', '_');
    }
}
