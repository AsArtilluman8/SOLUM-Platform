package com.solum.engine.environment.p63;

import android.content.Context;
import android.content.res.AssetFileDescriptor;
import android.media.AudioAttributes;
import android.media.MediaPlayer;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/** Manifest-backed verified weather playback. No generated or synthetic audio is created. */
public final class SolumEnvironmentAudioSystem {
    private static final String MANIFEST = "env/p63/P63_2A_VERIFIED_AUDIO_MANIFEST.json";
    private final Context context;
    private final List<Entry> entries = new ArrayList<>();
    private MediaPlayer player;
    private Entry active;
    private float masterVolume = 0.45f;
    private boolean muted;
    private boolean resumeAfterPause;
    private boolean automaticWeatherEnabled;
    private boolean activeAutomatic;
    private float activeGain = 1.0f;
    private int sequenceIndex;
    private boolean initialized;
    private String status = "not_initialized";
    private String playbackState = "STOPPED";
    private MediaPlayer volumeOwner;
    private int appliedVolumeBits;
    private boolean appliedVolumeValid;
    private long volumeWrites;
    private long volumeSkips;

    public SolumEnvironmentAudioSystem(Context context) {
        this.context = context.getApplicationContext();
    }

    public void initialize() {
        if (initialized) return;
        entries.clear();
        try (InputStream input = context.getAssets().open(MANIFEST)) {
            byte[] bytes = readAll(input);
            JSONObject root = new JSONObject(new String(bytes, "UTF-8"));
            JSONArray array = root.getJSONArray("entries");
            for (int i = 0; i < array.length(); i++) entries.add(Entry.from(array.getJSONObject(i)));
            initialized = true;
            status = "verified_manifest_loaded_entries=" + entries.size()
                + " loopLayers=GAPLESS_CHAIN_SUPPORTED"
                + " mixer=UDW_GLOBAL_DIRECTIONAL_NOT_IMPLEMENTED procedural=false";
        } catch (Throwable error) {
            initialized = false;
            status = "verified_manifest_load_failed_" + safe(error);
            playbackState = "ERROR_MANIFEST";
        }
    }

    public void update(SolumEnvironmentState state, float deltaSeconds) {
        if (state == null) return;
        if (!initialized) initialize();
        setMasterVolume(state.audio.masterVolume);
        setMuted(state.audio.muted);
        if (!automaticWeatherEnabled) {
            state.audio.activeProfile = playbackState;
            return;
        }
        if (state.audio.thunderPendingSeconds <= 0.0f && state.audio.thunderPendingSeconds > -0.5f) {
            state.audio.thunderPendingSeconds = -1.0f;
            playAutomatic("thunder_one_shot",
                Math.max(0.12f, state.audio.interiorAttenuation));
        } else if (activeAutomatic && active != null) {
            float gain = gainForRole(active.semanticRole, state);
            if (gain <= 0.015f && !"thunder_one_shot".equals(active.semanticRole)) {
                stopAll();
            } else {
                activeGain = Math.max(0.0f, Math.min(1.0f, gain));
                applyVolume();
            }
        }
        if (player == null && !muted) {
            String role = preferredWeatherRole(state);
            float gain = gainForRole(role, state);
            if (role != null && gain > 0.045f) playAutomatic(role, gain);
        }
        state.audio.activeProfile = player == null
            ? "verified_weather_idle" : "verified_weather_" + active.semanticRole;
    }

    public void setMasterVolume(float value) {
        masterVolume = SolumCelestialControlState.finiteClamp(value, 0.0f, 1.0f, 0.45f);
        applyVolume();
    }

    public void setMuted(boolean value) {
        muted = value;
        applyVolume();
    }

    public void setAutomaticWeatherEnabled(boolean enabled) {
        automaticWeatherEnabled = enabled;
        if (!enabled && activeAutomatic) stopAll();
    }

    public void playRainHit() { playFirst("rain_surface_hit"); }
    public void playThunder() { playFirst("thunder_one_shot"); }
    public void playWind() { playFirst("wind_whistle_layer"); }

    public void playFirst(String semanticRole) {
        if (!initialized) initialize();
        Entry entry = null;
        for (Entry candidate : entries) {
            if (semanticRole.equals(candidate.semanticRole) && candidate.available()) { entry = candidate; break; }
        }
        if (entry == null) {
            playbackState = "ERROR_NO_VERIFIED_" + semanticRole.toUpperCase(Locale.US);
            status = playbackState;
            return;
        }
        play(entry, 1.0f, false);
    }

    public void play(Entry entry) {
        play(entry, 1.0f, false);
    }

    private void play(Entry entry, float gain, boolean automatic) {
        stopAll();
        if (entry == null || !entry.available()) {
            playbackState = "ERROR_ENTRY_UNAVAILABLE";
            return;
        }
        try {
            MediaPlayer next = new MediaPlayer();
            next.setAudioAttributes(new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_GAME).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build());
            try (AssetFileDescriptor descriptor = context.getAssets().openFd(entry.assetPath)) {
                next.setDataSource(descriptor.getFileDescriptor(), descriptor.getStartOffset(), descriptor.getLength());
            } catch (Throwable compressedAsset) {
                next.setDataSource(copyToCache(entry).getAbsolutePath());
            }
            boolean loopingLayer = entry.semanticRole != null
                && entry.semanticRole.endsWith("_layer");
            if (loopingLayer) {
                // The verified UDS layers (wind/rain/snow/water) are loop assets. A single
                // MediaPlayer with setLooping(true) produces an audible gap/click at the
                // wrap, and the previous no-loop path simply stopped mid-ambience — the
                // reported "обрывок". Gapless chaining via setNextMediaPlayer keeps the
                // verified payload seamless without altering the audio data.
                next.setLooping(false);
                prepareGaplessFollower(entry, next);
            } else {
                next.setLooping(false);
                next.setOnCompletionListener(completed -> {
                    playbackState = "COMPLETED " + entry.verifiedFileName;
                    releasePlayer();
                });
            }
            next.setOnErrorListener((failed, what, extra) -> {
                playbackState = "ERROR_PLAYBACK_" + what + "_" + extra + " " + entry.verifiedFileName;
                releasePlayer();
                return true;
            });
            next.prepare();
            player = next;
            active = entry;
            activeAutomatic = automatic;
            activeGain = Math.max(0.0f, Math.min(1.0f, gain));
            applyVolume();
            next.start();
            playbackState = "PLAYING " + entry.verifiedFileName;
            status = loopingLayer
                ? "verified_wav_playing_gapless_layer_single_voice_adapter"
                : "verified_wav_playing_one_shot_single_voice_adapter";
        } catch (Throwable error) {
            playbackState = "ERROR " + entry.verifiedFileName + " " + safe(error);
            status = "verified_wav_play_failed_" + safe(error);
            releasePlayer();
        }
    }

    public void stopAll() {
        if (player != null) {
            try { player.stop(); } catch (Throwable ignored) { }
        }
        if (followerPlayer != null) {
            try { followerPlayer.release(); } catch (Throwable ignored) { }
            followerPlayer = null;
        }
        releasePlayer();
        playbackState = "STOPPED";
    }

    private MediaPlayer followerPlayer;

    /** Builds the next gapless loop iteration and chains it to the playing instance. */
    private void prepareGaplessFollower(Entry entry, MediaPlayer current) {
        try {
            MediaPlayer follower = new MediaPlayer();
            follower.setAudioAttributes(new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_GAME)
                .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build());
            try (AssetFileDescriptor descriptor = context.getAssets().openFd(entry.assetPath)) {
                follower.setDataSource(descriptor.getFileDescriptor(),
                    descriptor.getStartOffset(), descriptor.getLength());
            } catch (Throwable compressedAsset) {
                follower.setDataSource(copyToCache(entry).getAbsolutePath());
            }
            follower.setLooping(false);
            follower.prepare();
            float chainedGain = activeGain;
            follower.setVolume(chainedGain, chainedGain);
            current.setNextMediaPlayer(follower);
            if (followerPlayer != null) {
                try { followerPlayer.release(); } catch (Throwable ignored) { }
            }
            followerPlayer = follower;
            current.setOnCompletionListener(completed -> {
                try { completed.release(); } catch (Throwable ignored) { }
                if (player == completed) player = follower;
                // The promoted follower is now the active player. Relinquish the follower slot
                // before preparing its successor so the replacement path cannot release the
                // active MediaPlayer and leave player pointing at an invalid native state.
                if (followerPlayer == follower) followerPlayer = null;
                playbackState = "LOOPING " + entry.verifiedFileName;
                prepareGaplessFollower(entry, follower);
            });
        } catch (Throwable error) {
            playbackState = "ERROR_LOOP_CHAIN_" + safe(error);
        }
    }

    public void pause() {
        resumeAfterPause = false;
        if (player != null) {
            try {
                resumeAfterPause = player.isPlaying();
            } catch (Throwable error) {
                playbackState = "PAUSE_STATE_UNAVAILABLE_" + safe(error);
            }
        }
        if (resumeAfterPause) {
            try { player.pause(); playbackState = "PAUSED " + activeName(); } catch (Throwable ignored) { }
        }
    }

    public void resume() {
        if (resumeAfterPause && player != null) {
            try { player.start(); playbackState = "PLAYING " + activeName(); } catch (Throwable error) { playbackState = "ERROR_RESUME_" + safe(error); }
        }
        resumeAfterPause = false;
    }

    public void release() {
        stopAll();
        initialized = false;
        entries.clear();
        status = "released";
    }

    public String getStatus() { return status; }
    public String getPlaybackState() { return playbackState; }
    public long getVolumeWrites() { return volumeWrites; }
    public long getVolumeSkips() { return volumeSkips; }
    public List<Entry> getEntries() { return Collections.unmodifiableList(entries); }

    public String getDiagnosticText() {
        StringBuilder text = new StringBuilder();
        text.append("proceduralAudio=false\nautomaticWeather=").append(automaticWeatherEnabled)
            .append("\nmode=VERIFIED_WAV_SINGLE_VOICE_ADAPTER")
            .append("\nloopLayers=GAPLESS_CHAIN_SUPPORTED")
            .append("\nudwGlobalDirectionalMixer=NOT_IMPLEMENTED")
            .append("\nudwPlayerOcclusionLpf=NOT_IMPLEMENTED")
            .append("\nplayback=").append(playbackState);
        for (Entry entry : entries) {
            text.append("\n").append(entry.verifiedFileName)
                .append(" | ").append(entry.durationSeconds).append("s")
                .append(" | ").append(entry.sampleRate).append("Hz ").append(entry.channels).append("ch")
                .append(" | ").append(entry.provenance).append("/").append(entry.semanticConfidence)
                .append(" | ").append(entry.status);
        }
        return text.toString();
    }

    private void applyVolume() {
        if (player == null) return;
        float applied = muted ? 0.0f : masterVolume * activeGain;
        int bits = Float.floatToIntBits(applied);
        if (appliedVolumeValid && volumeOwner == player
                && appliedVolumeBits == bits) {
            volumeSkips++;
            return;
        }
        try {
            player.setVolume(applied, applied);
            volumeOwner = player;
            appliedVolumeBits = bits;
            appliedVolumeValid = true;
            volumeWrites++;
        } catch (Throwable ignored) {
            appliedVolumeValid = false;
            volumeOwner = null;
        }
    }

    private void playAutomatic(String semanticRole, float gain) {
        List<Entry> matches = new ArrayList<>();
        for (Entry entry : entries) {
            if (semanticRole.equals(entry.semanticRole) && entry.available()) matches.add(entry);
        }
        if (matches.isEmpty()) {
            status = "verified_weather_role_unavailable_" + semanticRole;
            return;
        }
        Entry entry = matches.get(Math.floorMod(sequenceIndex++, matches.size()));
        play(entry, gain, true);
    }

    private static String preferredWeatherRole(SolumEnvironmentState state) {
        if (state.audio.rainGain > 0.08f) {
            return state.audio.rainGain >= 0.55f ? "medium_rain_layer" : "light_rain_layer";
        }
        if (state.audio.snowGain > 0.08f) return "snow_movement_layer";
        if (Math.max(state.audio.windGain, state.audio.sandGain) > 0.20f) return "wind_whistle_layer";
        return null;
    }

    private static float gainForRole(String role, SolumEnvironmentState state) {
        if (role == null) return 0.0f;
        if ("light_rain_layer".equals(role) || "medium_rain_layer".equals(role)) return state.audio.rainGain;
        if ("snow_movement_layer".equals(role)) return state.audio.snowGain;
        if ("wind_whistle_layer".equals(role)) return Math.max(state.audio.windGain, state.audio.sandGain);
        if ("thunder_one_shot".equals(role)) return Math.max(0.12f, state.audio.interiorAttenuation);
        return 1.0f;
    }

    private File copyToCache(Entry entry) throws Exception {
        File dir = new File(context.getCacheDir(), "p63_2a_audio");
        if (!dir.isDirectory() && !dir.mkdirs()) throw new IllegalStateException("audio_cache_dir_unavailable");
        File target = new File(dir, entry.verifiedFileName + ".wav");
        try (InputStream input = context.getAssets().open(entry.assetPath); FileOutputStream output = new FileOutputStream(target, false)) {
            byte[] buffer = new byte[16384];
            int count;
            while ((count = input.read(buffer)) >= 0) if (count > 0) output.write(buffer, 0, count);
        }
        return target;
    }

    private void releasePlayer() {
        MediaPlayer old = player;
        player = null;
        if (volumeOwner == old) {
            volumeOwner = null;
            appliedVolumeValid = false;
        }
        active = null;
        activeAutomatic = false;
        activeGain = 1.0f;
        if (old != null) try { old.release(); } catch (Throwable ignored) { }
    }

    private String activeName() { return active == null ? "none" : active.verifiedFileName; }
    private static String safe(Throwable error) { return error == null ? "unknown" : error.getClass().getSimpleName(); }

    private static byte[] readAll(InputStream input) throws Exception {
        java.io.ByteArrayOutputStream output = new java.io.ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int count;
        while ((count = input.read(buffer)) >= 0) if (count > 0) output.write(buffer, 0, count);
        return output.toByteArray();
    }

    public static final class Entry {
        public final String verifiedFileName;
        public final String assetPath;
        public final String sha256;
        public final String provenance;
        public final String semanticConfidence;
        public final String semanticRole;
        public final String status;
        public final float durationSeconds;
        public final int sampleRate;
        public final int channels;

        private Entry(String verifiedFileName, String assetPath, String sha256, String provenance,
                      String semanticConfidence, String semanticRole, String status,
                      float durationSeconds, int sampleRate, int channels) {
            this.verifiedFileName = verifiedFileName; this.assetPath = assetPath; this.sha256 = sha256;
            this.provenance = provenance; this.semanticConfidence = semanticConfidence; this.semanticRole = semanticRole;
            this.status = status; this.durationSeconds = durationSeconds; this.sampleRate = sampleRate; this.channels = channels;
        }

        static Entry from(JSONObject item) {
            return new Entry(item.optString("verifiedFileName", "unknown"), item.optString("assetPath", ""),
                item.optString("sha256", ""), item.optString("provenance", "UNKNOWN"),
                item.optString("semanticConfidence", "LOW"), item.optString("semanticRole", "UNKNOWN"),
                item.optString("status", "UNAVAILABLE"), (float) item.optDouble("durationSeconds", 0.0),
                item.optInt("sampleRate", 0), item.optInt("channels", 0));
        }

        public boolean available() { return "PACKAGED_LOCAL_PRIVATE".equals(status) && !assetPath.isEmpty(); }
    }
}
