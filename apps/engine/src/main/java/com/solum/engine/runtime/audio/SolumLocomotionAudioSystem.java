package com.solum.engine.runtime.audio;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.SoundPool;

import com.solum.engine.runtime.locomotion.SolumAnimationNotifyTimeline;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Random;
import java.util.Set;

/** Plays the hash-gated ULS deer SoundCue slice at exact AnimNotify crossings. */
public final class SolumLocomotionAudioSystem {
    private static final String MANIFEST =
        "private_premium/meadow/audio/deer_hoof_soft/deer_hoof_audio_manifest.json";
    private static final String MANIFEST_SHA256 =
        "decc3349d613275f1f1b16171b54cb8749446a2f7360002f8d83af7ed0942de6";
    private static final String SCHEMA = "solum.private-deer-hoof-audio/v1";
    private static final String VERIFIED_STATUS =
        "VERIFIED_EXACT_ULS_DEER_HOOF_AUDIO_FILAMENT_STAGE_READY";
    private static final int MAX_CONCURRENT = 5;

    private final Context context;
    private final SolumAnimationNotifyTimeline timeline =
        new SolumAnimationNotifyTimeline();
    private final Map<String, Schedule> schedules = new HashMap<>();
    private final List<Integer> soundIds = new ArrayList<>();
    private final Set<Integer> readySoundIds = new HashSet<>();
    private final Random equalWeightRandom = new Random();
    private SoundPool soundPool;
    private float effectiveCueVolume = 0.1f;
    private float masterGain = 1.0f;
    private long notifyEvents;
    private long playedEvents;
    private long skippedNotReady;
    private String status = "not_initialized";

    public SolumLocomotionAudioSystem(Context context) {
        this.context = context.getApplicationContext();
    }

    public void initialize() {
        release();
        try {
            byte[] manifestBytes;
            try (InputStream input = context.getAssets().open(MANIFEST)) {
                manifestBytes = readAll(input);
            }
            if (!MANIFEST_SHA256.equals(sha256(manifestBytes))) {
                throw new IllegalStateException("manifest_hash_mismatch");
            }
            JSONObject root = new JSONObject(new String(manifestBytes, "UTF-8"));
            if (!SCHEMA.equals(root.getString("schema"))
                    || !VERIFIED_STATUS.equals(root.getString("status"))) {
                throw new IllegalStateException("manifest_contract_mismatch");
            }
            JSONObject cue = root.getJSONObject("soundCue");
            if (cue.getInt("maxConcurrentSounds") != MAX_CONCURRENT) {
                throw new IllegalStateException("sound_concurrency_mismatch");
            }
            effectiveCueVolume = (float) cue.getDouble("effectiveVolumeMultiplier");
            if (Math.abs(effectiveCueVolume - 0.1f) > 1.0e-6f) {
                throw new IllegalStateException("sound_volume_mismatch");
            }
            JSONArray scheduleArray = root.getJSONArray("schedules");
            for (int index = 0; index < scheduleArray.length(); index++) {
                Schedule schedule = Schedule.from(scheduleArray.getJSONObject(index));
                if (schedules.put(schedule.animation, schedule) != null) {
                    throw new IllegalStateException("duplicate_animation_schedule");
                }
            }
            if (schedules.size() != 5) {
                throw new IllegalStateException("animation_schedule_count_mismatch");
            }

            soundPool = new SoundPool.Builder()
                .setMaxStreams(MAX_CONCURRENT)
                .setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_GAME)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build())
                .build();
            soundPool.setOnLoadCompleteListener((pool, sampleId, result) -> {
                synchronized (readySoundIds) {
                    if (result == 0) {
                        readySoundIds.add(sampleId);
                        status = readySoundIds.size() == soundIds.size()
                            ? "VERIFIED_READY_" + readySoundIds.size() + "_WAV"
                            : "loading_" + readySoundIds.size() + "_of_" + soundIds.size();
                    } else {
                        status = "load_failed_sample_" + sampleId + "_code_" + result;
                    }
                }
            });
            JSONArray payloads = root.getJSONArray("payloads");
            if (payloads.length() != 7) {
                throw new IllegalStateException("sound_payload_count_mismatch");
            }
            for (int index = 0; index < payloads.length(); index++) {
                JSONObject payload = payloads.getJSONObject(index);
                File cached = copyVerifiedAsset(
                    payload.getString("assetPath"),
                    payload.getString("payloadSha256"));
                int soundId = soundPool.load(cached.getAbsolutePath(), 1);
                if (soundId == 0) throw new IllegalStateException("soundpool_load_rejected");
                soundIds.add(soundId);
            }
            status = "loading_0_of_" + soundIds.size();
        } catch (Throwable error) {
            status = "fail_closed_" + safe(error);
            releasePoolOnly();
            schedules.clear();
            soundIds.clear();
            synchronized (readySoundIds) {
                readySoundIds.clear();
            }
        }
    }

    public void update(
            String animation,
            float actualDurationSeconds,
            double absoluteAnimationSeconds,
            boolean looping) {
        Schedule schedule = schedules.get(animation);
        if (schedule == null || soundPool == null) {
            timeline.reset();
            return;
        }
        if (Math.abs(actualDurationSeconds - schedule.durationSeconds) > 2.0e-4f) {
            status = "fail_closed_animation_duration_" + animation;
            timeline.reset();
            return;
        }
        int events = timeline.advance(
            animation,
            schedule.durationSeconds,
            absoluteAnimationSeconds,
            looping,
            schedule.notifyTimesSeconds);
        notifyEvents += events;
        int admitted = Math.min(events, MAX_CONCURRENT);
        for (int index = 0; index < admitted; index++) playEqualWeightWave();
    }

    public void setMasterGain(float gain) {
        masterGain = Float.isFinite(gain)
            ? Math.max(0.0f, Math.min(1.0f, gain)) : 0.0f;
    }

    public void pause() {
        timeline.reset();
        if (soundPool != null) soundPool.autoPause();
    }

    public void resume() {
        timeline.reset();
        if (soundPool != null) soundPool.autoResume();
    }

    public void release() {
        timeline.reset();
        releasePoolOnly();
        schedules.clear();
        soundIds.clear();
        synchronized (readySoundIds) {
            readySoundIds.clear();
        }
        status = "released";
    }

    public String getStatus() {
        return status + " events=" + notifyEvents + " played=" + playedEvents
            + " pending=" + skippedNotReady;
    }

    private void playEqualWeightWave() {
        if (masterGain <= 0.0f) return;
        List<Integer> ready;
        synchronized (readySoundIds) {
            ready = new ArrayList<>(readySoundIds);
        }
        // SoundNodeRandom owns seven equal weights. Playing from a partially
        // loaded subset would silently change that distribution, so stay closed.
        if (ready.size() != 7) {
            skippedNotReady++;
            return;
        }
        int soundId = ready.get(equalWeightRandom.nextInt(ready.size()));
        float volume = effectiveCueVolume * masterGain;
        int stream = soundPool.play(soundId, volume, volume, 1, 0, 1.0f);
        if (stream == 0) skippedNotReady++;
        else playedEvents++;
    }

    private File copyVerifiedAsset(String assetPath, String expectedHash) throws Exception {
        File directory = new File(context.getCacheDir(), "solum_locomotion_audio");
        if (!directory.exists() && !directory.mkdirs()) {
            throw new IllegalStateException("audio_cache_directory_failed");
        }
        File output = new File(directory, expectedHash + ".wav");
        if (output.isFile() && expectedHash.equals(sha256(output))) return output;
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream input = context.getAssets().open(assetPath);
             FileOutputStream sink = new FileOutputStream(output, false)) {
            byte[] buffer = new byte[16 * 1024];
            int count;
            while ((count = input.read(buffer)) >= 0) {
                if (count == 0) continue;
                sink.write(buffer, 0, count);
                digest.update(buffer, 0, count);
            }
        }
        String actual = hex(digest.digest());
        if (!expectedHash.equals(actual)) {
            if (!output.delete()) output.deleteOnExit();
            throw new IllegalStateException("audio_payload_hash_mismatch");
        }
        return output;
    }

    private void releasePoolOnly() {
        if (soundPool != null) {
            try { soundPool.release(); } catch (Throwable ignored) { }
            soundPool = null;
        }
    }

    private static byte[] readAll(InputStream input) throws Exception {
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        byte[] buffer = new byte[16 * 1024];
        int count;
        while ((count = input.read(buffer)) >= 0) {
            if (count > 0) output.write(buffer, 0, count);
        }
        return output.toByteArray();
    }

    private static String sha256(byte[] bytes) throws Exception {
        return hex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }

    private static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream input = new java.io.FileInputStream(file)) {
            byte[] buffer = new byte[16 * 1024];
            int count;
            while ((count = input.read(buffer)) >= 0) {
                if (count > 0) digest.update(buffer, 0, count);
            }
        }
        return hex(digest.digest());
    }

    private static String hex(byte[] bytes) {
        StringBuilder result = new StringBuilder(bytes.length * 2);
        for (byte value : bytes) {
            result.append(String.format(Locale.US, "%02x", value & 0xff));
        }
        return result.toString();
    }

    private static String safe(Throwable error) {
        String message = error == null ? "unknown" : error.getMessage();
        return (message == null ? error.getClass().getSimpleName() : message)
            .replaceAll("[^A-Za-z0-9_.-]", "_");
    }

    private static final class Schedule {
        final String animation;
        final float durationSeconds;
        final float[] notifyTimesSeconds;

        Schedule(String animation, float durationSeconds, float[] notifyTimesSeconds) {
            this.animation = animation;
            this.durationSeconds = durationSeconds;
            this.notifyTimesSeconds = notifyTimesSeconds;
        }

        static Schedule from(JSONObject value) throws Exception {
            String animation = value.getString("runtimeAnimation");
            float duration = (float) value.getDouble("durationSeconds");
            JSONArray source = value.getJSONArray("notifyTimesSeconds");
            float[] times = new float[source.length()];
            float previous = -1.0f;
            for (int index = 0; index < source.length(); index++) {
                times[index] = (float) source.getDouble(index);
                if (!Float.isFinite(times[index]) || times[index] < previous
                        || times[index] < 0.0f || times[index] > duration + 1.0e-5f) {
                    throw new IllegalStateException("invalid_notify_schedule_" + animation);
                }
                previous = times[index];
            }
            if (times.length == 0 || Math.abs(value.getDouble("notifyChance") - 1.0) > 1.0e-6) {
                throw new IllegalStateException("unsupported_notify_contract_" + animation);
            }
            return new Schedule(animation, duration, times);
        }
    }
}
