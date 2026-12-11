package com.solum.engine.runtime;

import com.google.android.filament.Camera;
import com.google.android.filament.View;
import com.google.android.filament.Viewport;
import com.solum.engine.environment.p63.SolumCelestialControlState;
import com.solum.engine.environment.p63.SolumEnvironmentController;
import com.solum.engine.environment.p63.SolumEnvironmentState;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.lang.reflect.Array;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;

/** Exact, portable frame input shared by the APK and the Termux Device Twin. */
public final class SolumFrameContext {
    public static final String SCHEMA = "solum.device_twin.frame_context/v2";

    public String codeId = "UNKNOWN";
    public String fixtureId = "SOURCE_CLEAN";
    public final double[] viewMatrix = new double[16];
    public final double[] projectionMatrix = new double[16];
    public final double[] cullingProjectionMatrix = new double[16];
    public final double[] cameraModelMatrix = new double[16];
    public final float[] cameraPosition = new float[3];
    public final float[] cameraForward = new float[3];
    public final float[] cameraUp = new float[3];
    public double verticalFovDegrees;
    public float nearPlane;
    public float farPlane;
    public float cameraAperture;
    public float cameraShutterSpeed;
    public float cameraSensitivity;
    public float cameraFocusDistance;
    public int viewportLeft;
    public int viewportBottom;
    public int viewportWidth;
    public int viewportHeight;
    public int internalWidth;
    public int internalHeight;
    public float renderScaleX = 1.0f;
    public float renderScaleY = 1.0f;
    public boolean postProcessingEnabled = true;
    public int sampleCount = 1;
    public String antiAliasing = "FXAA";
    public String ambientOcclusion = "NONE";
    public int visibleLayers = 0xff;
    public boolean frustumCullingEnabled = true;
    public boolean frontFaceWindingInverted;
    public String dithering = "TEMPORAL";
    public long frameTimeNanos;
    public long frameIndex;
    public long sceneRevision;
    public long environmentRevision;
    public long postRevision;
    public long indirectRevision;
    public JSONObject celestialControls = new JSONObject();
    public JSONObject weatherState = new JSONObject();
    public JSONObject lightingState = new JSONObject();
    public JSONObject assetHashes = new JSONObject();
    /** Low-level output settings not owned by the environment state itself. */
    public JSONObject renderOutputState = new JSONObject();

    public static SolumFrameContext capture(
            Camera camera,
            View view,
            SolumEnvironmentController controller,
            String codeId,
            String fixtureId,
            float requestedRenderScale,
            long frameTimeNanos,
            long frameIndex,
            long sceneRevision,
            JSONObject assetHashes) throws Exception {
        if (camera == null || view == null || controller == null) {
            throw new IllegalArgumentException("frame_context_capture_dependencies_missing");
        }
        SolumFrameContext out = new SolumFrameContext();
        out.codeId = text(codeId, "UNKNOWN");
        out.fixtureId = text(fixtureId, "SOURCE_CLEAN");
        copy(camera.getViewMatrix(new double[16]), out.viewMatrix);
        copy(camera.getProjectionMatrix(new double[16]), out.projectionMatrix);
        copy(camera.getCullingProjectionMatrix(new double[16]),
            out.cullingProjectionMatrix);
        copy(camera.getModelMatrix(new double[16]), out.cameraModelMatrix);
        copy(camera.getPosition(new float[3]), out.cameraPosition);
        copy(camera.getForwardVector(new float[3]), out.cameraForward);
        copy(camera.getUpVector(new float[3]), out.cameraUp);
        out.verticalFovDegrees = camera.getFieldOfViewInDegrees(Camera.Fov.VERTICAL);
        out.nearPlane = camera.getNear();
        out.farPlane = camera.getCullingFar();
        out.cameraAperture = camera.getAperture();
        out.cameraShutterSpeed = camera.getShutterSpeed();
        out.cameraSensitivity = camera.getSensitivity();
        out.cameraFocusDistance = camera.getFocusDistance();
        Viewport viewport = view.getViewport();
        out.viewportLeft = viewport.left;
        out.viewportBottom = viewport.bottom;
        out.viewportWidth = viewport.width;
        out.viewportHeight = viewport.height;
        float[] actualScale = view.getLastDynamicResolutionScale(new float[2]);
        out.renderScaleX = finitePositive(actualScale[0], requestedRenderScale);
        out.renderScaleY = finitePositive(actualScale[1], requestedRenderScale);
        out.internalWidth = Math.max(1, Math.round(out.viewportWidth * out.renderScaleX));
        out.internalHeight = Math.max(1, Math.round(out.viewportHeight * out.renderScaleY));
        out.postProcessingEnabled = view.isPostProcessingEnabled();
        out.sampleCount = view.getSampleCount();
        out.antiAliasing = view.getAntiAliasing().name();
        out.ambientOcclusion = view.getAmbientOcclusion().name();
        out.visibleLayers = view.getVisibleLayers();
        out.frustumCullingEnabled = view.isFrustumCullingEnabled();
        out.frontFaceWindingInverted = view.isFrontFaceWindingInverted();
        out.dithering = view.getDithering().name();
        out.frameTimeNanos = Math.max(0L, frameTimeNanos);
        out.frameIndex = Math.max(0L, frameIndex);
        out.sceneRevision = Math.max(0L, sceneRevision);
        SolumEnvironmentState state = controller.getState();
        if (state != null && state.effective != null) {
            out.environmentRevision = state.effective.environmentRevision;
            out.postRevision = state.effective.postStateRevision;
            out.indirectRevision = state.effective.indirectLightRevision;
        }
        out.celestialControls = snapshotPublicScalars(controller.getCelestialControls());
        removeCelestialReadbacks(out.celestialControls);
        out.weatherState = state == null ? new JSONObject()
            : snapshotPublicScalars(state.weather);
        out.lightingState = state == null ? new JSONObject()
            : snapshotPublicScalars(state.lighting);
        out.assetHashes = assetHashes == null ? new JSONObject()
            : new JSONObject(assetHashes.toString());
        out.renderOutputState = snapshotViewOutputState(view);
        return out;
    }

    /** Applies only authoritative inputs; output/readback fields are never written backwards. */
    public void apply(Camera camera, View view, SolumEnvironmentController controller) {
        if (camera == null || view == null || controller == null) {
            throw new IllegalArgumentException("frame_context_apply_dependencies_missing");
        }
        if (viewportWidth <= 0 || viewportHeight <= 0
                || internalWidth <= 0 || internalHeight <= 0) {
            throw new IllegalStateException("frame_context_extent_invalid");
        }
        camera.setCustomProjection(
            projectionMatrix, cullingProjectionMatrix, nearPlane, farPlane);
        camera.setModelMatrix(cameraModelMatrix);
        camera.setExposure(cameraAperture, cameraShutterSpeed, cameraSensitivity);
        camera.setFocusDistance(cameraFocusDistance);
        view.setViewport(new Viewport(
            viewportLeft, viewportBottom, viewportWidth, viewportHeight));
        View.DynamicResolutionOptions dynamic = view.getDynamicResolutionOptions();
        dynamic.enabled = renderScaleX < 0.9999f || renderScaleY < 0.9999f;
        dynamic.minScale = Math.min(renderScaleX, renderScaleY);
        dynamic.maxScale = Math.max(renderScaleX, renderScaleY);
        dynamic.homogeneousScaling =
            Float.floatToIntBits(renderScaleX) == Float.floatToIntBits(renderScaleY);
        view.setDynamicResolutionOptions(dynamic);
        view.setPostProcessingEnabled(postProcessingEnabled);
        view.setSampleCount(Math.max(1, sampleCount));
        try { view.setAntiAliasing(View.AntiAliasing.valueOf(antiAliasing)); }
        catch (Throwable ignored) { }
        try { view.setAmbientOcclusion(View.AmbientOcclusion.valueOf(ambientOcclusion)); }
        catch (Throwable ignored) { }
        view.setVisibleLayers(0xff, visibleLayers);
        view.setFrustumCullingEnabled(frustumCullingEnabled);
        view.setFrontFaceWindingInverted(frontFaceWindingInverted);
        try { view.setDithering(View.Dithering.valueOf(dithering)); }
        catch (Throwable ignored) { }
        applyPublicScalars(controller.getCelestialControls(), celestialControls);
        controller.setCelestialOnlyMode(true);
        SolumCelestialControlState controls = controller.getCelestialControls();
        controller.setTime(controls.time);
        controller.setTimeSpeed(controls.timeSpeed);
        controller.setTimePaused(controls.timePaused);
        SolumEnvironmentState state = controller.getState();
        if (state != null && state.weather != null) {
            applyPublicScalars(state.weather, weatherState);
        }
        controller.setCameraPosition(
            cameraPosition[0], cameraPosition[1], cameraPosition[2]);
        controller.update(0.0f);
    }

    public JSONObject toJson() throws JSONException {
        JSONObject out = new JSONObject();
        out.put("schema", SCHEMA);
        out.put("codeId", codeId);
        out.put("fixtureId", fixtureId);
        out.put("viewMatrix", doubles(viewMatrix));
        out.put("projectionMatrix", doubles(projectionMatrix));
        out.put("cullingProjectionMatrix", doubles(cullingProjectionMatrix));
        out.put("cameraModelMatrix", doubles(cameraModelMatrix));
        out.put("cameraPosition", floats(cameraPosition));
        out.put("cameraForward", floats(cameraForward));
        out.put("cameraUp", floats(cameraUp));
        out.put("verticalFovDegrees", verticalFovDegrees);
        out.put("nearPlane", nearPlane);
        out.put("farPlane", farPlane);
        JSONObject exposure = new JSONObject();
        exposure.put("aperture", cameraAperture);
        exposure.put("shutterSpeed", cameraShutterSpeed);
        exposure.put("sensitivity", cameraSensitivity);
        exposure.put("focusDistance", cameraFocusDistance);
        out.put("cameraExposure", exposure);
        JSONObject viewport = new JSONObject();
        viewport.put("left", viewportLeft);
        viewport.put("bottom", viewportBottom);
        viewport.put("width", viewportWidth);
        viewport.put("height", viewportHeight);
        out.put("viewport", viewport);
        JSONObject internal = new JSONObject();
        internal.put("width", internalWidth);
        internal.put("height", internalHeight);
        out.put("internalResolution", internal);
        out.put("renderScaleX", renderScaleX);
        out.put("renderScaleY", renderScaleY);
        out.put("postProcessingEnabled", postProcessingEnabled);
        out.put("sampleCount", sampleCount);
        out.put("antiAliasing", antiAliasing);
        out.put("ambientOcclusion", ambientOcclusion);
        out.put("visibleLayers", visibleLayers);
        out.put("frustumCullingEnabled", frustumCullingEnabled);
        out.put("frontFaceWindingInverted", frontFaceWindingInverted);
        out.put("dithering", dithering);
        out.put("frameTimeNanos", frameTimeNanos);
        out.put("frameIndex", frameIndex);
        out.put("sceneRevision", sceneRevision);
        out.put("environmentRevision", environmentRevision);
        out.put("postRevision", postRevision);
        out.put("indirectRevision", indirectRevision);
        out.put("celestialControls", celestialControls);
        out.put("weatherState", weatherState);
        out.put("lightingStateReadback", lightingState);
        out.put("assetHashes", assetHashes);
        out.put("renderOutputState", renderOutputState);
        // Hash the representation that actually crosses the APK / Termux boundary.
        // Android JSON can normalize concrete Number types while serializing and
        // parsing (for example Float to Double), so hashing the in-memory object
        // and then validating the serialized form can reject an unchanged payload.
        JSONObject serialized = new JSONObject(out.toString());
        serialized.put("contextHash", parityHash(serialized));
        serialized.put("payloadHash", payloadHash(serialized));
        verifySerializedHashes(serialized);
        return serialized;
    }

    public String contextHash() throws JSONException {
        return parityHash(toJson());
    }

    public static SolumFrameContext fromJson(JSONObject json) throws JSONException {
        if (json == null || !SCHEMA.equals(json.optString("schema"))) {
            throw new IllegalArgumentException("frame_context_schema_invalid");
        }
        String embedded = json.optString("contextHash", "");
        String actual = parityHash(json);
        if (!embedded.isEmpty() && !embedded.equals(actual)) {
            throw new IllegalArgumentException("frame_context_hash_mismatch");
        }
        String embeddedPayload = json.optString("payloadHash", "");
        String actualPayload = payloadHash(json);
        if (!embeddedPayload.isEmpty() && !embeddedPayload.equals(actualPayload)) {
            throw new IllegalArgumentException("frame_context_payload_hash_mismatch");
        }
        SolumFrameContext out = new SolumFrameContext();
        out.codeId = json.optString("codeId", "UNKNOWN");
        out.fixtureId = json.optString("fixtureId", "SOURCE_CLEAN");
        readDoubles(json.getJSONArray("viewMatrix"), out.viewMatrix);
        readDoubles(json.getJSONArray("projectionMatrix"), out.projectionMatrix);
        JSONArray cullingProjection = json.optJSONArray("cullingProjectionMatrix");
        readDoubles(cullingProjection == null
            ? json.getJSONArray("projectionMatrix") : cullingProjection,
            out.cullingProjectionMatrix);
        readDoubles(json.getJSONArray("cameraModelMatrix"), out.cameraModelMatrix);
        readFloats(json.getJSONArray("cameraPosition"), out.cameraPosition);
        readFloats(json.getJSONArray("cameraForward"), out.cameraForward);
        readFloats(json.getJSONArray("cameraUp"), out.cameraUp);
        out.verticalFovDegrees = json.optDouble("verticalFovDegrees", 45.0);
        out.nearPlane = (float)json.optDouble("nearPlane", 0.05);
        out.farPlane = (float)json.optDouble("farPlane", 1000.0);
        JSONObject exposure = json.optJSONObject("cameraExposure");
        out.cameraAperture = (float)(exposure == null
            ? 16.0 : exposure.optDouble("aperture", 16.0));
        out.cameraShutterSpeed = (float)(exposure == null
            ? 1.0 / 125.0 : exposure.optDouble("shutterSpeed", 1.0 / 125.0));
        out.cameraSensitivity = (float)(exposure == null
            ? 100.0 : exposure.optDouble("sensitivity", 100.0));
        out.cameraFocusDistance = (float)(exposure == null
            ? 1.0 : exposure.optDouble("focusDistance", 1.0));
        JSONObject viewport = json.getJSONObject("viewport");
        out.viewportLeft = viewport.optInt("left", 0);
        out.viewportBottom = viewport.optInt("bottom", 0);
        out.viewportWidth = viewport.getInt("width");
        out.viewportHeight = viewport.getInt("height");
        JSONObject internal = json.getJSONObject("internalResolution");
        out.internalWidth = internal.getInt("width");
        out.internalHeight = internal.getInt("height");
        out.renderScaleX = (float)json.optDouble("renderScaleX", 1.0);
        out.renderScaleY = (float)json.optDouble("renderScaleY", 1.0);
        out.postProcessingEnabled = json.optBoolean("postProcessingEnabled", true);
        out.sampleCount = json.optInt("sampleCount", 1);
        out.antiAliasing = json.optString("antiAliasing", "FXAA");
        out.ambientOcclusion = json.optString("ambientOcclusion", "NONE");
        out.visibleLayers = json.optInt("visibleLayers", 0xff);
        out.frustumCullingEnabled = json.optBoolean("frustumCullingEnabled", true);
        out.frontFaceWindingInverted = json.optBoolean(
            "frontFaceWindingInverted", false);
        out.dithering = json.optString("dithering", "TEMPORAL");
        out.frameTimeNanos = json.optLong("frameTimeNanos", 0L);
        out.frameIndex = json.optLong("frameIndex", 0L);
        out.sceneRevision = json.optLong("sceneRevision", 0L);
        out.environmentRevision = json.optLong("environmentRevision", 0L);
        out.postRevision = json.optLong("postRevision", 0L);
        out.indirectRevision = json.optLong("indirectRevision", 0L);
        out.celestialControls = copyObject(json.optJSONObject("celestialControls"));
        out.weatherState = copyObject(json.optJSONObject("weatherState"));
        out.lightingState = copyObject(json.optJSONObject("lightingStateReadback"));
        out.assetHashes = copyObject(json.optJSONObject("assetHashes"));
        out.renderOutputState = copyObject(json.optJSONObject("renderOutputState"));
        return out;
    }

    /** Canonical authoritative-input object used for APK/Termux replay identity. */
    public JSONObject parityInputs() throws JSONException {
        return parityInputs(toJson());
    }

    private static JSONObject snapshotPublicScalars(Object owner) {
        JSONObject out = new JSONObject();
        if (owner == null) return out;
        List<Field> fields = new ArrayList<>();
        Collections.addAll(fields, owner.getClass().getFields());
        Collections.sort(fields, (left, right) -> left.getName().compareTo(right.getName()));
        for (Field field : fields) {
            if (Modifier.isStatic(field.getModifiers())) continue;
            try {
                Object value = field.get(owner);
                Object jsonValue = scalarJsonValue(value);
                if (jsonValue != null) out.put(field.getName(), jsonValue);
            } catch (Throwable ignored) { }
        }
        return out;
    }

    private static JSONObject snapshotViewOutputState(View view) throws JSONException {
        JSONObject out = new JSONObject();
        View.RenderQuality renderQuality = view.getRenderQuality();
        out.put("hdrColorBufferQuality", renderQuality.hdrColorBuffer.name());

        View.BloomOptions bloom = view.getBloomOptions();
        JSONObject bloomJson = new JSONObject();
        bloomJson.put("enabled", bloom.enabled);
        bloomJson.put("strength", bloom.strength);
        bloomJson.put("resolution", bloom.resolution);
        bloomJson.put("levels", bloom.levels);
        bloomJson.put("blendMode", bloom.blendMode.name());
        bloomJson.put("threshold", bloom.threshold);
        bloomJson.put("highlight", bloom.highlight);
        bloomJson.put("quality", bloom.quality.name());
        bloomJson.put("lensFlare", bloom.lensFlare);
        bloomJson.put("starburst", bloom.starburst);
        bloomJson.put("chromaticAberration", bloom.chromaticAberration);
        bloomJson.put("ghostCount", bloom.ghostCount);
        bloomJson.put("ghostSpacing", bloom.ghostSpacing);
        bloomJson.put("ghostThreshold", bloom.ghostThreshold);
        bloomJson.put("haloThickness", bloom.haloThickness);
        bloomJson.put("haloRadius", bloom.haloRadius);
        bloomJson.put("haloThreshold", bloom.haloThreshold);
        out.put("bloom", bloomJson);

        View.VignetteOptions vignette = view.getVignetteOptions();
        JSONObject vignetteJson = new JSONObject();
        vignetteJson.put("enabled", vignette.enabled);
        vignetteJson.put("midPoint", vignette.midPoint);
        vignetteJson.put("roundness", vignette.roundness);
        vignetteJson.put("feather", vignette.feather);
        vignetteJson.put("color", floats(vignette.color));
        out.put("vignette", vignetteJson);

        View.AmbientOcclusionOptions ao = view.getAmbientOcclusionOptions();
        JSONObject aoJson = new JSONObject();
        aoJson.put("enabled", ao.enabled);
        aoJson.put("aoType", ao.aoType.name());
        aoJson.put("radius", ao.radius);
        aoJson.put("power", ao.power);
        aoJson.put("bias", ao.bias);
        aoJson.put("resolution", ao.resolution);
        aoJson.put("intensity", ao.intensity);
        aoJson.put("bilateralThreshold", ao.bilateralThreshold);
        aoJson.put("quality", ao.quality.name());
        aoJson.put("lowPassFilter", ao.lowPassFilter.name());
        aoJson.put("upsampling", ao.upsampling.name());
        aoJson.put("bentNormals", ao.bentNormals);
        aoJson.put("minHorizonAngleRad", ao.minHorizonAngleRad);
        aoJson.put("ssctEnabled", ao.ssctEnabled);
        aoJson.put("ssctLightConeRad", ao.ssctLightConeRad);
        aoJson.put("ssctShadowDistance", ao.ssctShadowDistance);
        aoJson.put("ssctContactDistanceMax", ao.ssctContactDistanceMax);
        aoJson.put("ssctIntensity", ao.ssctIntensity);
        aoJson.put("ssctLightDirection", floats(ao.ssctLightDirection));
        aoJson.put("ssctDepthBias", ao.ssctDepthBias);
        aoJson.put("ssctDepthSlopeBias", ao.ssctDepthSlopeBias);
        aoJson.put("ssctSampleCount", ao.ssctSampleCount);
        aoJson.put("ssctRayCount", ao.ssctRayCount);
        aoJson.put("gtaoSampleSliceCount", ao.gtaoSampleSliceCount);
        aoJson.put("gtaoSampleStepsPerSlice", ao.gtaoSampleStepsPerSlice);
        aoJson.put("gtaoThicknessHeuristic", ao.gtaoThicknessHeuristic);
        aoJson.put("gtaoUseVisibilityBitmasks", ao.gtaoUseVisibilityBitmasks);
        aoJson.put("gtaoConstThickness", ao.gtaoConstThickness);
        aoJson.put("gtaoLinearThickness", ao.gtaoLinearThickness);
        out.put("ambientOcclusionOptions", aoJson);
        return out;
    }

    private static void removeCelestialReadbacks(JSONObject controls) {
        if (controls == null) return;
        controls.remove("activeSkySource");
        controls.remove("activeMoonTexture");
        controls.remove("moonProvenance");
        controls.remove("postProcessStatus");
        controls.remove("lastCelestialError");
    }

    private static void applyPublicScalars(Object owner, JSONObject values) {
        if (owner == null || values == null) return;
        Iterator<String> keys = values.keys();
        while (keys.hasNext()) {
            String key = keys.next();
            try {
                Field field = owner.getClass().getField(key);
                if (Modifier.isStatic(field.getModifiers())
                        || Modifier.isFinal(field.getModifiers())) {
                    Object existing = field.get(owner);
                    if (existing != null && existing.getClass().isArray()) {
                        JSONArray array = values.optJSONArray(key);
                        if (array != null) writeArray(existing, array);
                    }
                    continue;
                }
                Class<?> type = field.getType();
                if (type == boolean.class) field.setBoolean(owner, values.getBoolean(key));
                else if (type == int.class) field.setInt(owner, values.getInt(key));
                else if (type == long.class) field.setLong(owner, values.getLong(key));
                else if (type == float.class) field.setFloat(owner, (float)values.getDouble(key));
                else if (type == double.class) field.setDouble(owner, values.getDouble(key));
                else if (type == String.class) field.set(owner, values.getString(key));
                else if (type.isEnum()) {
                    @SuppressWarnings({"rawtypes", "unchecked"})
                    Object enumValue = Enum.valueOf((Class<? extends Enum>)type,
                        values.getString(key));
                    field.set(owner, enumValue);
                } else if (type.isArray()) {
                    Object existing = field.get(owner);
                    JSONArray array = values.optJSONArray(key);
                    if (existing != null && array != null) writeArray(existing, array);
                }
            } catch (Throwable ignored) { }
        }
    }

    private static Object scalarJsonValue(Object value) {
        if (value == null) return JSONObject.NULL;
        if (value instanceof Number || value instanceof Boolean
                || value instanceof String) return value;
        if (value instanceof Enum<?>) return ((Enum<?>)value).name();
        if (value.getClass().isArray()) {
            JSONArray out = new JSONArray();
            int count = Array.getLength(value);
            for (int index = 0; index < count; index++) {
                Object item = Array.get(value, index);
                if (item instanceof Number || item instanceof Boolean
                        || item instanceof String) out.put(item);
                else return null;
            }
            return out;
        }
        return null;
    }

    private static void writeArray(Object target, JSONArray values) {
        int count = Math.min(Array.getLength(target), values.length());
        Class<?> component = target.getClass().getComponentType();
        for (int index = 0; index < count; index++) {
            if (component == float.class) Array.setFloat(target, index,
                (float)values.optDouble(index));
            else if (component == double.class) Array.setDouble(target, index,
                values.optDouble(index));
            else if (component == int.class) Array.setInt(target, index,
                values.optInt(index));
            else if (component == long.class) Array.setLong(target, index,
                values.optLong(index));
            else if (component == boolean.class) Array.setBoolean(target, index,
                values.optBoolean(index));
            else if (component == String.class) Array.set(target, index,
                values.optString(index));
        }
    }

    private static String parityHash(JSONObject source) throws JSONException {
        return sha256(canonical(parityInputs(source)));
    }

    private static JSONObject parityInputs(JSONObject source) throws JSONException {
        JSONObject input = new JSONObject();
        input.put("schema", source.optString("schema", SCHEMA));
        input.put("codeId", source.optString("codeId", "UNKNOWN"));
        input.put("fixtureId", source.optString("fixtureId", "SOURCE_CLEAN"));
        copyKey(source, input, "viewMatrix");
        copyKey(source, input, "projectionMatrix");
        copyKey(source, input, "cullingProjectionMatrix");
        copyKey(source, input, "cameraModelMatrix");
        copyKey(source, input, "cameraPosition");
        copyKey(source, input, "cameraForward");
        copyKey(source, input, "cameraUp");
        copyKey(source, input, "verticalFovDegrees");
        copyKey(source, input, "nearPlane");
        copyKey(source, input, "farPlane");
        copyKey(source, input, "cameraExposure");
        copyKey(source, input, "viewport");
        copyKey(source, input, "internalResolution");
        copyKey(source, input, "renderScaleX");
        copyKey(source, input, "renderScaleY");
        copyKey(source, input, "postProcessingEnabled");
        copyKey(source, input, "sampleCount");
        copyKey(source, input, "antiAliasing");
        copyKey(source, input, "ambientOcclusion");
        copyKey(source, input, "visibleLayers");
        copyKey(source, input, "frustumCullingEnabled");
        copyKey(source, input, "frontFaceWindingInverted");
        copyKey(source, input, "dithering");
        copyKey(source, input, "celestialControls");
        copyKey(source, input, "weatherState");
        copyKey(source, input, "assetHashes");
        copyKey(source, input, "renderOutputState");
        return input;
    }

    private static void copyKey(JSONObject source, JSONObject target, String key)
            throws JSONException {
        if (source.has(key)) target.put(key, source.opt(key));
    }

    private static String payloadHash(JSONObject source) throws JSONException {
        JSONObject copy = new JSONObject(source == null ? "{}" : source.toString());
        copy.remove("contextHash");
        copy.remove("payloadHash");
        return sha256(canonical(copy));
    }

    private static String canonical(Object value) throws JSONException {
        if (value == null || value == JSONObject.NULL) return "null";
        if (value instanceof JSONObject) {
            JSONObject object = (JSONObject)value;
            List<String> keys = new ArrayList<>();
            Iterator<String> iterator = object.keys();
            while (iterator.hasNext()) keys.add(iterator.next());
            Collections.sort(keys);
            StringBuilder out = new StringBuilder("{");
            for (int index = 0; index < keys.size(); index++) {
                if (index > 0) out.append(',');
                String key = keys.get(index);
                out.append(JSONObject.quote(key)).append(':')
                    .append(canonical(object.opt(key)));
            }
            return out.append('}').toString();
        }
        if (value instanceof JSONArray) {
            JSONArray array = (JSONArray)value;
            StringBuilder out = new StringBuilder("[");
            for (int index = 0; index < array.length(); index++) {
                if (index > 0) out.append(',');
                out.append(canonical(array.opt(index)));
            }
            return out.append(']').toString();
        }
        if (value instanceof String) return JSONObject.quote((String)value);
        if (value instanceof Number) return canonicalNumber((Number)value);
        if (value instanceof Boolean) return value.toString();
        return JSONObject.quote(String.valueOf(value));
    }

    /** Use the same numeric normalization as Android's JSON writer. */
    private static String canonicalNumber(Number value) throws JSONException {
        return JSONObject.numberToString(value);
    }

    private static void verifySerializedHashes(JSONObject source) throws JSONException {
        JSONObject serialized = new JSONObject(source.toString());
        String embeddedContext = serialized.optString("contextHash", "");
        String embeddedPayload = serialized.optString("payloadHash", "");
        if (!embeddedContext.equals(parityHash(serialized))) {
            throw new IllegalStateException("frame_context_serialized_hash_mismatch");
        }
        if (!embeddedPayload.equals(payloadHash(serialized))) {
            throw new IllegalStateException("frame_context_serialized_payload_hash_mismatch");
        }
    }

    private static String sha256(String value) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256")
                .digest(value.getBytes(StandardCharsets.UTF_8));
            StringBuilder out = new StringBuilder(64);
            for (byte item : digest) out.append(String.format(Locale.US, "%02x", item & 0xff));
            return out.toString();
        } catch (Throwable error) {
            throw new IllegalStateException("frame_context_sha256_unavailable", error);
        }
    }

    private static JSONArray doubles(double[] values) throws JSONException {
        JSONArray out = new JSONArray();
        for (double value : values) out.put(value);
        return out;
    }

    private static JSONArray floats(float[] values) throws JSONException {
        JSONArray out = new JSONArray();
        for (float value : values) out.put(value);
        return out;
    }

    private static void readDoubles(JSONArray source, double[] target) throws JSONException {
        if (source.length() != target.length) throw new IllegalArgumentException("matrix_size_invalid");
        for (int index = 0; index < target.length; index++) target[index] = source.getDouble(index);
    }

    private static void readFloats(JSONArray source, float[] target) throws JSONException {
        if (source.length() != target.length) throw new IllegalArgumentException("vector_size_invalid");
        for (int index = 0; index < target.length; index++) target[index] = (float)source.getDouble(index);
    }

    private static void copy(double[] source, double[] target) {
        System.arraycopy(source, 0, target, 0, Math.min(source.length, target.length));
    }

    private static void copy(float[] source, float[] target) {
        System.arraycopy(source, 0, target, 0, Math.min(source.length, target.length));
    }

    private static float finitePositive(float value, float fallback) {
        float safeFallback = Float.isFinite(fallback) && fallback > 0.0f ? fallback : 1.0f;
        return Float.isFinite(value) && value > 0.0f ? value : safeFallback;
    }

    private static String text(String value, String fallback) {
        return value == null || value.isEmpty() ? fallback : value;
    }

    private static JSONObject copyObject(JSONObject value) throws JSONException {
        return value == null ? new JSONObject() : new JSONObject(value.toString());
    }
}
