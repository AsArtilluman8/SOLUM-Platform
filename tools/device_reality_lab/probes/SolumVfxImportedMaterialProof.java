package com.solum.engine.vfx;

import android.content.res.AssetManager;
import com.google.android.filament.*;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import org.json.*;
import java.io.*;
import java.nio.ByteBuffer;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.EnumSet;

/** Bounded WIP input projection, NOT accepted importer output. One existing presenter. */
final class SolumVfxImportedMaterialProof implements SolumFilamentHeroVfxPresenter.PreparedMaterialProvider {
    private final Engine engine;
    private final JSONObject[] manifests;
    private final Material[] programs;
    private SolumVfxResourceCatalog.ImportedScope previewResources;

    SolumVfxImportedMaterialProof(Engine engine, AssetManager assets) throws Exception {
        this.engine = engine;
        JSONObject root = new JSONObject(new String(
            read(assets,"env/p63/vfx/hero/imported_wip/manifest.json"),"UTF-8"));
        if (!root.getBoolean("diagnosticOnly")) {
            throw new IllegalArgumentException("wip_manifest_not_diagnostic");
        }
        if ("solum.imported.material.wip-bundle/v1".equals(root.getString("schema"))) {
            JSONArray bindings = root.getJSONArray("bindings");
            if (bindings.length() < 1 || bindings.length() > SolumVfxSystem.MAX_LAYERS) {
                throw new IllegalArgumentException("wip_bundle_binding_count");
            }
            manifests = new JSONObject[bindings.length()];
            for (int index = 0; index < manifests.length; index++) {
                manifests[index] = new JSONObject(new String(
                    read(assets, bindings.getString(index)), "UTF-8"));
            }
        } else if ("solum.imported.material.wip/v1".equals(root.getString("schema"))) {
            manifests = new JSONObject[] {root};
        } else {
            throw new IllegalArgumentException("wip_manifest_schema_invalid");
        }
        programs = new Material[manifests.length];
        for (int index = 0; index < manifests.length; index++) {
            JSONObject manifest = manifests[index];
            if (!"solum.imported.material.wip/v1".equals(manifest.getString("schema"))
                    || !manifest.getBoolean("diagnosticOnly")) {
                throw new IllegalArgumentException("wip_binding_manifest_invalid_" + index);
            }
            byte[] binary = read(assets,manifest.getString("programPath"));
            StringBuilder hash = new StringBuilder();
            for (byte v : MessageDigest.getInstance("SHA-256").digest(binary))
                hash.append(String.format("%02x",v&255));
            if (!hash.toString().equals(manifest.getString("programHash")))
                throw new IllegalArgumentException("wip_program_hash_mismatch_" + index);
            programs[index] = new Material.Builder().payload(
                ByteBuffer.wrap(binary),binary.length).build(engine);
            System.out.println("IMPORTED_MATERIAL_WIP=ACTIVE BINDING=" + index
                + " LAYERS=" + manifest.getJSONArray("layers")
                + " LIMITS="+manifest.getJSONArray("limits"));
        }
        if (manifests.length == 1 && manifests[0].has("singleMeshPreview")) {
            JSONObject mesh=manifests[0].getJSONObject("singleMeshPreview");
            previewResources=SolumVfxResourceCatalog.installImported(new SolumVfxResourceCatalog.Resource[]{
                new SolumVfxResourceCatalog.Resource(mesh.getString("id"),
                    SolumVfxResourceCatalog.Type.MESH,mesh.getString("path"),true,1L,
                    SolumVfxResourceCatalog.MaterialPath.NONE,
                    SolumVfxResourceCatalog.ColorSpace.LINEAR_DATA,
                    SolumVfxResourceCatalog.AlphaSemantic.NONE,
                    SolumVfxResourceCatalog.Wrap.CLAMP,0,0,mesh.getInt("bytes"),mesh.getString("sha256"),
                    mesh.getInt("vertices"),mesh.getInt("indices"),
                    SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP)});
        }
    }

    public MaterialInstance create(SolumVfxSystem.Layer layer, SolumFilamentHeroVfxPresenter owner) throws Exception {
        int binding = findBinding(layer.id);
        if (binding < 0) return null;
        JSONObject manifest = manifests[binding];
        Material program = programs[binding];
        MaterialInstance instance=program.createInstance();
        try {
            JSONArray textures=manifest.getJSONArray("textures");
            for (int i=0;i<textures.length();i++) {
                JSONObject t=textures.getJSONObject(i);
                SolumVfxResourceCatalog.Resource descriptor=new SolumVfxResourceCatalog.Resource(
                    t.getString("id"),SolumVfxResourceCatalog.Type.TEXTURE,t.getString("path"),true,1,
                    SolumVfxResourceCatalog.MaterialPath.NONE,SolumVfxResourceCatalog.ColorSpace.valueOf(t.getString("colorSpace")),
                    SolumVfxResourceCatalog.AlphaSemantic.DATA_MASK,SolumVfxResourceCatalog.Wrap.valueOf(t.getString("wrap")),
                    t.getInt("width"),t.getInt("height"),t.getInt("bytes"),t.getString("sha256"),0,0,
                    SolumVfxResourceCatalog.MeshCoordinateBasis.SOLUM_Y_UP,
                    SolumVfxResourceCatalog.SampleChannels.valueOf(t.optString("sample_channels","IDENTITY")));
                TextureSampler sampler=new TextureSampler(TextureSampler.MinFilter.LINEAR,TextureSampler.MagFilter.LINEAR,
                    "REPEAT".equals(t.getString("wrap")) ? TextureSampler.WrapMode.REPEAT : TextureSampler.WrapMode.CLAMP_TO_EDGE);
                instance.setParameter(t.getString("parameter"),owner.ensureTexture(descriptor),sampler);
            }
            JSONObject uniforms=manifest.getJSONObject("uniforms");
            java.util.Iterator<String> names=uniforms.keys();
            while(names.hasNext()) {
                String name=names.next();
                instance.setParameter(name,(float)uniforms.getDouble(name));
            }
            if (program.hasParameter("gameTime")) instance.setParameter("gameTime",0.0f);
            if (program.hasParameter("realTime")) instance.setParameter("realTime",0.0f);
            if (program.hasParameter("subUvGrid")) {
                instance.setParameter("subUvGrid",
                    (float)layer.material.flipbookColumns,
                    (float)layer.material.flipbookRows);
                System.out.println("IMPORTED_SUBUV_GRID LAYER=" + layer.id
                    + " COLUMNS=" + layer.material.flipbookColumns
                    + " ROWS=" + layer.material.flipbookRows
                    + " BLEND_SOURCE=CUSTOM0_Y");
            }
            if (program.hasParameter("dynamic0Bound")) {
                boolean hasStream = findLayer(manifest.optJSONArray("motionInputs"), layer.id) != null;
                if (!hasStream) throw new IllegalArgumentException(
                    "wip_dynamic0_stream_missing_" + layer.id);
                instance.setParameter("dynamic0Bound", true);
            }
            System.out.println("IMPORTED_MATERIAL_BOUND LAYER="+layer.id
                +" OLD_GRAPH_SELECTED=0 DYNAMIC0="
                +(program.hasParameter("dynamic0Bound") ? "PARTICLE_CUSTOM2" : "NOT_REQUIRED")
                +" WIP=1");
            return instance;
        } catch (Exception e) { engine.destroyMaterialInstance(instance); throw e; }
    }

    /**
     * Projects importer-owned streams into ordinary canonical modules. The manifest, not an
     * effect or asset name, owns the mapping. Unsupported interpolation or a missing target layer
     * fails before compilation so the old material path cannot silently consume defaults.
     */
    SolumVfxRecipe applyRuntimeInputs(SolumVfxRecipe recipe) throws Exception {
        if (recipe == null || recipe.system == null) {
            throw new IllegalArgumentException("wip_motion_recipe_missing");
        }
        SolumVfxSystem.Layer[] layers = recipe.system.layers.clone();
        boolean[] touched = new boolean[layers.length];
        int dynamicCount = 0, rotationCount = 0;
        int runtimeLayerCount = 0;
        int expectedDynamic = 0, expectedRotation = 0, expectedRuntimeLayers = 0;
        for (JSONObject manifest : manifests) {
            runtimeLayerCount += applyRuntimeLayers(manifest, layers, touched);
            dynamicCount += applyDynamicStreams(manifest, layers, touched);
            rotationCount += applyRotationStreams(manifest, layers, touched);
            JSONArray runtimeLayers = manifest.optJSONArray("runtimeLayers");
            JSONArray dynamics = manifest.optJSONArray("motionInputs");
            JSONArray rotations = manifest.optJSONArray("rotationInputs");
            expectedRuntimeLayers += runtimeLayers == null ? 0 : runtimeLayers.length();
            expectedDynamic += dynamics == null ? 0 : dynamics.length();
            expectedRotation += rotations == null ? 0 : rotations.length();
        }
        if (runtimeLayerCount != expectedRuntimeLayers || dynamicCount != expectedDynamic
                || rotationCount != expectedRotation) {
            throw new IllegalArgumentException("wip_motion_layer_mapping_incomplete_expected_"
                + expectedRuntimeLayers + "_" + expectedDynamic + "_" + expectedRotation
                + "_actual_" + runtimeLayerCount + "_" + dynamicCount + "_" + rotationCount);
        }
        System.out.println("IMPORTED_RUNTIME_INPUTS=BOUND RUNTIME_LAYERS=" + runtimeLayerCount
            + " DYNAMIC0_LAYERS=" + dynamicCount
            + " ROTATION_LAYERS=" + rotationCount + " ASSET_NAME_BRANCHES=0");
        if (previewResources != null) {
            JSONObject mesh=manifests[0].getJSONObject("singleMeshPreview");
            int selected=findLayer(layers,mesh.getString("layer"));
            if (selected < 0) throw new IllegalArgumentException("wip_preview_layer_missing");
            SolumVfxSystem.Layer layer=layers[selected];
            if (layer.renderer != SolumVfxSystem.RendererType.MESH)
                throw new IllegalArgumentException("wip_preview_requires_mesh");
            layers=new SolumVfxSystem.Layer[]{new SolumVfxSystem.Layer(
                layer.id,layer.revision+1L,layer.enabled,layer.space,layer.spawnShape,
                layer.renderer,layer.surfaceFilter,layer.budget,layer.lifetime,layer.spawnRadius,
                layer.size,layer.material,layer.modules,layer.events,mesh.getString("id"),
                layer.maskResourceId,layer.coverageMode)};
            System.out.println("SINGLE_SOURCE_MESH_MATERIAL_WIP="+mesh.getString("sourceIdentity")
                +" MOTION=REFERENCE_PRESET_NOT_EXACT_SOURCE_SIMULATION");
        }
        return recipe.withSystem(recipe.system.withLayers(layers));
    }

    private static int applyRuntimeLayers(
            JSONObject manifest, SolumVfxSystem.Layer[] layers, boolean[] touched)
            throws Exception {
        JSONArray rows = manifest.optJSONArray("runtimeLayers");
        if (rows == null) return 0;
        int applied = 0;
        for (int index = 0; index < rows.length(); index++) {
            JSONObject row = rows.getJSONObject(index);
            String layerId = row.getString("layer");
            int layerIndex = findLayer(layers, layerId);
            if (layerIndex < 0) throw new IllegalArgumentException(
                "wip_runtime_target_layer_missing_" + layerId);
            SolumVfxSystem.Layer source = layers[layerIndex];
            SolumVfxSystem.Space space = SolumVfxSystem.Space.valueOf(row.getString("space"));
            if (space == SolumVfxSystem.Space.ENTITY
                    && !"OWNER_COMPONENT_REQUIRED".equals(row.getString("attachment"))) {
                throw new IllegalArgumentException("wip_runtime_local_attachment_unproven_" + layerId);
            }
            SolumVfxParameterSource lifetime = parameterSource(
                row.getJSONObject("lifetime"), layerId, 10);
            SolumVfxParameterSource size = parameterSource(
                row.getJSONObject("size"), layerId, 11);
            JSONArray rgba = row.getJSONArray("particleColor");
            if (rgba.length() != 4) throw new IllegalArgumentException(
                "wip_runtime_particle_color_width_" + layerId);
            SolumVfxColorSource color = SolumVfxColorSource.constant(
                finiteFloat(rgba.getDouble(0), "color_r"),
                finiteFloat(rgba.getDouble(1), "color_g"),
                finiteFloat(rgba.getDouble(2), "color_b"),
                finiteFloat(rgba.getDouble(3), "color_a"));
            JSONArray moduleRows = row.getJSONArray("modules");
            ArrayList<SolumVfxSystem.Module> imported = new ArrayList<>();
            EnumSet<SolumVfxSystem.ModuleType> replaced = EnumSet.noneOf(
                SolumVfxSystem.ModuleType.class);
            for (int moduleIndex = 0; moduleIndex < moduleRows.length(); moduleIndex++) {
                JSONObject moduleRow = moduleRows.getJSONObject(moduleIndex);
                String sourceType = moduleRow.getString("type");
                SolumVfxSystem.ModuleType type;
                SolumVfxSystem.Module module;
                if ("MESH_INITIAL_ROTATION_TURNS".equals(sourceType)) {
                    type = SolumVfxSystem.ModuleType.MESH_INITIAL_ROTATION;
                    JSONObject value = moduleRow.getJSONObject("value");
                    if (!"CONSTANT".equals(value.getString("kind"))) {
                        throw new IllegalArgumentException(
                            "wip_runtime_initial_rotation_not_constant_" + layerId);
                    }
                    module = SolumVfxSystem.Module.scalar("imported_mesh_initial_rotation", type,
                        SolumVfxParameterSource.constant(finiteFloat(
                            value.getDouble("value"), "initial_rotation_turns")
                            * (float)(Math.PI * 2.0)));
                } else {
                    type = SolumVfxSystem.ModuleType.valueOf(sourceType);
                    if (moduleRow.has("vector")) {
                        JSONArray vector = moduleRow.getJSONArray("vector");
                        if (vector.length() != 3) throw new IllegalArgumentException(
                            "wip_runtime_vector_width_" + layerId + "_" + sourceType);
                        module = SolumVfxSystem.Module.vector("imported_" + sourceType.toLowerCase(),
                            type,
                            SolumVfxParameterSource.constant(finiteFloat(vector.getDouble(0), "vector_x")),
                            SolumVfxParameterSource.constant(finiteFloat(vector.getDouble(1), "vector_y")),
                            SolumVfxParameterSource.constant(finiteFloat(vector.getDouble(2), "vector_z")));
                    } else {
                        module = SolumVfxSystem.Module.scalar("imported_" + sourceType.toLowerCase(),
                            type, parameterSource(moduleRow.getJSONObject("value"),
                                layerId, 20 + moduleIndex));
                    }
                }
                if (!replaced.add(type)) throw new IllegalArgumentException(
                    "wip_runtime_module_duplicate_" + layerId + "_" + type.name());
                imported.add(module);
            }
            ArrayList<SolumVfxSystem.Module> modules = new ArrayList<>();
            for (SolumVfxSystem.Module existing : source.modules) {
                if (!replaced.contains(existing.type)) modules.add(existing);
            }
            modules.addAll(imported);
            // Imported stage fragments replace only their owned module types.  Re-establish the
            // canonical SPAWN -> INITIALIZE -> UPDATE -> EVENT -> OUTPUT order after merging;
            // Java's stable sort preserves the decoded order within each stage.
            modules.sort((left, right) -> Integer.compare(
                left.stage.ordinal(), right.stage.ordinal()));
            layers[layerIndex] = new SolumVfxSystem.Layer(
                source.id, source.revision + 1L, source.enabled, space,
                SolumVfxSystem.SpawnShape.POINT, source.renderer, source.surfaceFilter,
                source.budget, lifetime, SolumVfxParameterSource.constant(0.0f), size,
                source.material.withColorSource(color),
                modules.toArray(new SolumVfxSystem.Module[0]), source.events,
                source.meshResourceId, source.maskResourceId, source.coverageMode);
            touched[layerIndex] = true;
            applied++;
        }
        return applied;
    }

    private static int applyDynamicStreams(
            JSONObject manifest, SolumVfxSystem.Layer[] layers, boolean[] touched)
            throws Exception {
        JSONArray streams = manifest.optJSONArray("motionInputs");
        if (streams == null) return 0;
        int applied = 0;
        for (int index = 0; index < streams.length(); index++) {
            JSONObject stream = streams.getJSONObject(index);
            String layerId = stream.getString("layer");
            int layerIndex = findLayer(layers, layerId);
            if (layerIndex < 0) throw new IllegalArgumentException(
                "wip_dynamic0_target_layer_missing_" + layerId);
            JSONArray slots = stream.getJSONArray("slots");
            if (slots.length() != 4) throw new IllegalArgumentException(
                "wip_dynamic0_slot_count_" + layerId);
            SolumVfxParameterSource[] values = new SolumVfxParameterSource[4];
            for (int slot = 0; slot < values.length; slot++) {
                values[slot] = parameterSource(slots.getJSONObject(slot), layerId, slot);
            }
            SolumVfxSystem.Module module = SolumVfxSystem.Module.dynamicMaterial0(
                "imported_dynamic0", values[0], values[1], values[2], values[3]);
            layers[layerIndex] = withAppendedModule(layers[layerIndex], module,
                SolumVfxSystem.ModuleType.DYNAMIC_MATERIAL_0);
            touched[layerIndex] = true;
            applied++;
        }
        return applied;
    }

    private static int applyRotationStreams(
            JSONObject manifest, SolumVfxSystem.Layer[] layers, boolean[] touched)
            throws Exception {
        JSONArray streams = manifest.optJSONArray("rotationInputs");
        if (streams == null) return 0;
        int applied = 0;
        for (int index = 0; index < streams.length(); index++) {
            JSONObject stream = streams.getJSONObject(index);
            String layerId = stream.getString("layer");
            int layerIndex = findLayer(layers, layerId);
            if (layerIndex < 0) throw new IllegalArgumentException(
                "wip_rotation_target_layer_missing_" + layerId);
            JSONArray range = stream.getJSONArray("angularVelocityZ");
            if (range.length() != 2) throw new IllegalArgumentException(
                "wip_rotation_range_invalid_" + layerId);
            float minimum = finiteFloat(range.getDouble(0), "rotation_minimum");
            float maximum = finiteFloat(range.getDouble(1), "rotation_maximum");
            SolumVfxSystem.Module module = SolumVfxSystem.Module.scalar(
                "imported_rotational_velocity_z",
                SolumVfxSystem.ModuleType.ANGULAR_VELOCITY,
                SolumVfxParameterSource.randomRange(minimum, maximum));
            layers[layerIndex] = withAppendedModule(layers[layerIndex], module,
                SolumVfxSystem.ModuleType.ANGULAR_VELOCITY);
            touched[layerIndex] = true;
            applied++;
        }
        return applied;
    }

    private static SolumVfxParameterSource parameterSource(
            JSONObject slot, String layerId, int slotIndex) throws Exception {
        String kind = slot.getString("kind");
        if ("CONSTANT".equals(kind)) {
            return SolumVfxParameterSource.constant(
                finiteFloat(slot.getDouble("value"), "dynamic_constant"));
        }
        if ("RANDOM_RANGE".equals(kind)) {
            return SolumVfxParameterSource.randomRange(
                finiteFloat(slot.getDouble("minimum"), "runtime_range_minimum"),
                finiteFloat(slot.getDouble("maximum"), "runtime_range_maximum"));
        }
        if (!"RICH_CURVE".equals(kind)) throw new IllegalArgumentException(
            "wip_dynamic0_source_kind_unsupported_" + kind);
        float scale = finiteFloat(slot.getDouble("scale"), "dynamic_curve_scale");
        JSONArray keys = slot.getJSONArray("keys");
        if (keys.length() < 1 || keys.length() > SolumCurveAssetV1.MAX_KEYS) {
            throw new IllegalArgumentException("wip_dynamic0_curve_key_count_" + layerId);
        }
        ArrayList<SolumCurveAssetV1.Key> runtimeKeys = new ArrayList<>(keys.length());
        for (int keyIndex = 0; keyIndex < keys.length(); keyIndex++) {
            JSONObject key = keys.getJSONObject(keyIndex);
            int interpolation = key.getInt("interp_mode");
            SolumCurveAssetV1.Interpolation mode;
            if (interpolation == 0) mode = SolumCurveAssetV1.Interpolation.LINEAR;
            else if (interpolation == 1) mode = SolumCurveAssetV1.Interpolation.CONSTANT;
            else if (interpolation == 2) mode = SolumCurveAssetV1.Interpolation.CUBIC;
            else throw new IllegalArgumentException(
                "wip_dynamic0_curve_interp_unsupported_" + interpolation);
            double time = key.getDouble("time");
            if (!Double.isFinite(time) || time < 0.0 || time > 1.0) {
                throw new IllegalArgumentException("wip_dynamic0_curve_time_not_normalized");
            }
            runtimeKeys.add(new SolumCurveAssetV1.Key(time,
                key.getDouble("value") * scale,
                key.optDouble("arrive_tangent", 0.0) * scale,
                key.optDouble("leave_tangent", 0.0) * scale, mode));
        }
        String curveId = "imported." + layerId + ".dynamic0." + slotIndex;
        return SolumVfxParameterSource.curve(
            new SolumCurveAssetV1(curveId, 1L, runtimeKeys));
    }

    private static SolumVfxSystem.Layer withAppendedModule(
            SolumVfxSystem.Layer layer, SolumVfxSystem.Module module,
            SolumVfxSystem.ModuleType exclusiveType) {
        for (SolumVfxSystem.Module existing : layer.modules) {
            if (existing.enabled && existing.type == exclusiveType) {
                throw new IllegalArgumentException("wip_motion_module_duplicate_"
                    + layer.id + "_" + exclusiveType.name());
            }
        }
        SolumVfxSystem.Module[] modules = Arrays.copyOf(
            layer.modules, layer.modules.length + 1);
        modules[modules.length - 1] = module;
        return new SolumVfxSystem.Layer(layer.id, layer.revision + 1L, layer.enabled,
            layer.space, layer.spawnShape, layer.renderer, layer.surfaceFilter, layer.budget,
            layer.lifetime, layer.spawnRadius, layer.size, layer.material, modules, layer.events,
            layer.meshResourceId, layer.maskResourceId, layer.coverageMode);
    }

    private static int findLayer(SolumVfxSystem.Layer[] layers, String id) {
        for (int index = 0; index < layers.length; index++) {
            if (layers[index].id.equals(id)) return index;
        }
        return -1;
    }

    private static JSONObject findLayer(JSONArray array, String id) throws Exception {
        if (array == null) return null;
        for (int index = 0; index < array.length(); index++) {
            JSONObject value = array.getJSONObject(index);
            if (id.equals(value.getString("layer"))) return value;
        }
        return null;
    }

    private static float finiteFloat(double value, String owner) {
        float result = (float)value;
        if (!Double.isFinite(value) || !Float.isFinite(result)) {
            throw new IllegalArgumentException("wip_" + owner + "_invalid");
        }
        return result;
    }
    void release() {
        for (Material program : programs) if (program != null) engine.destroyMaterial(program);
        if (previewResources != null) previewResources.close();
    }

    boolean isSingleMeshPreview() { return previewResources != null; }

    private int findBinding(String layerId) throws Exception {
        int result = -1;
        for (int index = 0; index < manifests.length; index++) {
            JSONArray layers = manifests[index].getJSONArray("layers");
            boolean found = false;
            for (int layerIndex = 0; layerIndex < layers.length(); layerIndex++) {
                found |= layerId.equals(layers.getString(layerIndex));
            }
            if (!found) continue;
            if (result >= 0) throw new IllegalArgumentException(
                "wip_material_layer_duplicate_" + layerId);
            result = index;
        }
        return result;
    }
    private static byte[] read(AssetManager assets,String path) throws Exception {
        try(InputStream input=assets.open(path); ByteArrayOutputStream output=new ByteArrayOutputStream()) {
            byte[] bytes=new byte[8192]; int n;
            while((n=input.read(bytes))!=-1) output.write(bytes,0,n);
            return output.toByteArray();
        }
    }
}
