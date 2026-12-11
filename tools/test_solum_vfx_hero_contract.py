#!/usr/bin/env python3
"""Fast contract tests for the canonical programmable VFX Core V3 path."""

from __future__ import annotations

import pathlib
import json
import subprocess
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps/engine/src/main/java/com/solum/engine/vfx"


HARNESS = r'''
package com.solum.engine.vfx;

public final class HeroContractHarness {
    public static void main(String[] args) {
        SolumVfxRecipeCompiler compiler = new SolumVfxRecipeCompiler();
        float[] facing=new float[3];
        require(SolumVfxRibbonMath.facing(1,0,0,0,1,5,facing),"ribbon_side_view_missing");
        require(Math.abs(facing[0])<.00001f && Math.abs(facing[1])>.9f,
            "ribbon_width_parallel_to_horizontal_path");
        require(SolumVfxRibbonMath.facing(0,1,0,0,5,0,facing)
            && Float.isFinite(facing[0]),"ribbon_axial_basis_nan");
        float[] spriteBasis = new float[6];
        require(SolumVfxRibbonMath.velocityAlignedSpriteBasis(
                0, 3, 0, 1, 0, 0, 0, 1, 0, spriteBasis),
            "velocity_aligned_sprite_basis_missing");
        require(Math.abs(spriteBasis[0] - 1) < .0001f
                && Math.abs(spriteBasis[4] - 1) < .0001f,
            "velocity_aligned_sprite_basis_wrong");
        SolumVfxSystem.Module positionOffset = SolumVfxSystem.Module.vector(
            "position_offset", SolumVfxSystem.ModuleType.POSITION_OFFSET,
            SolumVfxParameterSource.constant(0.25f),
            SolumVfxParameterSource.constant(0.05f),
            SolumVfxParameterSource.constant(0.0f));
        require(positionOffset.stage == SolumVfxSystem.Stage.INITIALIZE,
            "position_offset_not_initialize_stage");
        SolumVfxSystem.Module dynamic0 = SolumVfxSystem.Module.dynamicMaterial0(
            "dynamic0", SolumVfxParameterSource.curve(-1, -.25f, .5f, 1),
            SolumVfxParameterSource.constant(1),
            SolumVfxParameterSource.curve(1, .75f, .25f, 0),
            SolumVfxParameterSource.constant(0));
        require(dynamic0.stage == SolumVfxSystem.Stage.UPDATE,
            "dynamic0_not_update_stage");
        java.nio.FloatBuffer indexedVertices = java.nio.ByteBuffer.allocateDirect(
            3 * SolumVfxIndexedMeshBatch.FLOATS_PER_VERTEX * 4)
            .order(java.nio.ByteOrder.nativeOrder()).asFloatBuffer();
        java.nio.ShortBuffer indexedIndices = java.nio.ByteBuffer.allocateDirect(3 * 2)
            .order(java.nio.ByteOrder.nativeOrder()).asShortBuffer();
        SolumVfxIndexedMeshBatch indexedBatch = new SolumVfxIndexedMeshBatch(
            indexedVertices, indexedIndices, 3, 3);
        float[] triangle = {
            0,0,0, 0,0, 0,1,0,
            1,0,0, 1,0, 0,1,0,
            0,1,0, 0,1, 0,1,0
        };
        int firstDynamicIndex = indexedBatch.appendIndexedDynamic(3, 3, triangle,
            new short[]{0,1,2}, null, 0,0,0,
            1,0,0, 0,1,0, 0,0,1,
            1,1,1,1, 0,0,0,0, 0,0,0,1,
            -0.75f,1.0f,0.25f,0.0f);
        require(firstDynamicIndex == 0 && indexedBatch.vertexCount() == 3,
            "dynamic0_indexed_append_failed");
        require(Math.abs(indexedVertices.get(21) + .75f) < .0001f
                && Math.abs(indexedVertices.get(22) - 1.0f) < .0001f
                && Math.abs(indexedVertices.get(23) - .25f) < .0001f
                && Math.abs(indexedVertices.get(24)) < .0001f,
            "dynamic0_not_in_custom2_vertex_stream");
        SolumVfxParameterSource smoothNoise = SolumVfxParameterSource.noise(-1, 1, 2);
        float previousNoise = smoothNoise.sample(0, 0, 0, 0, 19);
        for (int n = 1; n < 1000; n++) {
            float value = smoothNoise.sample(0, 0, 0, n * 0.001f, 19);
            require(Math.abs(value - previousNoise) < 0.02f, "noise_temporal_discontinuity");
            previousNoise = value;
        }
        float[] flow = {1, 2, 3};
        SolumVfxCoherentFlow.displace(flow, 0, 1, 1, 1, 0);
        require(flow[0] == 1 && flow[1] == 2 && flow[2] == 3, "flow_birth_jump");
        SolumVfxRecipe recipe = SolumVfxRecipe.heroProjectile();
        SolumVfxEventExecution events = new SolumVfxEventExecution();
        float[] lifetimes = new float[16];
        java.util.Arrays.fill(lifetimes, 2);
        int impactRing = SolumVfxEventExecution.index(recipe.system, "impact_residual_mass");
        require(impactRing >= 0, "impact_residual_mass_missing");
        events.advance(recipe.system, 1, Float.POSITIVE_INFINITY, false, 4, lifetimes, 1);
        require(!Float.isFinite(events.start(impactRing)), "collision_faked_by_age");
        events.advance(recipe.system, 1.1f, 1.05f, false, 4, lifetimes, 1);
        require(events.start(impactRing) == 1.05f, "actual_collision_child_not_started");
        long firedOnce = events.firedCount;
        events.advance(recipe.system, 1.2f, 1.05f, false, 4, lifetimes, 1);
        require(events.firedCount == firedOnce, "event_fired_twice");
        events.reset();
        require(!Float.isFinite(events.start(impactRing)), "event_state_not_reset");
        SolumVfxSpacePose worldPose = SolumVfxSpacePose.identity("world", 1, 2, 3, 4);
        float[] local = {0, 0, 1};
        worldPose.transformPoint(local[0], local[1], local[2], local);
        require(local[0] == 2 && local[1] == 3 && local[2] == 5,
            "legacy_space_pose_changed_axes");
        SolumVfxSpacePose rotatedPose = new SolumVfxSpacePose("socket", 2,
            SolumVfxSpacePose.Availability.LIVE, 0, 0, 0,
            0, 0, -1, 0, 1, 0, 1, 0, 0);
        rotatedPose.transformVector(0, 0, 1, local);
        require(Math.abs(local[0] - 1) < 0.0001f && Math.abs(local[2]) < 0.0001f,
            "space_pose_rotation_not_applied");
        SolumVfxSpaceBindings bindings = new SolumVfxSpaceBindings(
            worldPose, rotatedPose, SolumVfxSpacePose.unavailable("parent", 3));
        require(bindings.resolve(SolumVfxSystem.Space.ENTITY).isLive()
                && bindings.resolve(SolumVfxSystem.Space.SOCKET).isLive()
                && !bindings.resolve(SolumVfxSystem.Space.PARENT).isLive(),
            "space_bindings_liveness_contract_failed");
        float[] weaponWorld = {1,0,0,0, 0,0,1,0, 0,-1,0,0, 2,3,4,1};
        SolumVfxSpacePose tipPose = SolumVfxSpacePose.fromColumnMajorAtLocalPoint(
            "weapon.tip", 6L, SolumVfxSpacePose.Availability.LIVE,
            weaponWorld, 0, 1, 0);
        require(tipPose.isLive() && Math.abs(tipPose.positionX-2)<.0001f
                && Math.abs(tipPose.positionY-3)<.0001f
                && Math.abs(tipPose.positionZ-5)<.0001f
                && Math.abs(tipPose.upZ-1)<.0001f,
            "weapon_local_tip_not_transformed_by_current_world_pose");
        require(!SolumVfxSpacePose.fromColumnMajorAtLocalPoint(
            "weapon.tip", 7L, SolumVfxSpacePose.Availability.LIVE,
            null, 0, 1, 0).isLive(),
            "missing_weapon_world_matrix_did_not_fail_closed");
        SolumVfxSpaceBindings fixedPreview =
            SolumVfxEditorPreviewPolicy.fixedFixtureBindings(
                "VFX_STAND_EMPTY", 11L, 10.0f, 2.0f, 20.0f);
        for (SolumVfxSystem.Space space : new SolumVfxSystem.Space[] {
                SolumVfxSystem.Space.ENTITY, SolumVfxSystem.Space.SOCKET,
                SolumVfxSystem.Space.PARENT }) {
            SolumVfxSpacePose pose = fixedPreview.resolve(space);
            require(pose.isLive() && Math.abs(pose.positionX - 10.0f) < 0.0001f
                    && Math.abs(pose.positionY - 2.0f) < 0.0001f
                    && Math.abs(pose.positionZ - 20.0f) < 0.0001f,
                "editor_preview_space_not_fixed_" + space);
        }
        long anchorA = SolumVfxEditorPreviewPolicy.anchorSignature(
            "VFX_STAND_EMPTY", 10.0f, 2.0f, 20.0f,
            0.0f, 0.0f, 0.0f, 1.0f, 1.0f, 1.0f);
        long anchorSame = SolumVfxEditorPreviewPolicy.anchorSignature(
            "VFX_STAND_EMPTY", 10.0f, 2.0f, 20.0f,
            0.0f, 0.0f, 0.0f, 1.0f, 1.0f, 1.0f);
        long anchorMoved = SolumVfxEditorPreviewPolicy.anchorSignature(
            "VFX_STAND_EMPTY", 10.5f, 2.0f, 20.0f,
            0.0f, 0.0f, 0.0f, 1.0f, 1.0f, 1.0f);
        require(anchorA == anchorSame && anchorA != anchorMoved,
            "editor_preview_anchor_change_not_detectable");
        SolumVfxHeroRequest separatedWorldRequest = new SolumVfxHeroRequest(
            null, true, 12L, "RIGHT_HAND_ENTITY_7",
            10.0f, 2.0f, 20.0f, 0.0f, 0.0f, -1.0f, null, 0L,
            new SolumVfxSpaceBindings(
                SolumVfxSpacePose.identity("character", 3L, 99.0f, 8.0f, 77.0f),
                SolumVfxSpacePose.identity("hand", 4L, 98.0f, 9.0f, 76.0f),
                SolumVfxSpacePose.identity("parent", 5L, 97.0f, 10.0f, 75.0f)));
        SolumVfxSpacePose separatedWorld = separatedWorldRequest.worldStartPose();
        require(separatedWorld.isLive()
                && Math.abs(separatedWorld.positionX - 10.0f) < 0.0001f
                && Math.abs(separatedWorld.positionY - 2.0f) < 0.0001f
                && Math.abs(separatedWorld.positionZ - 20.0f) < 0.0001f,
            "world_start_was_replaced_by_attachment_pose");
        SolumVfxRecipeCompiler.Result heroDefault = compiler.compile(recipe);
        require(heroDefault.accepted(), "hero_default_rejected_" + heroDefault.reason);
        SolumVfxRecipe axisRecipe = SolumVfxRecipe.fireWhirlwind();
        SolumVfxSystem.Layer axisSeed = axisRecipe.system.layers[0];
        SolumVfxBirthProgram.Instruction[] birthCode = {
            birthConstant(1, .3), birthConstant(4, 5, .3, 0, 1),
            birthConstant(3, 0, 0, 0), birthConstant(3, 1.5, 1, 1.5)
        };
        SolumVfxBirthProgram birthProgram = new SolumVfxBirthProgram(false, true,
            "c6ad0da997e0a89743d0dfc8ffef17a879f5ac13c7840e4b9d41a1f42a0b219d",
            null, birthCode, new SolumVfxBirthProgram.Field[]{
                SolumVfxBirthProgram.Field.LIFETIME, SolumVfxBirthProgram.Field.COLOR,
                SolumVfxBirthProgram.Field.POSITION, SolumVfxBirthProgram.Field.SCALE},
            new int[]{0,1,2,3});
        SolumVfxSystem.Module birthBurst=SolumVfxSystem.Module.scalar("birth_burst",
            SolumVfxSystem.ModuleType.INSTANT_BURST,SolumVfxParameterSource.constant(1));
        SolumVfxSystem.Module birthClock=SolumVfxSystem.Module.scalar("birth_clock",
            SolumVfxSystem.ModuleType.PARTICLE_STATE_CLOCK,SolumVfxParameterSource.constant(9));
        SolumVfxSystem.Layer birthLayer=new SolumVfxSystem.Layer("birth_fixture",1,true,
            SolumVfxSystem.Space.ENTITY,SolumVfxSystem.SpawnShape.POINT,
            SolumVfxSystem.RendererType.MESH,SolumVfxSystem.SurfaceFilter.ANY,1,
            SolumVfxParameterSource.constant(.3f),SolumVfxParameterSource.constant(0),
            SolumVfxParameterSource.constant(1),axisSeed.material,
            new SolumVfxSystem.Module[]{birthBurst,birthClock},new SolumVfxSystem.EventBinding[0],
            axisSeed.meshResourceId,axisSeed.maskResourceId);
        SolumVfxRecipe birthRecipe=axisRecipe.withSystem(axisRecipe.system.withLayers(
            new SolumVfxSystem.Layer[]{birthLayer.withBirthProgram(birthProgram)}));
        require(compiler.compile(birthRecipe).accepted(),"source_birth_mesh_contract_rejected");
        {
        SolumVfxBirthProgram sourceSpawn=new SolumVfxBirthProgram(false,true,birthProgram.sourceSha256,null,
            birthCode,new SolumVfxBirthProgram.Field[]{SolumVfxBirthProgram.Field.LIFETIME,
                SolumVfxBirthProgram.Field.COLOR,SolumVfxBirthProgram.Field.POSITION,SolumVfxBirthProgram.Field.SCALE},
            new int[]{0,1,2,3},false,"/Game/Fixture.Fixture.Emitter.SpawnScript");
        SolumVfxBirthProgram.Instruction[] updateCode={birthConstant(1,.1),birthConstant(1,.333),
            new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,
                SolumVfxBirthProgram.Kind.BOOL,1,new int[0],new double[]{1},0)};
        SolumVfxBirthProgram.Field[] updateFields={SolumVfxBirthProgram.Field.AGE,
            SolumVfxBirthProgram.Field.NORMALIZED_AGE,SolumVfxBirthProgram.Field.ALIVE};
        SolumVfxBirthProgram sourceUpdate=new SolumVfxBirthProgram(false,true,birthProgram.sourceSha256,null,
            updateCode,updateFields,new int[]{0,1,2},true,"/Game/Fixture.Fixture.Emitter.UpdateScript");
        SolumVfxSystem.Layer sourceLayer=birthLayer.withBirthProgram(sourceSpawn).withSourceUpdateProgram(sourceUpdate);
        require(compiler.compile(axisRecipe.withSystem(axisRecipe.system.withLayers(
            new SolumVfxSystem.Layer[]{sourceLayer}))).accepted(),"source_stage_pair_contract_rejected");
        require(sourceLayer.withBirthProgram(sourceSpawn).updateProgram==sourceUpdate,
            "source_update_lost_on_birth_copy");
        require(!sourceLayer.toCanonicalJson().equals(birthLayer.withBirthProgram(sourceSpawn).toCanonicalJson()),
            "source_update_missing_from_identity");
        SolumVfxBirthProgram wrongEmitter=new SolumVfxBirthProgram(false,true,birthProgram.sourceSha256,null,
            updateCode,updateFields,new int[]{0,1,2},true,"/Game/Fixture.Fixture.OtherEmitter.UpdateScript");
        boolean wrongPair=false;
        try{sourceLayer.withSourceUpdateProgram(wrongEmitter);}catch(IllegalArgumentException expected){wrongPair=true;}
        require(wrongPair,"same_package_hash_cross_emitter_update_admitted");
        boolean wrongStage=false;
        try{birthLayer.withBirthProgram(sourceUpdate);}catch(IllegalArgumentException expected){wrongStage=true;}
        require(wrongStage,"update_admitted_as_birth");
        SolumVfxBirthProgram.ContextProvider birthOnly=(p,f,l,s,g,a,x,y,z,c)->{};
        require(!birthOnly.supportsSourceUpdate(),"birth_provider_silently_claimed_update_dispatch");
        }
        SolumVfxBirthProgram spriteBirth = new SolumVfxBirthProgram(false,true,
            birthProgram.sourceSha256,null,new SolumVfxBirthProgram.Instruction[]{
                birthConstant(1,.3),birthConstant(4,3,3,3,1),birthConstant(3,0,0,0),
                birthConstant(2,200,400),birthConstant(1,Math.PI/2),birthConstant(2,-1,1)},
            new SolumVfxBirthProgram.Field[]{SolumVfxBirthProgram.Field.LIFETIME,
                SolumVfxBirthProgram.Field.COLOR,SolumVfxBirthProgram.Field.POSITION,
                SolumVfxBirthProgram.Field.SPRITE_SIZE,SolumVfxBirthProgram.Field.SPRITE_ROTATION,
                SolumVfxBirthProgram.Field.UV_SCALE},new int[]{0,1,2,3,4,5});
        SolumVfxBirthProgram.Context spriteContext=new SolumVfxBirthProgram.Context();
        spriteContext.available=true;
        SolumVfxBirthProgram.State spriteState=new SolumVfxBirthProgram.State();
        spriteBirth.execute(spriteContext,new SolumVfxBirthProgram.Workspace(),spriteState);
        require(spriteState.spriteHalfExtentMeters(0)==1 && spriteState.spriteHalfExtentMeters(1)==2
                && Math.abs(spriteState.spriteRotationRadians()-(float)Math.PI/2)<.00001f
                && spriteState.spriteFlip(0) && !spriteState.spriteFlip(1),
            "source_birth_sprite_units_or_flip_incorrect");
        SolumVfxSystem.Layer spriteBirthLayer=new SolumVfxSystem.Layer("sprite_birth_fixture",1,true,
            birthLayer.space,birthLayer.spawnShape,SolumVfxSystem.RendererType.SPRITE,
            birthLayer.surfaceFilter,1,birthLayer.lifetime,birthLayer.spawnRadius,birthLayer.size,
            birthLayer.material,birthLayer.modules,birthLayer.events,null,birthLayer.maskResourceId)
            .withBirthProgram(spriteBirth);
        require(compiler.compile(axisRecipe.withSystem(axisRecipe.system.withLayers(
            new SolumVfxSystem.Layer[]{spriteBirthLayer}))).accepted(),"source_birth_sprite_rejected");
        require(!birthLayer.toCanonicalJson().equals(birthLayer.withBirthProgram(birthProgram).toCanonicalJson()),
            "birth_program_missing_from_recipe_identity");
        SolumVfxSystem.Layer duplicateBirth=new SolumVfxSystem.Layer("duplicate_birth",1,true,
            birthLayer.space,birthLayer.spawnShape,birthLayer.renderer,birthLayer.surfaceFilter,1,
            birthLayer.lifetime,birthLayer.spawnRadius,birthLayer.size,birthLayer.material,
            new SolumVfxSystem.Module[]{birthBurst,SolumVfxSystem.Module.vector("old_position",
                SolumVfxSystem.ModuleType.POSITION_OFFSET,SolumVfxParameterSource.constant(0),
                SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(0)),birthClock},
            birthLayer.events,birthLayer.meshResourceId,birthLayer.maskResourceId).withBirthProgram(birthProgram);
        require(!compiler.compile(axisRecipe.withSystem(axisRecipe.system.withLayers(
            new SolumVfxSystem.Layer[]{duplicateBirth}))).accepted(),"double_birth_position_admitted");
        SolumVfxSystem.Module initialAxis = SolumVfxSystem.Module.vector("birth_axis",
            SolumVfxSystem.ModuleType.MESH_INITIAL_AXIS_SCALE,
            SolumVfxParameterSource.constant(2), SolumVfxParameterSource.constant(3),
            SolumVfxParameterSource.constant(4));
        SolumVfxSystem.Module currentAxis = SolumVfxSystem.Module.vector("current_axis",
            SolumVfxSystem.ModuleType.MESH_AXIS_SCALE_OVER_LIFETIME,
            SolumVfxParameterSource.curve(0, .5f, 1, 0),
            SolumVfxParameterSource.constant(1), SolumVfxParameterSource.constant(1));
        require(initialAxis.stage == SolumVfxSystem.Stage.INITIALIZE
                && currentAxis.stage == SolumVfxSystem.Stage.UPDATE,
            "mesh_birth_and_current_axis_stages_collapsed");
        require(compiler.compile(axisRecipe.withSystem(axisRecipe.system.withLayers(
            new SolumVfxSystem.Layer[] {axisLayer(axisSeed, initialAxis, currentAxis)}))).accepted(),
            "mesh_birth_times_current_axis_rejected");
        SolumVfxSystem.Module unstableBirth = SolumVfxSystem.Module.vector("unstable_birth",
            SolumVfxSystem.ModuleType.MESH_INITIAL_AXIS_SCALE,
            SolumVfxParameterSource.curve(1, 2, 3, 4),
            SolumVfxParameterSource.constant(1), SolumVfxParameterSource.constant(1));
        require(!compiler.compile(axisRecipe.withSystem(axisRecipe.system.withLayers(
            new SolumVfxSystem.Layer[] {axisLayer(axisSeed, unstableBirth, currentAxis)}))).accepted(),
            "time_varying_mesh_birth_axis_admitted_without_particle_state");
        SolumVfxSystem.Module wrongStage = new SolumVfxSystem.Module("wrong_stage",
            SolumVfxSystem.Stage.UPDATE, initialAxis.type, true, initialAxis.x,
            initialAxis.y, initialAxis.z, initialAxis.value,
            SolumVfxSystem.CollisionMode.NONE, SolumVfxSystem.CollisionResponse.KILL);
        require(!compiler.compile(axisRecipe.withSystem(axisRecipe.system.withLayers(
            new SolumVfxSystem.Layer[] {axisLayer(axisSeed, wrongStage, currentAxis)}))).accepted(),
            "mesh_birth_axis_admitted_in_update");
        SolumVfxSystem.Layer capacitySeed = SolumVfxSystem.authoringLayer("capacity_seed");
        SolumVfxRecipeCompiler.Result clockFinite = compiler.compile(recipe.withSystem(
            recipe.system.withLayers(new SolumVfxSystem.Layer[] {clockLayer(capacitySeed, 9, false)})));
        require(clockFinite.accepted()
                && clockFinite.compiled.executionPlan.layer(0).particleClockPolicy == 9,
            "source_clock_not_compiled_" + clockFinite.reason);
        require(compiler.compile(recipe.withSystem(recipe.system.withLayers(
            new SolumVfxSystem.Layer[] {clockLayer(capacitySeed, 2, false)}))).accepted(),
            "source_looping_burst_rejected");
        require(!compiler.compile(recipe.withSystem(recipe.system.withLayers(
            new SolumVfxSystem.Layer[] {clockLayer(capacitySeed, 6, false)}))).accepted(),
            "infinite_deactivation_silently_guessed");
        require(!compiler.compile(recipe.withSystem(recipe.system.withLayers(
            new SolumVfxSystem.Layer[] {clockLayer(capacitySeed, 2, true)}))).accepted(),
            "infinite_rate_overwrote_live_particle_slots");
        require(!compiler.compile(recipe.withSystem(recipe.system.withLayers(
            new SolumVfxSystem.Layer[] {clockLayer(capacitySeed, 9.5f, false)}))).accepted(),
            "fractional_source_clock_flags_accepted");
        SolumVfxSystem.Layer capacityA = budgetLayer(capacitySeed, "capacity_a", 100);
        SolumVfxSystem.Layer capacityB = budgetLayer(capacitySeed, "capacity_b", 78);
        SolumVfxRecipeCompiler.Result importedCapacity = compiler.compile(recipe.withSystem(
            recipe.system.withLayers(new SolumVfxSystem.Layer[] {capacityA, capacityB})));
        require(importedCapacity.accepted() && importedCapacity.compiled.maximumQuads == 178,
            "imported_178_slot_budget_rejected_" + importedCapacity.reason);
        SolumVfxRecipeCompiler.Result maximumCapacity = compiler.compile(recipe.withSystem(
            recipe.system.withLayers(new SolumVfxSystem.Layer[] {
                budgetLayer(capacitySeed, "capacity_c", 128),
                budgetLayer(capacitySeed, "capacity_d", 128)})));
        require(maximumCapacity.accepted() && maximumCapacity.compiled.maximumQuads == 256,
            "bounded_256_slot_budget_rejected_" + maximumCapacity.reason);
        require(!compiler.compile(recipe.withSystem(recipe.system.withLayers(
            new SolumVfxSystem.Layer[] {capacityA, capacityB,
                budgetLayer(capacitySeed, "capacity_over", 79)}))).accepted(),
            "over_256_budget_not_rejected");
        SolumVfxRecipeCompiler.Result projectileReview = compiler.compile(
            recipe.withDuration(2.8f).withSpeed(8.5f).withSize(1.24f)
                .withRibbonWidth(.17f).withSparkBudget(34).withLightIntensity(3900));
        require(projectileReview.accepted(),
            "projectile_v2_review_recipe_rejected_" + projectileReview.reason);
        SolumVfxSystem.Layer sourceLayer = recipe.system.layers[1];
        require(sourceLayer.events.length == 0, "external_texture_fixture_has_dangling_events");
        SolumVfxSystem.MaterialDefinition externalMaterial =
            sourceLayer.material.withTextureResource("uds_rainsnow_external", 1, 2);
        SolumVfxSystem.Layer externalLayer = new SolumVfxSystem.Layer(
            sourceLayer.id, sourceLayer.revision + 1L, sourceLayer.enabled,
            sourceLayer.space, sourceLayer.spawnShape, sourceLayer.renderer,
            sourceLayer.surfaceFilter, sourceLayer.budget, sourceLayer.lifetime,
            sourceLayer.spawnRadius, sourceLayer.size, externalMaterial,
            sourceLayer.modules, sourceLayer.events, sourceLayer.meshResourceId,
            "uds_rainsnow_external.alpha", sourceLayer.coverageMode);
        require(compiler.compile(recipe.withSystem(
            recipe.system.withLayers(new SolumVfxSystem.Layer[] {externalLayer}))).accepted(),
            "second_external_texture_descriptor_rejected");
        SolumVfxSystem.Layer mismatchedMask = new SolumVfxSystem.Layer(
            externalLayer.id, externalLayer.revision + 1L, externalLayer.enabled,
            externalLayer.space, externalLayer.spawnShape, externalLayer.renderer,
            externalLayer.surfaceFilter, externalLayer.budget, externalLayer.lifetime,
            externalLayer.spawnRadius, externalLayer.size, externalMaterial,
            externalLayer.modules, externalLayer.events, externalLayer.meshResourceId,
            "hero_atlas.alpha", externalLayer.coverageMode);
        require(!compiler.compile(recipe.withSystem(
            recipe.system.withLayers(new SolumVfxSystem.Layer[] {mismatchedMask}))).accepted(),
            "mismatched_texture_mask_not_rejected");
        require(SolumVfxSystem.SCHEMA.equals("solum.vfx.system/v3"), "v3_schema_missing");
        require(recipe.system != null && recipe.system.layers.length >= 6,
            "projectile_layers_missing");
        boolean projectileCoreRibbon = false, phasedAftermath = false;
        boolean profiledCoherentRibbon = false;
        boolean volumetricCharge = false, delayedImpactAftermath = false;
        boolean convergingCharge = false, volumeRibbon = false;
        boolean legacyChargeStreak = false;
        boolean receiverFrontMass = false, volumetricResidualMass = false;
        for (SolumVfxSystem.Layer layer : recipe.system.layers) {
            projectileCoreRibbon |= layer.id.equals("projectile_glow")
                && layer.renderer == SolumVfxSystem.RendererType.RIBBON;
            for (SolumVfxSystem.Module module : layer.modules)
                phasedAftermath |= layer.id.equals("impact_aftermath")
                    && module.type == SolumVfxSystem.ModuleType.EMISSION_PHASE;
            boolean hasProfile=false,hasCoherent=false,hasCrossPlane=false,hasSurfaceAlign=false;
            for (SolumVfxSystem.Module module : layer.modules) {
                hasProfile |= module.type == SolumVfxSystem.ModuleType.RIBBON_PROFILE;
                hasCoherent |= module.type == SolumVfxSystem.ModuleType.COHERENT_ADVECTION;
                volumeRibbon |= layer.renderer == SolumVfxSystem.RendererType.RIBBON
                    && module.type == SolumVfxSystem.ModuleType.RIBBON_VOLUME;
                hasCrossPlane |= module.type == SolumVfxSystem.ModuleType.CROSS_PLANE_VOLUME;
                hasSurfaceAlign |= module.type == SolumVfxSystem.ModuleType.ALIGN_TO_SURFACE;
            }
            require(!(hasCrossPlane && hasSurfaceAlign),
                "surface_aligned_cross_plane_volume_retained_" + layer.id);
            profiledCoherentRibbon |= layer.renderer == SolumVfxSystem.RendererType.RIBBON
                && hasProfile && hasCoherent;
            for (SolumVfxSystem.Module module : layer.modules)
                volumetricCharge |= layer.id.equals("charge_core")
                    && module.type == SolumVfxSystem.ModuleType.CROSS_PLANE_VOLUME;
            for (SolumVfxSystem.Module module : layer.modules)
                delayedImpactAftermath |= layer.id.equals("impact_aftermath")
                    && module.type == SolumVfxSystem.ModuleType.LAYER_DELAY;
            for (SolumVfxSystem.Module module : layer.modules) {
                convergingCharge |= layer.id.equals("charge_wisps")
                    && layer.renderer == SolumVfxSystem.RendererType.SPRITE
                    && module.type == SolumVfxSystem.ModuleType.ATTRACTOR;
                legacyChargeStreak |= layer.id.equals("charge_wisps")
                    && (module.type == SolumVfxSystem.ModuleType.STREAK_SHUTTER
                        || module.type == SolumVfxSystem.ModuleType.STREAK_SEGMENTS);
                receiverFrontMass |= layer.id.equals("impact_residual_mass")
                    && module.type == SolumVfxSystem.ModuleType.RECEIVER_HEMISPHERE;
                volumetricResidualMass |= layer.id.equals("impact_residual_mass")
                    && module.type == SolumVfxSystem.ModuleType.CROSS_PLANE_VOLUME;
            }
        }
        require(projectileCoreRibbon && phasedAftermath && volumetricCharge
                && delayedImpactAftermath && convergingCharge && volumeRibbon
                && !legacyChargeStreak
                && receiverFrontMass && volumetricResidualMass,
            "projectile_coherent_ribbon_phased_aftermath_or_volume_missing");
        require(profiledCoherentRibbon, "profiled_coherent_ribbon_missing");
        require(recipe.toCanonicalJson().contains("\"sprite\":true"), "sprite_missing");
        require(recipe.toCanonicalJson().contains("\"ribbon\":true"), "ribbon_missing");
        require(recipe.toCanonicalJson().contains("\"mesh\":true"), "mesh_missing");
        require(recipe.toCanonicalJson().contains("\"light\":true"), "light_missing");
        require(!compiler.compile(recipe.withArchetype(SolumVfxRecipe.Archetype.BEAM)).accepted(),
            "unsupported_beam_not_fail_closed");
        require(!compiler.compile(recipe.withSpeed(200.0f)).accepted(),
            "invalid_speed_not_fail_closed");
        SolumVfxRecipe summon = SolumVfxRecipe.groundSummon();
        SolumVfxSystem.Layer[] mixed = new SolumVfxSystem.Layer[] {
            SolumVfxRecipe.smokePlume().system.layers[0], summon.system.layers[0]
        };
        require(compiler.compile(summon.withSystem(summon.system.withLayers(mixed))).accepted(),
            "mixed_alpha_additive_layer_composition_rejected");
        SolumVfxRecipe reactive = SolumVfxRecipe.reactiveImpact();
        require(compiler.compile(summon).accepted(), "ground_summon_rejected");
        require(compiler.compile(reactive).accepted(), "reactive_impact_rejected_" + compiler.compile(reactive).reason);
        SolumVfxSystem.Layer decal = reactive.system.layers[0];
        require(decal.renderer == SolumVfxSystem.RendererType.DECAL_HOOK
            && decal.budget == 1 && decal.material.blendMode == SolumVfxSystem.BlendMode.ALPHA,
            "decal_contract_not_bounded");
        SolumVfxSystem.Layer badDecal = new SolumVfxSystem.Layer(decal.id, decal.revision,
            true, decal.space, decal.spawnShape, decal.renderer, decal.surfaceFilter, 2,
            decal.lifetime, decal.spawnRadius, decal.size, decal.material, decal.modules,
            decal.events, decal.meshResourceId, decal.maskResourceId);
        require(compiler.compile(reactive.withSystem(reactive.system.withLayers(
            new SolumVfxSystem.Layer[]{badDecal}))).reason.contains("DECAL_REQUIRES_SINGLE_POINT_ALPHA_LAYER"),
            "decal_invalid_population_not_rejected");
        SolumVfxSceneQuery unknownReceiver = new SolumVfxSceneQuery() {
            public String getCapabilityId() { return "UNKNOWN"; }
            public boolean traceSegment(float a,float b,float c,float d,float e,float f,
                SolumVfxSceneHit hit) { return false; }
        };
        require(!unknownReceiver.supportsDecalPlane(0,0,0,0,1,0,1), "unknown_receiver_decal_unsafe");
        require(!summon.system.id.equals(recipe.system.id), "summon_not_distinct");
        require(!reactive.system.id.equals(recipe.system.id), "reactive_not_distinct");
        boolean worldSigil = false, beam = false, stone = false, metal = false, water = false;
        for (SolumVfxSystem.Layer layer : summon.system.layers) {
            worldSigil |= layer.space == SolumVfxSystem.Space.WORLD;
            beam |= layer.renderer == SolumVfxSystem.RendererType.BEAM_LINE;
        }
        for (SolumVfxSystem.Layer layer : reactive.system.layers) {
            stone |= layer.surfaceFilter == SolumVfxSystem.SurfaceFilter.STONE;
            metal |= layer.surfaceFilter == SolumVfxSystem.SurfaceFilter.METAL;
            water |= layer.surfaceFilter == SolumVfxSystem.SurfaceFilter.WATER;
        }
        require(worldSigil && beam, "summon_space_or_beam_missing");
        require(stone && metal && water, "surface_structural_layers_missing");
        require(recipe.toCanonicalJson().contains("CURVE_OVER_LIFETIME"),
            "parameter_source_not_canonical");
        require(recipe.toCanonicalJson().contains("ON_COLLISION"),
            "typed_event_not_canonical");
        SolumVfxCompiledRecipe planned = compiler.compile(recipe).compiled;
        require(planned.executionPlan != null && planned.executionPlan.statelessLayers > 0,
            "stateless_plan_missing");
        require(planned.executionPlan.statefulLayers > 0,
            "stateful_plan_missing");
        require(recipe.toCanonicalJson().contains("\"stage\":"),
            "module_stage_not_canonical");
        SolumVfxRecipe shared = SolumVfxRecipe.reactiveEnvironmental();
        SolumVfxCompiledRecipe sharedCompiled = compiler.compile(shared).compiled;
        require(sharedCompiled != null, "shared_environment_recipe_rejected");
        require("ImpactChannel".equals(shared.system.eventChannelId),
            "shared_channel_not_canonical");
        require(sharedCompiled.executionPlan.statefulLayers == 0,
            "shared_environment_not_stateless");
        SolumVfxRecipe smoke = SolumVfxRecipe.smokePlume();
        require("SmokeChannel".equals(smoke.system.eventChannelId),
            "smoke_direct_signal_contract_missing");
        SolumVfxEventExecution directSmoke = new SolumVfxEventExecution();
        directSmoke.advance(smoke.system, 0.02f, Float.POSITIVE_INFINITY, true,
            0.0f, lifetimes, 1.0f);
        require(Float.isFinite(directSmoke.start(0)) && Float.isFinite(directSmoke.start(1)),
            "smoke_channel_signal_does_not_start_layers");
        SolumVfxRecipe coloredSmoke = smoke.withPaletteColor(0.72f, 0.18f, 0.12f);
        float[] smokeColor = new float[4];
        coloredSmoke.system.layers[0].material.color.sample(0.0f, 1.0f, smokeColor);
        require(Math.abs(smokeColor[0] - 0.72f) < 0.0001f,
            "smoke_palette_not_applied_to_physical_material");
        coloredSmoke.system.layers[0].material.color.sample(1.0f, 1.0f, smokeColor);
        require(smokeColor[3] >= 0.70f, "smoke_material_still_fades_to_invisible");
        SolumVfxRecipe fire = SolumVfxRecipe.firePlume();
        SolumVfxRecipe sparks = SolumVfxRecipe.sparksBurst();
        require(compiler.compile(fire).accepted(), "layered_fire_rejected");
        require(compiler.compile(sparks).accepted(), "spark_burst_rejected");
        require(fire.system.layers.length >= 4 && sparks.system.layers.length >= 3,
            "showcase_presets_not_layered");
        for (SolumVfxSystem.Layer l : sparks.system.layers)
            require(!l.id.equals("spark_contact"), "realistic_sparks_retained_magic_ring");
        require(fire.system.layers[0].modules[0].type
                == SolumVfxSystem.ModuleType.CONTINUOUS_EMISSION,
            "fire_continuous_emission_missing");
        require(!fire.system.id.equals(smoke.system.id)
                && !sparks.system.id.equals(fire.system.id),
            "showcase_presets_not_distinct");
        boolean fireSoftVolume = false, fireLight = false;
        for (SolumVfxSystem.Layer layer : fire.system.layers) {
            fireSoftVolume |= layer.material.blendMode == SolumVfxSystem.BlendMode.ALPHA;
            fireLight |= layer.renderer == SolumVfxSystem.RendererType.LIGHT;
        }
        boolean sparkStreaks = false, sparkContact = false;
        for (SolumVfxSystem.Layer layer : sparks.system.layers) {
            sparkStreaks |= layer.renderer == SolumVfxSystem.RendererType.BEAM_LINE;
            sparkContact |= layer.spawnShape == SolumVfxSystem.SpawnShape.RING;
        }
        require(fireSoftVolume && fireLight, "fire_soft_volume_or_light_missing");
        require(sparkStreaks && !sparkContact, "spark_streak_or_ring_policy_wrong");
        boolean anchoredFlame = false, continuousEmbers = false, radialSparks = false;
        for (SolumVfxSystem.Layer layer : fire.system.layers) {
            boolean continuous = false;
            for (SolumVfxSystem.Module module : layer.modules) {
                continuous |= module.enabled && module.type == SolumVfxSystem.ModuleType.CONTINUOUS_EMISSION;
                anchoredFlame |= module.enabled && module.type == SolumVfxSystem.ModuleType.SPRITE_PIVOT
                    && module.value.sample(0,1,0,0,0) > 0;
                if (layer.renderer == SolumVfxSystem.RendererType.FLIPBOOK
                        && module.type == SolumVfxSystem.ModuleType.OPACITY_OVER_LIFETIME) {
                    require(module.value.sample(0,1,0,0,0) == 0
                        && module.value.sample(1,1,0,1,0) == 0,
                        "visible_flipbook_recycle_boundary_" + layer.id);
                }
            }
            continuousEmbers |= continuous && layer.renderer == SolumVfxSystem.RendererType.BEAM_LINE;
        }
        for (SolumVfxSystem.Layer layer : sparks.system.layers)
            for (SolumVfxSystem.Module module : layer.modules)
                if (module.type == SolumVfxSystem.ModuleType.RADIAL_VELOCITY) {
                    radialSparks = true;
                    require(module.stage == SolumVfxSystem.Stage.INITIALIZE,
                        "radial_velocity_reinitialized_in_update");
                }
        require(anchoredFlame && continuousEmbers && radialSparks,
            "v3_reusable_motion_modules_missing");
        SolumVfxRecipe lightning = SolumVfxRecipe.lightningBolt();
        boolean authoredDown = false;
        boolean dancingFormula = false;
        float authoredLength = 0.0f;
        for (SolumVfxSystem.Layer layer : lightning.system.layers) {
            if (layer.renderer == SolumVfxSystem.RendererType.BEAM_LINE) {
                authoredLength = Math.max(authoredLength,
                    layer.spawnRadius.sample(0, 0, 0, 0, 0));
            }
            for (SolumVfxSystem.Module module : layer.modules) {
                authoredDown |= module.type == SolumVfxSystem.ModuleType.BEAM_DIRECTION
                    && module.y.sample(0, 0, 0, 0, 0) < -0.99f;
                dancingFormula |= module.type == SolumVfxSystem.ModuleType.OPACITY_OVER_LIFETIME
                    && module.value.toCanonicalJson().contains("ABS_SINE");
            }
        }
        require(authoredDown, "lightning_authored_strike_direction_missing");
        require(authoredLength >= 13.9f, "lightning_world_scale_too_small");
        require(!dancingFormula, "lightning_still_uses_continuous_sine_dance");
        SolumVfxEditorPreviewPolicy.Focus projectileFocus =
            SolumVfxEditorPreviewPolicy.focus(recipe, 10, 2, 20, 0, 0, -1);
        require(projectileFocus.kind
                == SolumVfxEditorPreviewPolicy.FocusKind.TRAJECTORY
                && Math.abs(projectileFocus.targetZ - 17.2f) < 0.0001f,
            "projectile_preview_lost_trajectory_focus");
        SolumVfxEditorPreviewPolicy.Focus summonFocus =
            SolumVfxEditorPreviewPolicy.focus(summon, 10, 2, 20, 0, 0, -1);
        require(summonFocus.kind
                != SolumVfxEditorPreviewPolicy.FocusKind.TRAJECTORY
                && Math.abs(summonFocus.targetX - 10) < 0.0001f
                && Math.abs(summonFocus.targetZ - 20) < 0.0001f,
            "stationary_world_preview_focused_false_trajectory");
        SolumVfxEditorPreviewPolicy.Focus smokeFocus =
            SolumVfxEditorPreviewPolicy.focus(smoke, 10, 2, 20, 0, 0, -1);
        require(smokeFocus.kind
                == SolumVfxEditorPreviewPolicy.FocusKind.BUOYANT_VOLUME
                && smokeFocus.targetY > 2.4f,
            "smoke_preview_not_framed_at_plume");
        SolumVfxEditorPreviewPolicy.Focus lightningFocus =
            SolumVfxEditorPreviewPolicy.focus(lightning, 10, 16, 20, 0, 0, -1);
        require(lightningFocus.kind
                == SolumVfxEditorPreviewPolicy.FocusKind.DOWNWARD_BEAM
                && lightningFocus.targetY < 10.0f
                && lightningFocus.distance >= 9.0f,
            "lightning_preview_not_framed_by_authored_extent");
        require(SolumVfxEditorPreviewPolicy.needsSurfacePreviewInput(reactive),
            "collision_only_preview_surface_probe_missing");
        require(!SolumVfxEditorPreviewPolicy.needsSurfacePreviewInput(recipe)
                && !SolumVfxEditorPreviewPolicy.needsSurfacePreviewInput(lightning),
            "surface_probe_overrides_immediate_visual_system");
        SolumVfxParameterSource reference =
            SolumVfxParameterSource.parameterReference("size", 0.25f);
        float resolved = reference.sample(0, 0, 0, 0, 0,
            (id, fallback) -> shared.exposedParameter(id, fallback));
        require(Math.abs(resolved - shared.size) < 0.0001f,
            "parameter_reference_not_resolved");
        SolumVfxEventChannel channel = new SolumVfxEventChannel(2);
        SolumVfxEventChannel.Record event = new SolumVfxEventChannel.Record();
        event.eventId = 7; event.type = SolumVfxEventChannel.Type.IMPACT;
        channel.publish(event);
        SolumVfxEventChannel.Record[] drained = {new SolumVfxEventChannel.Record()};
        require(channel.drain(drained, 1) == 1 && drained[0].eventId == 7,
            "shared_event_channel_failed");
        SolumVfxRecipe custom = recipe.withPaletteColor(0.15f, 0.35f, 0.75f);
        require(custom.colorTheme == SolumVfxRecipe.ColorTheme.CUSTOM,
            "custom_palette_identity_missing");
        require(Math.abs(custom.primaryB - 0.75f) < 0.0001f,
            "custom_palette_value_missing");
        require(custom.toCanonicalJson().contains("\"primaryColor\":[0.1500,0.3500,0.7500]"),
            "custom_palette_not_canonical");
        SolumVfxAuthoringApi api = new SolumVfxAuthoringApi();
        long documentRevision = api.documentRevision();
        require(api.applyIfRevision(documentRevision,
            api.recipe().withSurface(SolumVfxRecipe.SurfaceSemantic.WATER)),
            "authoring_current_document_edit_rejected");
        require(api.documentRevision() == documentRevision + 1L,
            "authoring_document_revision_not_monotonic");
        SolumVfxRecipe beforeStale = api.recipe();
        SolumVfxCompiledRecipe compiledBeforeStale = api.compiled();
        long eventBeforeStale = api.eventRevision();
        require(!api.applyIfRevision(documentRevision, beforeStale),
            "authoring_stale_document_edit_accepted");
        require(api.canonicalJson().equals(beforeStale.toCanonicalJson()) && api.compiled() == compiledBeforeStale
                && api.eventRevision() == eventBeforeStale
                && api.documentRevision() == documentRevision + 1L,
            "authoring_stale_reject_mutated_execution_or_document");
        require(api.status().contains("DOCUMENT_REVISION_CONFLICT"),
            "authoring_stale_reject_reason_missing");
        SolumVfxAuthoringApi history = new SolumVfxAuthoringApi();
        String originalDocument = history.canonicalJson();
        SolumVfxRecipe inputDocument = history.recipe().withIntensity(1.2f);
        require(history.apply(inputDocument), "authoring_history_edit_rejected");
        String changedDocument = history.canonicalJson();
        inputDocument.system.layers[0] = null;
        SolumVfxRecipe exposedDocument = history.recipe();
        exposedDocument.system.layers[0].modules[0] = null;
        require(history.canonicalJson().equals(changedDocument),
            "authoring_external_arrays_corrupted_document");
        require(history.undo() && history.canonicalJson().equals(originalDocument),
            "authoring_undo_document_mismatch");
        require(history.redo() && history.canonicalJson().equals(changedDocument),
            "authoring_redo_document_mismatch");
        require(history.undo(), "authoring_second_undo_rejected");
        require(history.apply(history.recipe().withIntensity(1.3f)) && !history.canRedo(),
            "authoring_new_edit_did_not_clear_redo");
        int beforeRejectedDepth = history.undoDepth();
        require(!history.addLayer(null) && history.undoDepth() == beforeRejectedDepth,
            "authoring_rejected_edit_changed_history");
        for (int i = 0; i < 40; i++) {
            require(history.apply(history.recipe().withIntensity(1.0f + i * 0.01f)),
                "authoring_bounded_history_edit_rejected");
        }
        require(history.undoDepth() == 32, "authoring_history_unbounded");
        for (int i = 0; i < 32; i++) require(history.undo(), "authoring_history_lost_entry");
        require(!history.canUndo() && !history.undo() && history.redoDepth() == 32,
            "authoring_history_boundary_invalid");
        SolumVfxAuthoringApi savedAb = new SolumVfxAuthoringApi();
        savedAb.save();
        String savedDocument = savedAb.canonicalJson();
        require(savedAb.apply(savedAb.recipe().withIntensity(1.4f)),
            "authoring_ab_edit_rejected");
        savedAb.play();
        long beforeUndoEvent = savedAb.eventRevision();
        require(savedAb.undo() && savedAb.enabled()
                && savedAb.eventRevision() == beforeUndoEvent + 1L,
            "authoring_live_undo_not_published_once");
        savedAb.selectAb(false);
        savedAb.compiled().system.layers[0] = null;
        require(savedAb.canonicalJson().equals(savedDocument),
            "authoring_runtime_export_mutated_saved_document");
        savedAb.selectAb(false);
        require(savedAb.compiled().system.layers[0] != null,
            "authoring_ab_saved_snapshot_corrupted");
        long initialEvent = api.eventRevision();
        api.play();
        require(api.documentRevision() == documentRevision + 1L,
            "authoring_playback_changed_document_revision");
        require(api.enabled(), "api_play_failed");
        require(api.eventRevision() > initialEvent, "event_revision_not_advanced");
        SolumVfxRecipe edited = api.recipe().withSurface(SolumVfxRecipe.SurfaceSemantic.WATER);
        require(api.apply(edited), "live_edit_rejected");
        api.save();
        api.selectAb(false);
        require(api.enabled(), "ab_a_disabled");
        api.selectAb(true);
        require(api.enabled(), "ab_b_disabled");
        require(api.createSystem(SolumVfxRecipe.Archetype.AREA),
            "api_create_system_failed");
        require(api.recipe().system.id.contains("ground_summon"),
            "api_created_wrong_system");
        String firstLayer = api.recipe().system.layers[0].id;
        require(api.setLayerMaterial(firstLayer,
            SolumVfxRecipe.smokePlume().system.layers[0].material),
            "api_mixed_material_edit_failed");
        require(api.recipe().system.layers[0].material.blendMode == SolumVfxSystem.BlendMode.ALPHA,
            "api_material_truth_not_retained");
        require(api.setLayerSizeSource(firstLayer,
            SolumVfxParameterSource.curve(0.1f, 0.5f, 1.0f, 0.2f)),
            "api_parameter_source_failed");
        require(api.setLayerCoverage(firstLayer,
            SolumVfxSystem.CoverageMode.CUTOUT_DIAMOND),
            "api_coverage_edit_failed");
        require(api.addLayer(SolumVfxSystem.authoringLayer("authored_layer")),
            "api_add_layer_failed");
        require(api.duplicateLayer("authored_layer", "authored_layer_copy"),
            "api_duplicate_layer_failed");
        require(api.moveLayer("authored_layer_copy", -1),
            "api_move_layer_failed");
        require(api.removeLayer("authored_layer_copy"),
            "api_remove_layer_failed");
        require(api.cloneSystem("test_clone"), "api_clone_failed");
        require(api.recipe().system.id.equals("test_clone"), "api_clone_id_wrong");
        api.stop();
        require(!api.enabled(), "api_stop_failed");
        System.out.println("SOLUM_VFX_HERO_CONTRACT=PASS");
    }

    private static SolumVfxSystem.Layer clockLayer(
            SolumVfxSystem.Layer seed, float flags, boolean rate) {
        SolumVfxSystem.Module birth = SolumVfxSystem.Module.scalar("clock_birth",
            rate ? SolumVfxSystem.ModuleType.SPAWN_RATE : SolumVfxSystem.ModuleType.INSTANT_BURST,
            SolumVfxParameterSource.constant(1));
        SolumVfxSystem.Module clock = SolumVfxSystem.Module.scalar("source_clock",
            SolumVfxSystem.ModuleType.PARTICLE_STATE_CLOCK,
            SolumVfxParameterSource.constant(flags));
        return new SolumVfxSystem.Layer("clock_test", seed.revision, true, seed.space,
            seed.spawnShape, seed.renderer, seed.surfaceFilter, 4,
            SolumVfxParameterSource.constant(1), seed.spawnRadius, seed.size, seed.material,
            new SolumVfxSystem.Module[] {birth, clock}, new SolumVfxSystem.EventBinding[0],
            seed.meshResourceId, seed.maskResourceId, seed.coverageMode);
    }

    private static SolumVfxSystem.Layer axisLayer(SolumVfxSystem.Layer seed,
            SolumVfxSystem.Module birth, SolumVfxSystem.Module current) {
        return new SolumVfxSystem.Layer("axis_fixture", seed.revision, true, seed.space,
            seed.spawnShape, seed.renderer, seed.surfaceFilter, seed.budget, seed.lifetime,
            seed.spawnRadius, seed.size, seed.material,
            new SolumVfxSystem.Module[] {birth, current}, new SolumVfxSystem.EventBinding[0],
            seed.meshResourceId, seed.maskResourceId, seed.coverageMode);
    }

    private static SolumVfxSystem.Layer budgetLayer(
            SolumVfxSystem.Layer seed, String id, int budget) {
        return new SolumVfxSystem.Layer(id, seed.revision, seed.enabled, seed.space,
            seed.spawnShape, seed.renderer, seed.surfaceFilter, budget, seed.lifetime,
            seed.spawnRadius, seed.size, seed.material, seed.modules, seed.events,
            seed.meshResourceId, seed.maskResourceId, seed.coverageMode);
    }

    private static void require(boolean value, String reason) {
        if (!value) throw new IllegalStateException(reason);
    }

    private static SolumVfxBirthProgram.Instruction birthConstant(int width,double... values) {
        return new SolumVfxBirthProgram.Instruction(SolumVfxBirthProgram.Op.CONST,
            SolumVfxBirthProgram.Kind.FLOAT,width,new int[0],values,0);
    }
}
'''


def main() -> int:
    sources = [
        ROOT / "apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java",
        SRC / "SolumVfxRecipe.java",
        SRC / "SolumVfxParameterSource.java",
        SRC / "SolumVfxColorSource.java",
        SRC / "SolumVfxSystem.java",
        SRC / "SolumVfxBirthProgram.java",
        SRC / "SolumNiagaraRandom.java",
        SRC / "SolumVfxExecutionPlan.java",
        SRC / "SolumVfxParticleClock.java",
        SRC / "SolumVfxCoverageCostModel.java",
        SRC / "SolumVfxEventChannel.java",
        SRC / "SolumVfxEventExecution.java",
        SRC / "SolumVfxSpacePose.java",
        SRC / "SolumVfxSpaceBindings.java",
        SRC / "SolumVfxImpactEvent.java",
        SRC / "SolumVfxHeroRequest.java",
        SRC / "SolumVfxResourceCatalog.java",
        SRC / "SolumVfxFrameContext.java",
        SRC / "SolumVfxSceneQuery.java",
        SRC / "SolumVfxSceneHit.java",
        SRC / "SolumVfxSurfaceInteractionProfile.java",
        SRC / "SolumVfxCoherentFlow.java",
        SRC / "SolumVfxRibbonMath.java",
        SRC / "SolumVfxWorldEffectRequest.java",
        SRC / "SolumVfxWorldEffectSink.java",
        SRC / "SolumVfxCompiledRecipe.java",
        SRC / "SolumVfxRecipeCompiler.java",
        SRC / "SolumVfxAuthoringApi.java",
        SRC / "SolumVfxEditorPreviewPolicy.java",
        SRC / "SolumVfxIndexedMesh.java",
        SRC / "SolumVfxIndexedMeshBatch.java",
        SRC / "SolumVfxTangentFrame.java",
        SRC / "SolumVfxSurfaceNative.java",
    ]
    with tempfile.TemporaryDirectory(prefix="solum_vfx_hero_test_") as temp:
        temp_path = pathlib.Path(temp)
        harness = temp_path / "HeroContractHarness.java"
        harness.write_text(HARNESS, encoding="utf-8")
        subprocess.run(
            ["javac", "-J-Xmx256m", "-sourcepath", str(ROOT / "apps/engine/src/main/java"), "-Xprefer:source",
             "-d", str(temp_path), *(str(path) for path in sources), str(harness),
             str(ROOT / "tools/device_reality_lab/probes/SolumVfxMaterialContractFixture.java")],
            check=True,
        )
        subprocess.run(
            ["java", "-cp", str(temp_path), "com.solum.engine.vfx.HeroContractHarness"],
            check=True,
        )
        subprocess.run(["java", "-cp", str(temp_path),
                        "com.solum.engine.vfx.SolumVfxMaterialContractFixture"], check=True)
    activity = (ROOT / "apps/engine/src/main/java/com/solum/engine/FilamentGlbPreviewActivity.java").read_text(
        encoding="utf-8"
    )
    presenter = (SRC / "SolumFilamentHeroVfxPresenter.java").read_text(encoding="utf-8")
    hero_material = (ROOT
        / "apps/engine/src/main/materials/solum_vfx_hero_energy_v1.mat").read_text(
            encoding="utf-8"
        )
    whirlwind_proof = (ROOT
        / "tools/device_reality_lab/probes/SolumVfxCoreV3VisualProof.java").read_text(
            encoding="utf-8"
        )
    required_activity_contracts = {
        "uds_palette_reused": 'P63HsvColorPickerDialog.show(\n            this, "hero_vfx"',
        "play_trigger_present": 'setTag("p63.play.vfx.retrigger")',
        "editor_focus_present": "focusHeroVfxInEditor();",
        "capability_preview_focus": "SolumVfxEditorPreviewPolicy.focus(",
        "collision_preview_typed_input": "needsSurfacePreviewInput(recipe)",
        "slider_reads_recipe": "() -> heroVfxApi.recipe().intensity",
        "explicit_placement_owner": "heroVfxEditorPlacementExplicit",
        "fixture_selection_preserves_gameplay_attachment_policy": "heroVfxEditorAttachmentExplicit",
        "gizmo_anchor_signature": "heroVfxEditorPreviewAnchorSignature",
        "gizmo_drag_suspends_world_latch": "EDITOR_PREVIEW_ANCHOR_EDIT_ACTIVE",
        "gizmo_commit_retriggers_world_latch": 'armHeroVfxCausalDispatch("editor_anchor_transform")',
        "explicit_attachment_disarms_fixture_override": "applyHeroVfxAttachmentSelection(next)",
        "explicit_layer_space_disarms_fixture_override": "acceptHeroVfxExplicitSpaceSelection(accepted)",
        "existing_editor_gizmo_selects_vfx_anchor": "selectHeroVfxPreviewAnchorForGizmo()",
    }
    for name, needle in required_activity_contracts.items():
        if needle not in activity:
            raise RuntimeError(f"hero_activity_contract_missing_{name}")
    if "recipe.colorTheme.primary" in presenter or "theme.primary" in presenter:
        raise RuntimeError("hero_presenter_bypasses_canonical_custom_color")
    if "buildLayeredSystem(frame, request.recipe, recipe, out," not in presenter:
        raise RuntimeError("v3_layer_interpreter_not_physical")
    if "dispatchSharedEvents(" not in presenter or "recordSpan(firstQuad, written" not in presenter:
        raise RuntimeError("v3_shared_event_batch_not_physical")
    if "source.archetype" in presenter:
        raise RuntimeError("presenter_selects_hardcoded_archetype")
    if '"hero_atlas".equals(layer.material.textureId)' in presenter or "spanAlpha" in presenter:
        raise RuntimeError("presenter_still_selects_material_by_resource_name_or_alpha_boolean")
    if "ensureMaterialBinding(" not in presenter or "compiledLayerBindings" not in presenter:
        raise RuntimeError("descriptor_material_binding_not_physical")
    if ("MAX_QUADS = SolumVfxRecipeCompiler.MAX_OUTPUT_QUADS" not in presenter
            or "new RenderableManager.Builder(physicalSpans)" not in presenter
            or "int physicalSpans=sourceDistortionPairSlots?MAX_DRAW_SPANS*2:MAX_DRAW_SPANS;" not in presenter):
        raise RuntimeError("capacity_budget_not_shared_or_draw_spans_unbounded")
    if "flowedLocal = featureFlowUv(local)" not in hero_material \
            or "cell + flowedPaddedLocal * invGrid" not in hero_material:
        raise RuntimeError("flow_feature_does_not_advect_primary_authored_texture")
    # UE centimeters/right-handed Z-up -> SOLUM/Filament metres: (Y, Z, -X) * .01.
    # The donor dark emitter is +350 cm/s on UE X, hence (0, 0, -3.5), not +X.
    if ('SolumVfxParameterSource.constant(0.0f),\n'
            '                        SolumVfxParameterSource.constant(0.0f),\n'
            '                        SolumVfxParameterSource.constant(-3.5f)') \
            not in whirlwind_proof:
        raise RuntimeError("donor_world_velocity_not_converted_from_ue_axes")
    if 'button("Burst"' in activity or 'button("Weather"' in activity:
        raise RuntimeError("unsupported_v1_archetype_button_still_present")
    manifest = json.loads((ROOT
        / "apps/engine/src/main/assets/env/p63/vfx/hero/hero_resource_manifest.json")
        .read_text(encoding="utf-8"))
    if manifest.get("targetApis") != ["opengl", "vulkan"]:
        raise RuntimeError("hero_filamat_backend_contract_not_fail_closed")
    for needle in ("RUNTIME_CAUSAL_EVENT_FILE", "VFX_DISPATCH_BEGIN",
                   "VFX_BACKEND_FAILED", "runtimeCausalEvent="):
        if needle not in activity:
            raise RuntimeError("vfx_causal_diagnostics_missing_" + needle)
    print("SOLUM_VFX_CORE_V2_CONTRACT=PASS")
    print("SOLUM_VFX_CORE_V3_CONTRACT=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
