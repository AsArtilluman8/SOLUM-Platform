#!/usr/bin/env python3
"""Bounded source-verified Jolt surface check and Filament/Reel capture, no APK build."""
import argparse,csv,hashlib,json,math,os,shutil,signal,subprocess,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'_work/water_system_20261119';SDK=Path('/data/data/com.termux/files/home/android-sdk')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def temp():
    # A transient Termux API timeout is not a renderer crash and not permission
    # to invent a temperature. One fresh bounded retry, then fail closed.
    for attempt in range(2):
        try:
            value=json.loads(subprocess.check_output(['termux-battery-status'],text=True,timeout=8 if attempt==0 else 12))['temperature']
            if not isinstance(value,(float,int)) or not 0<value<80:raise ValueError('THERMAL_READING_INVALID')
            return value
        except subprocess.TimeoutExpired:
            if attempt:raise RuntimeError('THERMAL_SENSOR_UNAVAILABLE_AFTER_FRESH_RETRY')
            print('OWNER=WATER_TARGET REASON_CODE=THERMAL_SENSOR_TIMEOUT ACTION_TAKEN=ONE_FRESH_BOUNDED_RETRY',flush=True)
def mem():return next(int(s.split()[1])*1024 for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:'))

SWEEP_MARKS={0:'IMPACT_TOP',18:'IMPACT_TOP',42:'IMPACT_TOP',96:'OBJECT_GRAZING',
             163:'SHALLOW_SHORE',239:'FAR_HORIZON'}

def validate_sweep(path,frames=240):
    marks={frame:shot for frame,shot in SWEEP_MARKS.items() if frame<frames}
    with path.open(newline='') as f:
        rows=list(csv.DictReader(f))
    expected=[(frame,shot,slot) for frame,shot in marks.items() for slot in range(4)]
    actual=[(int(r['frame']),r['shot'],int(r['displayed_body_slot'])) for r in rows]
    if actual!=expected or not all(math.isfinite(float(r[f'm{i}'])) for r in rows for i in range(16)):
        raise RuntimeError('DEFECT_SWEEP_FRAME_POSE_MISMATCH')
    # At tick zero the water fixture spawns four distinct world positions.
    # Child-local matrices are finite and ordered too, but are not poses.
    for row,x in zip(rows[:4],(-1.8,-.6,.6,1.8),strict=True):
        for axis,want in zip(('m12','m13','m14'),(x,3.5,6.0),strict=True):
            if abs(float(row[axis])-want)>.015:raise RuntimeError('DEFECT_SWEEP_INITIAL_WORLD_POSE_MISMATCH')
    for slot in range(4):
        if len({tuple(r[f'm{i}'] for i in range(12,15)) for r in rows[slot::4]})<2:
            raise RuntimeError('DEFECT_SWEEP_BODY_POSE_STALE')
    return {'evidence_frames':[{'frame':frame,'shot':shot,'seconds_at_60fps':frame/60}
                               for frame,shot in marks.items()],
            'pose_samples':len(rows),'pose_kind':'FILAMENT_DISPLAYED_WORLD_TRANSFORMS_NOT_FLUID_INTERSECTIONS'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--frames',type=int,default=120);p.add_argument('--suffix',default='01');p.add_argument('--temperature-limit-c',type=float,choices=(45,46),default=45);p.add_argument('--reuse-compiled',type=Path);p.add_argument('--source',action='store_true');p.add_argument('--ssr-probe',action='store_true');p.add_argument('--ocean',action='store_true');p.add_argument('--moving-camera',action='store_true');p.add_argument('--cloud-resolve',type=Path);p.add_argument('--cloud-trace-dir',type=Path);p.add_argument('--material-variant',default='PBR_SURFACE',choices=('PBR_SURFACE','FLAT_SURFACE','NO_DETAIL','FLAT_NO_DETAIL','NO_ABSORPTION','NO_REFRACTION','NO_FOAM','DEPTH_FIELD','AVAILABILITY_FIELD','RAY_REASON_FIELD','SOURCE_RAY_COLOR','NATIVE_DEPTH_UV','ORIGINAL_SOURCE_PARITY','STATE_BITS','SINGLE_LAYER_TRANSPORT'));p.add_argument('--height',type=int,choices=(360,540,720),default=360);p.add_argument('--spectral-micro',action='store_true');p.add_argument('--sky-snapshot',action='store_true');p.add_argument('--environment-aerial',action='store_true');p.add_argument('--sky-snapshot-raw',action='store_true');p.add_argument('--dry-reference',action='store_true');p.add_argument('--no-water-shadows',action='store_true');p.add_argument('--no-taa',action='store_true');p.add_argument('--no-bodies',action='store_true');p.add_argument('--bed-source',action='store_true')
    p.add_argument('--coherent-bed',action='store_true')
    p.add_argument('--open-ocean-shelf',action='store_true')
    p.add_argument('--object-crosscheck',action='store_true')
    p.add_argument('--diag-world-bed-classification',action='store_true')
    p.add_argument('--optics-repair',action='store_true')
    p.add_argument('--diag-endpoints',action='store_true')
    p.add_argument('--coherent-object-source',action='store_true')
    p.add_argument('--object-ray-search',action='store_true')
    p.add_argument('--object-texel-proof',action='store_true')
    p.add_argument('--shore-camera',action='store_true')
    p.add_argument('--shore-group-foam',action='store_true')
    p.add_argument('--shore-runup',action='store_true')
    p.add_argument('--shore-surf',action='store_true')
    p.add_argument('--native-build-tag')
    p.add_argument('--no-cloud-history',action='store_true')
    p.add_argument('--uds-sunset',action='store_true')
    p.add_argument('--sunset-review',action='store_true')
    p.add_argument('--sunset-sunfx',action='store_true')
    p.add_argument('--continue-sunfx-compile',choices=('sunsetfx98',))
    p.add_argument('--defect-sweep',action='store_true')
    p.add_argument('--park-pond',action='store_true')
    p.add_argument('--terrace-assets',type=Path)
    p.add_argument('--map-lake-assets',type=Path)
    p.add_argument('--lake-cinematic',action='store_true')
    p.add_argument('--lake-quick',action='store_true',help='Three 16-frame lake review windows; no full Reel')
    p.add_argument('--reuse-render-set',type=Path)
    a=p.parse_args()
    # Additional bounded environment control,not a different water renderer.
    # Parsed separately to preserve existing command lines.
    if not 1<=a.frames<=360 or not a.suffix.isalnum():raise ValueError('BOUNDED_CAPTURE_ARGUMENTS')
    if a.lake_quick and not (a.lake_cinematic and a.frames==48):
        p.error('--lake-quick requires --lake-cinematic and 48 output frames')
    if a.park_pond and (not a.ocean or not a.moving_camera or a.source or a.dry_reference
            or a.open_ocean_shelf or a.shore_camera or a.defect_sweep or a.uds_sunset
            or not a.no_cloud_history or not a.coherent_object_source or a.cloud_resolve or a.cloud_trace_dir):
        p.error('--park-pond needs moving camera, coherent object source, and its own current-frame sky resolve')
    if a.terrace_assets and not (a.park_pond and a.sky_snapshot and not a.sky_snapshot_raw
            and a.ssr_probe and a.frames==300 and a.height==540 and not a.no_bodies and not a.no_taa):
        p.error('--terrace-assets requires a 540p 300-frame park-pond run with TAA, SSR and current UDS')
    if a.map_lake_assets and (a.terrace_assets or not (a.park_pond and a.sky_snapshot and not a.sky_snapshot_raw
            and a.ssr_probe and a.frames==(48 if a.lake_quick else 300 if a.lake_cinematic else 120) and a.no_bodies and not a.no_taa
            and (a.height==540 or a.lake_cinematic and a.height==720))):
        p.error('--map-lake-assets requires a bounded lake shot with current UDS')
    if a.lake_cinematic and not (a.map_lake_assets and a.environment_aerial and a.spectral_micro
            and a.coherent_bed and not a.uds_sunset):
        p.error('--lake-cinematic requires map-lake assets, aerial, spectrum and coherent bed')
    if a.coherent_bed and (not a.bed_source or a.material_variant!='SINGLE_LAYER_TRANSPORT'):
        p.error('--coherent-bed requires --bed-source and SINGLE_LAYER_TRANSPORT')
    if a.open_ocean_shelf and (not a.ocean or not a.coherent_bed):
        p.error('--open-ocean-shelf requires --ocean and --coherent-bed')
    if a.object_crosscheck and (not a.ocean or a.moving_camera):
        p.error('--object-crosscheck requires --ocean and a static camera')
    if a.diag_world_bed_classification and not a.coherent_bed:
        p.error('--diag-world-bed-classification requires --coherent-bed')
    if a.optics_repair and (not (a.open_ocean_shelf or a.park_pond and a.coherent_bed) or a.diag_world_bed_classification):
        p.error('--optics-repair requires the coherent bed and ordinary bed classifier')
    if a.diag_endpoints and not a.optics_repair:
        p.error('--diag-endpoints requires --optics-repair')
    if a.coherent_object_source and (not a.optics_repair or a.diag_endpoints):
        p.error('--coherent-object-source requires --optics-repair without --diag-endpoints')
    if a.object_ray_search and not a.coherent_object_source:
        p.error('--object-ray-search requires --coherent-object-source')
    if a.object_texel_proof and not a.object_ray_search:
        p.error('--object-texel-proof requires --object-ray-search')
    if a.shore_camera and (not a.ocean or a.object_crosscheck or a.moving_camera or a.defect_sweep):
        p.error('--shore-camera requires --ocean without other camera profiles')
    if a.shore_group_foam and not a.optics_repair:
        p.error('--shore-group-foam requires --optics-repair')
    if a.shore_runup and (not a.open_ocean_shelf or not a.native_build_tag or a.source or a.dry_reference):
        p.error('--shore-runup requires a tagged native build and visible open-ocean-shelf water')
    if a.shore_surf and not (a.shore_runup and a.shore_group_foam):
        p.error('--shore-surf requires --shore-runup and --shore-group-foam')
    if a.native_build_tag and not a.native_build_tag.isalnum():
        p.error('native build tag must be alphanumeric')
    native_dir=OUT/('native_'+a.native_build_tag) if a.native_build_tag else OUT
    native_binary=native_dir/'libsolum_jolt_physics.so'
    if a.no_cloud_history and not a.ocean:
        p.error('--no-cloud-history requires --ocean')
    if a.uds_sunset and (not a.ocean or not a.sky_snapshot):
        p.error('--uds-sunset requires --ocean and --sky-snapshot so lighting and reflection agree')
    if a.sunset_review and not (a.uds_sunset and a.shore_surf and a.shore_camera and a.no_cloud_history and a.height==540):
        p.error('--sunset-review requires 540p sunset surf/shore camera and no cloud history')
    if a.sunset_sunfx and (not (a.sunset_review and a.no_bodies) or a.cloud_resolve or a.cloud_trace_dir):
        p.error('--sunset-sunfx requires --sunset-review --no-bodies and its own cloud resolve')
    if a.continue_sunfx_compile and (not a.sunset_sunfx or a.reuse_compiled):
        p.error('--continue-sunfx-compile requires --sunset-sunfx without other compiler reuse')
    if a.reuse_render_set and (not (a.terrace_assets or a.map_lake_assets) or a.continue_sunfx_compile):
        p.error('--reuse-render-set is for scoped water review revisions')
    if a.defect_sweep and (not a.ocean or a.frames not in (48,240) or any(
        (a.source,a.dry_reference,a.no_bodies,a.moving_camera,a.object_crosscheck))):
        p.error('--defect-sweep requires --ocean --frames 48 or 240 with bodies and no other camera control')
    target=OUT/('capture_'+a.suffix);target.mkdir(exist_ok=False)
    report=dict(owner='WATER_NATIVE_SURFACE_TARGET',status='STARTED',thermal_cap_c=a.temperature_limit_c,disk_floor_bytes=1024**3,performance='NOT_MEASURED',visual='NOT_REVIEWED',commands=[])
    def save():(target/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    def run(name,cmd,env=None,timeout=120):
        if name=='native_reel' and a.lake_cinematic:timeout=max(timeout,240 if a.lake_quick else 540)
        initial_ram=1024 if name=='native_reel' and a.lake_cinematic and a.height==720 else 768
        if shutil.disk_usage(OUT).free<1024**3 or mem()<initial_ram*1024**2:raise RuntimeError('DISK_OR_RAM_PREFLIGHT')
        if temp()>=a.temperature_limit_c:raise RuntimeError('THERMAL_PREFLIGHT')
        report['commands'].append(list(map(str,cmd)));save()
        with (target/(name+'.log')).open('w') as log:
            child=subprocess.Popen(list(map(str,cmd)),stdout=log,stderr=subprocess.STDOUT,cwd=ROOT,env=env,start_new_session=True)
            report.update(stage=name,pid=child.pid);save();start=last=time.monotonic();first_wait=None
            try:
                while child.poll() is None:
                    if time.monotonic()-start>timeout:raise RuntimeError(name+'_TIMEOUT')
                    if name=='native_reel':
                        marker=target/'last_action.txt'
                        waiting=marker.exists() and 'FIRST_FRAME_GPU_WAIT' in marker.read_text()
                        if waiting and first_wait is None:first_wait=time.monotonic()
                        if not waiting:first_wait=None
                        if first_wait is not None and time.monotonic()-first_wait>30:
                            raise RuntimeError('FIRST_FRAME_GPU_WAIT_EXCEEDED_30S')
                    if mem()<512*1024**2 or shutil.disk_usage(OUT).free<1024**3:raise RuntimeError('RESOURCE_RESERVE_STOP')
                    if time.monotonic()-last>12:
                        last=time.monotonic();report['temperature_latest_c']=temp();save()
                        if report['temperature_latest_c']>=a.temperature_limit_c:raise RuntimeError('THERMAL_STOP')
                    time.sleep(.3)
                if child.returncode:raise RuntimeError(name+'_EXIT_'+str(child.returncode))
            finally:
                if child.poll() is None:
                    os.killpg(child.pid,signal.SIGTERM)
                    try:child.wait(timeout=4)
                    except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
    try:
        old=ROOT/'_work/matter_buoyancy_20261107'
        changed='apps/engine/src/main/java/com/solum/engine/physics/SolumJoltPhysicsBackend.java'
        classes=target/'classes';classes.mkdir();android=SDK/'platforms/android-34/android.jar';filament=ROOT/'_work/matter_foundation_20261106/filament_bundle/package/classes.jar'
        gltfio=ROOT/'_work/matter_foundation_20261106/filament_bundle/device/gltfio_classes.jar'
        src=ROOT/'apps/engine/src/main/java/com/solum/engine'
        # Current P3 evolved since07Nov: compile its current small owner closure,
        # not an unrelated old lab.jar hidden behind a SHA exception.
        sources=sorted((src/'physics').glob('*.java'))+sorted((src/'matter').glob('*.java'))
        sources+=[Path(__file__).with_name(f) for f in ('SurfaceDeviceCheck.java','BuoyancyDeviceCheck.java','SurfacePreview.java','OceanBenchmark.java','OceanFixtureData.java','WaterSkySnapshot.java','WaterSunFx.java','PondReviewGeometry.java','PondTerraceScene.java')]
        sources+=[ROOT/'tools/device_reality_lab/probes'/f for f in ('SolumReelRecorder.java','SolumReelEncoder.java')]
        sources.extend(Path(__file__).with_name(f) for f in ('MapLakeDressing.java','LakeBoatFixture.java','LakeSunDust.java','LakePlanarReflection.java'))
        if a.lake_cinematic:sources.append(Path(__file__).with_name('LakeMotionDeviceCheck.java'))
        report['source_sha256']={str(f):sha(f) for f in sources};save()
        native_build=json.loads((native_dir/'native_build.json').read_text())
        if native_build.get('status')!='PASS_NOT_RUNTIME':raise RuntimeError('SURFACE_NATIVE_BUILD_NOT_CURRENT_PASS')
        for path,pin in native_build['source_sha256'].items():
            # Capture/guard Python provenance is not a native compiler input;
            # changing capture flags must not force a Jolt adapter rebuild.
            if Path(path).suffix in ('.h','.cpp','.inc') and sha(Path(path))!=pin:
                raise RuntimeError('SURFACE_NATIVE_INPUT_STALE:'+path)
        if native_build['artifacts']['libsolum_jolt_physics.so']!=sha(native_binary):
            raise RuntimeError('SURFACE_NATIVE_BINARY_STALE')
        report['render_source_sha256']={str(f):sha(f) for f in (ROOT/'apps/engine/src/main/materials/solum_water_surface_v1.mat',ROOT/'apps/engine/src/main/cpp/matter/SolumWaterSpectrum.inc')}
        report['render_source_sha256'][str(ROOT/'apps/engine/src/main/materials/solum_water_bed_material.inc')]=sha(ROOT/'apps/engine/src/main/materials/solum_water_bed_material.inc')
        report['water_profile']=[-1500,1500,-1494,1506,.65,150,180,1,1,0,0,2,3.141592653589793] if a.ocean else [-5,5,1,11,.075,2,2.5,1.1,.8,0,0]
        if a.park_pond:
            report['water_profile']=[-14,14,-12,15,.035,6,8,1,.82,0,0,2,.76]
            report['reflection_scope']='SSR_OPTION_AND_OPAQUE_GEOMETRY; MATCHED_PIXEL_HIT_AND_OFFSCREEN_PROOF_PENDING'
            report['reel_encoding']={'bitrate_requested':900000,'packet_payload_limit_bytes':10*1024**2}
        if a.terrace_assets:
            report['water_profile']=[-14,14,-12,15,.014,6,8,.81,.71,0,0,2,.76]
            report['reel_encoding']={'bitrate_requested':775000,'packet_payload_limit_bytes':14*1024**2,'fps':30}
            report['terrace_requested']=True
        if a.map_lake_assets:
            report['water_profile']=[-33,21,-28,15,.036,7,9,.79,.61,0,0,2,1.09]
            report['reel_encoding']={'bitrate_requested':1200000 if a.lake_cinematic else 1400000,
                'packet_payload_limit_bytes':(16 if a.lake_quick else (72 if a.height==720 else 40) if a.lake_cinematic else 8)*1024**2,'fps':30}
            if a.lake_quick:report['lake_review_logical_windows']=[[0,15],[135,150],[284,299]]
            report['map_zone']='lake_wake'
            report['boat_dynamics']='REQUESTED_NATIVE_JOLT' if a.lake_cinematic else 'UNAVAILABLE_STATIC_DOCKED'
            if a.lake_cinematic:report['water_profile']='RUNTIME_UDS_WIND_SNAPSHOT_TO_NATIVE_AND_SHADER'
        report['render_source_sha256'][str(ROOT/'apps/engine/src/main/materials/solum_water_gerstner.inc')]=sha(ROOT/'apps/engine/src/main/materials/solum_water_gerstner.inc')
        wet_depth_source=ROOT/'apps/engine/src/main/cpp/matter/SolumWaterWetDepth.inc'
        report['render_source_sha256'][str(wet_depth_source)]=sha(wet_depth_source)
        if a.shore_runup and native_build['source_sha256'].get(str(wet_depth_source))!=sha(wet_depth_source):
            raise RuntimeError('SHORE_RUNUP_SHARED_MATH_NOT_IN_NATIVE_RECEIPT')
        report['native_build_tag']=a.native_build_tag
        report['shore_runup_requested']=a.shore_runup
        report['shore_surf_requested']=a.shore_surf
        if a.shore_surf:
            shore=ROOT/'apps/engine/src/main/materials/solum_water_shore_wetting.inc'
            report['render_source_sha256'][str(shore)]=sha(shore)
        report['bed_binding']='SAME_AUTHORED_256x256_FLOAT_GRID_NATIVE_AND_MATERIAL' if a.ocean else 'DISABLED_SOURCE'
        report['ocean_fixture']=a.ocean
        report['moving_camera']=a.moving_camera
        report['camera_profile']='DEFECT_SWEEP_V1' if a.defect_sweep else 'OBJECT_CROSSCHECK' if a.object_crosscheck else 'BASELINE'
        if a.shore_camera:report['camera_profile']='SHORE_CAMERA_V1'
        if a.park_pond:report['camera_profile']='PARK_POND_V1'
        report['taa_enabled']=not a.no_taa
        report['cloud_history_requested']=not a.no_cloud_history
        report['environment_aerial_requested']=a.environment_aerial
        report['uds_sunset_requested']=a.uds_sunset
        report['sunset_review_requested']=a.sunset_review
        report['sunset_sunfx_requested']=a.sunset_sunfx
        report['micro_wave_mode']='SPECTRAL_IMMUTABLE_MOMENTS' if a.spectral_micro else 'SOURCE_STATIC_NORMAL'
        report['sky_specular_mode']='DIAGNOSTIC_RAW_UDS_CUBE_NOT_GGX' if a.sky_snapshot_raw else 'REQUESTED_ONE_SHOT_CURRENT_UDS_SKY128' if a.sky_snapshot else 'SOURCE_STATIC_HDRI'
        report['requested_resolution']=[a.height*16//9,a.height]
        report['environment_owner']='PACKAGED_20261118_UDS_SOURCE_NOT_RECOMPILED' if a.ocean else 'ANALYTIC_TEST_IBL'
        report['shore_collision']='VISUAL_SLOPE_ONLY_EXISTING_P3_FLAT_COLLIDER_RETAINED' if a.ocean else 'P3_SOURCE'
        report['visual_mode']='SOURCE_MARKER' if a.source else 'PBR_SURFACE'
        report['ssr_probe']=a.ssr_probe
        report['dry_reference']=a.dry_reference
        report['body_visuals_removed']=a.no_bodies
        report['bed_colour_source_requested']=a.bed_source
        report['water_receives_shadows']=not a.no_water_shadows
        report['material_diagnostic_variant']=a.material_variant
        report['material_source_sha256']=sha(ROOT/'apps/engine/src/main/materials/solum_water_surface_v1.mat')
        if a.ocean:
            beach_source=ROOT/'apps/engine/src/main/materials/solum_water_beach_fixture_v1.mat'
            report['beach_material_source_sha256']=sha(beach_source)
            report['render_source_sha256'][str(beach_source)]=report['beach_material_source_sha256']
        report['coherent_bed_requested']=a.coherent_bed
        report['world_bed_classification_probe']=a.diag_world_bed_classification
        report['optics_repair_requested']=a.optics_repair
        report['endpoint_diagnostic_requested']=a.diag_endpoints
        report['coherent_object_source_requested']=a.coherent_object_source
        report['object_ray_search_requested']=a.object_ray_search
        report['object_texel_proof_requested']=a.object_texel_proof
        report['shore_group_foam_requested']=a.shore_group_foam
        report['bed_profile']='MAP_LAKE_V1' if a.map_lake_assets else 'TERRACE_POOL_V1' if a.terrace_assets else 'PARK_POND_V1' if a.park_pond else 'OPEN_OCEAN_SHELF_V1' if a.open_ocean_shelf else 'BASELINE'
        report['optical_segment_limit_metres']=64 if a.open_ocean_shelf else 9 if a.park_pond else 20
        prior=None
        prior_dir=None
        if a.continue_sunfx_compile:
            prior_dir=OUT/('capture_'+a.continue_sunfx_compile)
            prior=json.loads((prior_dir/'receipt.json').read_text())
            if (prior.get('status')!='STARTED' or not prior.get('sunset_sunfx_requested')
                or not prior['commands'][-1][0].endswith('/d8') or (prior_dir/'assets.zip').exists()
                or prior['source_sha256']!=report['source_sha256']):
                raise RuntimeError('SUNFX_PREPARED_CLOSURE_DRIFT')
            # This is the verified handoff of the interrupted 98 compile.
            # It is not evidence of a device run and cannot accept a generic
            # partial compile or mutable cache.
            approved={
                'water.filamat':'9997f06f4f277297c1d5799d5d723e337c344755eeae63bbec12f00096c906f5',
                'beach.filamat':'59292e856fab3e60c0879869892c57d4cd91e493e0fd4cab97d55b653258ea2e',
                'cloud_spatial_review.filamat':'0ab6123508072b616a30e61ea47959db2ffdd7a0fd204e35cb2243b3db638063',
                'overlay.zip':'0cd9e25470a08559fd7d8c9c17e53a7ad2132e8c8dc9f8d3a15bc42c49df0ac0'}
            for name,digest in approved.items():
                if sha(prior_dir/name)!=digest:raise RuntimeError('SUNFX_PREPARED_BINARY_DRIFT:'+name)
            with zipfile.ZipFile(prior_dir/'overlay.zip') as dex:
                if dex.testzip() is not None or dex.namelist()!=['classes.dex'] or not dex.read('classes.dex').startswith(b'dex\n'):
                    raise RuntimeError('SUNFX_PREPARED_DEX_INVALID')
            report['interrupted_compile_reused']={'source':str(prior_dir),'verified_sha256':approved}

        render_prior_dir=a.reuse_render_set.resolve() if a.reuse_render_set else None
        if render_prior_dir:
            render_prior=json.loads((render_prior_dir/'receipt.json').read_text())
            if (render_prior.get('status')!='VULKAN_JOLT_REEL_READY_NOT_VISUAL_ACCEPTED' and
                json.loads((render_prior_dir/'recovery_receipt.json').read_text()).get('status')
                    !='RECOVERED_DIAGNOSTIC_REVIEW_NOT_FINAL'):
                raise RuntimeError('TERRACE_RENDER_SET_NOT_VERIFIED')
            render_binaries={
                'water.filamat':render_prior['compiled_water_material_sha256'],
                'beach.filamat':render_prior['compiled_beach_material_sha256'],
                'cloud_spatial_review.filamat':render_prior['cloud_reconstruct_override']['sha256'],
            }
            if a.lake_cinematic:
                if render_prior.get('status')!='VULKAN_JOLT_REEL_READY_NOT_VISUAL_ACCEPTED':
                    raise RuntimeError('LAKE_RENDER_SET_REQUIRES_COMPLETE_BOUNDED_TARGET')
                render_binaries.update({filename:render_prior[key] for filename,key in (
                    ('map_ground.filamat','compiled_lake_ground_sha256'),
                    ('lake_sun_dust.filamat','compiled_lake_dust_sha256'),
                    ('lake_shaft_post.filamat','compiled_lake_shaft_post_sha256'),
                    ('analytic_sky_mobile.filamat','compiled_lake_analytic_sky_mobile.filamat_sha256'),
                    ('uds_sun_lens_flare_mobile.filamat','compiled_lake_uds_sun_lens_flare_mobile.filamat_sha256'))})
            report['render_only_reuse']={'source':str(render_prior_dir),'verified_sha256':render_binaries}
        def compile_material(name,command,destination):
            if render_prior_dir:
                expected=[str(x).replace(str(target),str(render_prior_dir)) for x in command]
                previous=render_prior_dir/destination.name
                if (expected not in render_prior['commands'] or
                    any(render_prior['render_source_sha256'].get(p)!=v for p,v in report['render_source_sha256'].items())
                    or sha(previous)!=render_binaries[destination.name]):
                    raise RuntimeError('TERRACE_RENDER_SET_DRIFT:'+name)
                shutil.copyfile(previous,destination)
                # Preserve the verified compiler identity for subsequent reuse.
                report['commands'].append(list(map(str,command)));save()
                return
            if not prior_dir:return run(name,command)
            expected=[str(x).replace(str(target),str(prior_dir)) for x in command]
            if expected not in prior['commands']:raise RuntimeError('SUNFX_PREPARED_MATERIAL_ARGS_DRIFT:'+name)
            shutil.copyfile(prior_dir/destination.name,destination)

        # Compile this capture's immutable material from its pinned sources.
        # A failed compiler MUST NOT launch an old shared water.filamat.
        water_material=target/'water.filamat'
        defines={'PBR_SURFACE':[], 'FLAT_SURFACE':['WATER_DIAG_FLAT_SURFACE'],
            'NO_DETAIL':['WATER_DIAG_NO_DETAIL'],'NO_ABSORPTION':['WATER_DIAG_NO_ABSORPTION'],
            'NO_REFRACTION':['WATER_DIAG_NO_REFRACTION'],'NO_FOAM':['WATER_DIAG_NO_FOAM'],
            'DEPTH_FIELD':['WATER_DIAG_DEPTH_FIELD'],'AVAILABILITY_FIELD':['WATER_DIAG_AVAILABILITY_FIELD'],'RAY_REASON_FIELD':['WATER_DIAG_RAY_REASON_FIELD'],'SOURCE_RAY_COLOR':['WATER_DIAG_SOURCE_RAY_COLOR'],'NATIVE_DEPTH_UV':['WATER_NATIVE_DEPTH_UV'],'ORIGINAL_SOURCE_PARITY':['WATER_DIAG_ORIGINAL_SOURCE_PARITY'],'STATE_BITS':['WATER_DIAG_STATE_BITS'],'SINGLE_LAYER_TRANSPORT':['WATER_SINGLE_LAYER_TRANSPORT']}[a.material_variant]
        if a.coherent_bed:defines.append('WATER_COHERENT_BED_SOURCE')
        if a.diag_world_bed_classification:defines.append('WATER_DIAG_WORLD_BED_CLASSIFICATION')
        if a.optics_repair:defines.append('WATER_OPTICS_REPAIR')
        if a.diag_endpoints:defines.append('WATER_DIAG_ENDPOINT_WEIGHTS')
        if a.coherent_object_source:defines.append('WATER_COHERENT_OBJECT_SOURCE')
        if a.object_ray_search:defines.append('WATER_OBJECT_RAY_SEARCH')
        if a.object_texel_proof:defines.append('WATER_OBJECT_TEXEL_PROOF')
        if a.shore_group_foam:defines.append('WATER_SHORE_GROUP_FOAM')
        if a.shore_surf:defines.append('WATER_SHORE_SURF_PACKAGE')
        if a.sunset_review:defines.append('WATER_SHORE_SUNSET_REVIEW')
        if a.park_pond:defines.append('WATER_POND_REVIEW')
        if a.terrace_assets or a.map_lake_assets:defines.append('WATER_FLOAT_CONTACTS')
        if a.lake_cinematic:defines.append('WATER_LAKE_STABLE_REVIEW')
        cmd=[ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc','-p','mobile','-a','vulkan','-o',water_material]
        cmd+=['-D'+define+'=1' for define in defines]
        cmd.append(ROOT/'apps/engine/src/main/materials/solum_water_surface_v1.mat')
        compile_material('material_compile',cmd,water_material)
        beach_material=target/'beach.filamat'
        if a.ocean:
            beach_defines=['-DWATER_SHORE_SURF_PACKAGE=1'] if a.shore_surf else []
            if a.park_pond:beach_defines.append('-DWATER_POND_REVIEW=1')
            if a.sunset_review:beach_defines.append('-DWATER_SHORE_SUNSET_REVIEW=1')
            compile_material('beach_compile',[ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc','-p','mobile','-a','vulkan','-o',beach_material,*beach_defines,ROOT/'apps/engine/src/main/materials/solum_water_beach_fixture_v1.mat'],beach_material)
            report['compiled_beach_material_sha256']=sha(beach_material);save()
        if a.sunset_sunfx or a.park_pond:
            cloud_source=ROOT/'apps/engine/src/main/materials/p63_10_cloud_temporal_resolve.mat'
            report['render_source_sha256'][str(cloud_source)]=sha(cloud_source)
            a.cloud_resolve=target/'cloud_spatial_review.filamat'
            compile_material('cloud_spatial_compile',[ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc',
                '-p','mobile','-a','vulkan','-DWATER_SUNSET_SPATIAL_REVIEW=1','-o',a.cloud_resolve,cloud_source],a.cloud_resolve)
        if a.lake_cinematic:
            ground=ROOT/'apps/engine/src/main/materials/solum_map_lake_ground_v1.mat'
            beach_material=target/'map_ground.filamat'
            report['render_source_sha256'][str(ground)]=sha(ground)
            compile_material('map_ground_compile',[ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc',
                '-p','mobile','-a','vulkan','-o',beach_material,ground],beach_material)
            report['compiled_lake_ground_sha256']=sha(beach_material)
            dust_source=ROOT/'apps/engine/src/main/materials/solum_map_lake_sun_dust_v1.mat'
            lake_dust=target/'lake_sun_dust.filamat'
            report['render_source_sha256'][str(dust_source)]=sha(dust_source)
            compile_material('lake_dust_compile',[ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc',
                '-p','mobile','-a','vulkan','-o',lake_dust,dust_source],lake_dust)
            report['compiled_lake_dust_sha256']=sha(lake_dust)
            shaft_post_source=ROOT/'apps/engine/src/main/materials/p63_10_uds_light_shafts_composite.mat'
            shaft_post=target/'lake_shaft_post.filamat'
            report['render_source_sha256'][str(shaft_post_source)]=sha(shaft_post_source)
            compile_material('lake_shaft_post_compile',[ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc',
                '-p','mobile','-a','vulkan','-DWATER_LAKE_SHAFT_POST=1','-o',shaft_post,shaft_post_source],shaft_post)
            report['compiled_lake_shaft_post_sha256']=sha(shaft_post)
            for source_name,asset_name,condition in (
                    ('p63_3_analytic_sky.mat','analytic_sky_mobile.filamat','WATER_LAKE_SOLAR_AA'),
                    ('p63_10_uds_sun_lens_flare.mat','uds_sun_lens_flare_mobile.filamat','WATER_LAKE_FLARE_BALANCED')):
                f=ROOT/'apps/engine/src/main/materials'/source_name
                out=target/asset_name
                report['render_source_sha256'][str(f)]=sha(f)
                compile_material('lake_'+condition.lower(),[ROOT/'_work/toolchains/filament_1_71_4_arm/filament/bin/matc',
                    '-p','mobile','-a','vulkan','-D'+condition+'=1','-o',out,f],out)
                report['compiled_lake_'+asset_name+'_sha256']=sha(out)
        if prior and prior['render_source_sha256']!=report['render_source_sha256']:
            raise RuntimeError('SUNFX_PREPARED_MATERIAL_SOURCE_DRIFT')
        for path,pin in report['render_source_sha256'].items():
            if sha(Path(path))!=pin:raise RuntimeError('MATERIAL_COMPILE_SOURCE_DRIFT:'+path)
        report['compiled_water_material_sha256']=sha(water_material);save()
        overlay=target/'overlay.zip'
        if prior_dir:
            shutil.copyfile(prior_dir/'overlay.zip',overlay);report['compiler_reuse']='INTERRUPTED_SUNFX_COMPILE_VERIFIED';save()
        elif a.reuse_compiled:
            a.reuse_compiled=a.reuse_compiled.resolve()
            prior=json.loads((a.reuse_compiled/'receipt.json').read_text())
            candidate=a.reuse_compiled/'overlay.zip'
            if (prior.get('status')!='VULKAN_JOLT_REEL_READY_NOT_VISUAL_ACCEPTED'
                or prior.get('source_sha256')!=report['source_sha256']
                or prior['artifacts_sha256'].get(str(candidate))!=sha(candidate)):
                raise RuntimeError('REUSE_COMPILED_CLOSURE_DRIFT')
            shutil.copyfile(candidate,overlay);report['compiler_reuse']='EXACT_VERIFIED_SOURCE_AND_DEX';save()
        else:
            run('javac',['javac','-J-Xmx128m','-J-XX:ActiveProcessorCount=1','-source','8','-target','8','-proc:none','-sourcepath','','-cp',os.pathsep.join(map(str,(android,filament,gltfio,old/'lab.jar'))),'-d',classes,*sources])
            jar=target/'preview.jar';run('jar',['jar','cf',jar,'-C',classes,'.'])
            run('d8',[SDK/'build-tools/35.0.0/d8','-JXmx128m','-JXX:ActiveProcessorCount=1','--release','--min-api','26','--lib',android,'--classpath',filament,'--classpath',gltfio,'--classpath',old/'lab.jar','--output',overlay,jar])
        assets=target/'assets.zip'
        with zipfile.ZipFile(assets,'w',zipfile.ZIP_DEFLATED) as z:
            if a.cloud_resolve and a.cloud_trace_dir:raise RuntimeError('CLOUD_OVERRIDE_CONFLICT')
            if a.cloud_trace_dir:
                bundle=json.loads((a.cloud_trace_dir.resolve()/'receipt.json').read_text())
                if bundle.get('status')!='MATCHED_3_OF_3_COMPILED_NOT_RUNTIME_PROVEN':raise RuntimeError('CLOUD_BUNDLE_NOT_MATCHED')
                for p,pin in bundle['source_sha256'].items():
                    if sha(Path(p))!=pin:raise RuntimeError('CLOUD_BUNDLE_SOURCE_STALE:'+p)
                if bundle.get('status')!='MATCHED_3_OF_3_COMPILED_NOT_RUNTIME_PROVEN':raise RuntimeError('CLOUD_BUNDLE_NOT_COHERENT')
                if any(sha(Path(p))!=pin for p,pin in bundle['source_sha256'].items()):raise RuntimeError('CLOUD_BUNDLE_SOURCE_STALE')
                trace_files={}
                for name in ('cloud_density_trace_mobile.filamat','cloud_composite_mobile.filamat','cloud_temporal_resolve_mobile.filamat'):
                    f=a.cloud_trace_dir.resolve()/name
                    if not f.is_file():raise RuntimeError('CLOUD_OVERRIDE_COMPONENT_MISSING:'+name)
                    if bundle['artifacts'].get(name)!=sha(f):raise RuntimeError('CLOUD_BUNDLE_BINARY_MISMATCH:'+name)
                    trace_files[name]={'path':str(f),'sha256':sha(f)}
                    z.write(f,'assets/env/p63/'+name)
                report['cloud_trace_override']=trace_files
                for name in ('p63_10_cloud_volume_trace.mat','p63_10_cloud_temporal_resolve.mat'):
                    f=ROOT/'apps/engine/src/main/materials'/name
                    report['render_source_sha256'][str(f)]=sha(f)
            if a.cloud_resolve:
                f=a.cloud_resolve.resolve()
                report['cloud_reconstruct_override']={'path':str(f),'sha256':sha(f),'source_sha256':sha(ROOT/'apps/engine/src/main/materials/p63_10_cloud_temporal_resolve.mat')}
                z.write(f,'assets/env/p63/cloud_temporal_resolve_mobile.filamat')
            z.write(water_material,'assets/env/p63/water_surface.filamat')
            z.write(OUT/'capillary_normal.png','assets/env/p63/capillary_normal.png')
            foam_provenance=json.loads((OUT/'foam_provenance.json').read_text())
            if sha(OUT/'foam_cells.png')!=foam_provenance['sha256']:
                raise RuntimeError('SHORE_FOAM_DATA_SHA_MISMATCH')
            report['foam_resource']=foam_provenance
            z.write(OUT/'foam_cells.png','assets/env/p63/foam_cells.png')
            micro=json.loads((OUT/'micro_wave_provenance.json').read_text())
            z.write(OUT/'micro_wave_provenance.json','assets/env/p63/micro_wave_provenance.json')
            if a.spectral_micro:
                f=OUT/'micro_wave_moments.bin'
                if sha(f)!=micro['sha256']:raise RuntimeError('MICRO_DATA_SHA_MISMATCH')
                z.write(f,'assets/env/p63/micro_wave_moments.bin')
            report['micro_wave_resource']=micro
            if a.ocean:
                z.write(beach_material,'assets/env/p63/water_beach.filamat')
            if a.lake_cinematic:
                z.write(lake_dust,'assets/env/p63/lake_sun_dust.filamat')
                z.write(shaft_post,'assets/env/p63/uds_light_shafts_composite_mobile.filamat')
                for n in ('analytic_sky_mobile.filamat','uds_sun_lens_flare_mobile.filamat'):
                    p=target/n
                    if sha(p)!=report['compiled_lake_'+n+'_sha256']:
                        raise RuntimeError('LAKE_CELESTIAL_MATERIAL_DRIFT:'+n)
                    z.write(p,'assets/env/p63/'+n)
            if a.map_lake_assets:
                manifest=json.loads((a.map_lake_assets/'PROVENANCE.json').read_text())
                expected={'speedboat.glb','spruce.glb','pine.glb','landing.glb','bed_diff.jpg','bed_nor_gl.jpg','bed_rough.jpg'}
                if a.lake_cinematic:
                    expected.update({'birch.glb','beech.glb','alder.glb','grass.glb','lupine.glb','stone.glb',
                        'hazel.glb','lantern.glb',
                        'grass_diff.jpg','grass_nor_gl.jpg','gravel_diff.jpg','gravel_nor_gl.jpg'})
                expected_schema='solum.preview-map-lake/v2' if a.lake_cinematic else 'solum.preview-map-lake/v1'
                if (manifest.get('schema')!=expected_schema or manifest.get('zone')!='lake_wake'
                    or manifest.get('layout_sha256')!='692276f078cc9066927e877bf5ac8222bafa6aed0cfd94091794a27baff4c882'
                    or set(manifest['assets'])!=expected):
                    raise RuntimeError('MAP_LAKE_ASSET_SET_INVALID')
                if a.lake_cinematic and {name for name,item in manifest['assets'].items() if item.get('canopy_mips')}!={
                        'spruce.glb','pine.glb','birch.glb','beech.glb','alder.glb','hazel.glb'}:
                    raise RuntimeError('LAKE_CANOPY_AUTHORED_MIPS_REQUIRED: PREPARE_WITH_PRESERVE_CANOPY_MIPS')
                for name in sorted(expected):
                    f=a.map_lake_assets/name;item=manifest['assets'][name]
                    if f.stat().st_size!=item['bytes'] or not 0<item['bytes']<=4*1024**2 or sha(f)!=item['sha256']:
                        raise RuntimeError('MAP_LAKE_ASSET_SHA:'+name)
                    z.write(f,'assets/env/p63/map_lake/'+name)
                report['map_lake_provenance']=manifest
            elif a.terrace_assets:
                manifest=json.loads((a.terrace_assets/'PROVENANCE.json').read_text())
                expected={'terrace.glb','ring0.glb','ring1.glb','chair.glb',
                          'pool_diff.jpg','pool_nor_gl.jpg','pool_rough.jpg'}
                if (manifest.get('schema')!='solum.terrace_review_assets/v1'
                    or manifest.get('no_polyhaven') is not True or set(manifest['assets'])!=expected):
                    raise RuntimeError('TERRACE_PROVENANCE_SET_INVALID')
                for name in sorted(expected):
                    f=a.terrace_assets/name;item=manifest['assets'][name]
                    if f.stat().st_size!=item['bytes'] or not 0<item['bytes']<=8*1024**2 or sha(f)!=item['sha256']:
                        raise RuntimeError('TERRACE_ASSET_IDENTITY_MISMATCH:'+name)
                    z.write(f,'assets/env/p63/terrace/'+name)
                report['terrace_asset_provenance']=manifest
            elif a.ocean:
                provenance=json.loads((OUT/'beach_resources/PROVENANCE.json').read_text())
                for resource in provenance['files']:
                    f=OUT/'beach_resources'/resource['path']
                    if sha(f)!=resource['sha256']:raise RuntimeError('BEACH_RESOURCE_SHA_MISMATCH')
                    z.write(f,'assets/env/p63/beach/'+f.name)
                report['beach_resources']=provenance
                ibl=json.loads((OUT/'beach_resources/IBL_PROVENANCE.json').read_text())
                f=OUT/'beach_resources'/ibl['path']
                if sha(f)!=ibl['sha256']:raise RuntimeError('OCEAN_IBL_SHA_MISMATCH')
                z.write(f,'assets/env/p63/beach/ocean_ibl.hdr');report['ibl_resource']=ibl
        libs=target/'libs';libs.mkdir()
        base=ROOT/'_work/matter_foundation_20261106/candidate_device/libs'
        for f in base.glob('*.so'):
            if f.name!='libsolum_jolt_physics.so':(libs/f.name).symlink_to(f)
        for name,src in [('libsolum_jolt_physics.so',native_binary),('libsolum_matter.so',old/'libsolum_matter.so')]:
            dest=libs/name
            if dest.is_symlink():dest.unlink()
            dest.symlink_to(src)
        apk=Path('/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_PROJECTS_20261118.apk')
        env=dict(os.environ,CLASSPATH=os.pathsep.join(map(str,(overlay,old/'lab_overlay.zip',apk))),LD_LIBRARY_PATH=str(libs)+':/system/lib64:/vendor/lib64')
        report['artifacts_sha256']={str(f):sha(f) for f in (apk,overlay,old/'lab_overlay.zip',assets,water_material,native_binary,OUT/'capillary_normal.png')};save()
        if a.terrace_assets and shutil.disk_usage(OUT).free<1024**3+36*1024**2:
            raise RuntimeError('TERRACE_DISK_PREFLIGHT_VIDEO_AND_DELIVERY_RESERVE')
        if a.lake_cinematic and shutil.disk_usage(OUT).free<1024**3+(38 if a.lake_quick else 156 if a.height==720 else 92)*1024**2:
            raise RuntimeError('LAKE_DISK_PREFLIGHT_VIDEO_AND_DELIVERY_RESERVE')
        run('native_surface_controls',['/system/bin/app_process','-Xmx96m','/system/bin','com.solum.engine.physics.SurfaceDeviceCheck'],env)
        if a.lake_cinematic:
            run('lake_motion_check',['/system/bin/app_process','-Xmx64m','/system/bin','com.solum.engine.vfx.LakeMotionDeviceCheck'],env,timeout=20)
        scenery='MAP_LAKE_REEL_V2' if a.lake_cinematic else 'MAP_LAKE_REEL_V1' if a.map_lake_assets else 'PENTHOUSE_TERRACE' if a.terrace_assets else 'SOURCE_SCENERY'
        sun_fx_mode='UDS_SUN_FX' if a.sunset_sunfx else 'SOURCE_SUN_FX'
        run('native_reel',['/system/bin/app_process','-Xmx160m' if a.ocean else '-Xmx128m','/system/bin','com.solum.engine.vfx.SurfacePreview',apk,assets,target,str(a.frames),'NO_BODIES_REFERENCE' if a.no_bodies else 'DRY_REFERENCE' if a.dry_reference else 'SOURCE' if a.source else 'TEST','SSR_PROBE' if a.ssr_probe else 'IBL_BASELINE','OCEAN' if a.ocean else 'BOUNDED_LAB',str(a.height),'MOVING_CAMERA' if a.moving_camera else 'STATIC_CAMERA','SPECTRAL_MICRO' if a.spectral_micro else 'SOURCE_STATIC_NORMAL','CURRENT_SKY_RAW' if a.sky_snapshot_raw else 'CURRENT_SKY_SNAPSHOT' if a.sky_snapshot else 'SOURCE_STATIC_HDRI','ENVIRONMENT_AERIAL' if a.environment_aerial else 'SOURCE_NO_AERIAL','NO_WATER_SHADOWS' if a.no_water_shadows else 'SOURCE_WATER_SHADOWS','NO_TAA' if a.no_taa else 'SOURCE_TAA','BED_SOURCE' if a.bed_source else 'NO_BED_SOURCE','OPEN_OCEAN_SHELF' if a.open_ocean_shelf else 'BASELINE_BED',report['camera_profile'],'NO_CLOUD_HISTORY' if a.no_cloud_history else 'SOURCE_CLOUD_HISTORY','SHORE_SURF' if a.shore_surf else 'SHORE_RUNUP' if a.shore_runup else 'SOURCE_SHORE','UDS_SUNSET' if a.uds_sunset else 'SOURCE_UDS_TIME','SUNSET_REVIEW' if a.sunset_review else 'SOURCE_SHORE_REVIEW',sun_fx_mode,scenery, *(['LAKE_REVIEW_WINDOWS'] if a.lake_quick else [])],env,timeout=180)
        native_reel_lines=(target/'native_reel.log').read_text().splitlines()
        if a.sunset_review:
            cloud_lines=[s for s in native_reel_lines if s.startswith('WATER_REVIEW_CLOUD_GRID ')]
            if cloud_lines!=['WATER_REVIEW_CLOUD_GRID TRACE=360x203 RESOLVE=720x405 CAMERA=960x540 HISTORY=OFF']:
                raise RuntimeError('SUNSET_REVIEW_CLOUD_GRID_UNVERIFIED')
            report['sunset_review_cloud_actual']=cloud_lines[0]
            exposures=[s for s in native_reel_lines if s.startswith('WATER_VIEW_EXPOSURE=')]
            if len(exposures)!=1 or not exposures[0].endswith(' SHORE_REVIEW=true'):
                raise RuntimeError('SUNSET_REVIEW_EXPOSURE_UNVERIFIED')
            report['sunset_review_exposure_actual']=exposures[0]
        if a.sunset_sunfx:
            cloud_pin=report['cloud_reconstruct_override']['sha256']
            if f'WATER_UDS_RESOLVE_ASSET=env/p63/cloud_temporal_resolve_mobile.filamat SHA256={cloud_pin}' not in native_reel_lines:
                raise RuntimeError('SUNFX_CLOUD_SPATIAL_MATERIAL_NOT_BOUND')
            iso_lines=[s for s in native_reel_lines if s.startswith('WATER_REVIEW_CAMERA_ISO=')]
            flare_lines=[s for s in native_reel_lines if s.startswith('WATER_SUN_FX_RENDERED=')]
            if len(iso_lines)!=1 or len(flare_lines)!=1:
                raise RuntimeError('WATER_UDS_SUN_FX_EXECUTION_UNVERIFIED')
            rendered=int(flare_lines[0].split()[0].split('=')[1])
            if not 0<=rendered<=a.frames:
                raise RuntimeError('WATER_UDS_SUN_FX_COUNT_INVALID')
            iso=dict(token.split('=',1) for token in iso_lines[0].split())
            if not math.isclose(float(iso['WATER_REVIEW_CAMERA_ISO']),float(iso['SOURCE_ISO'])*.48,rel_tol=.02):
                raise RuntimeError('WATER_REVIEW_PHYSICAL_ISO_NOT_APPLIED')
            report['sunset_review_physical_iso']=iso_lines[0]
            report['sunset_sunfx_actual']=flare_lines[0]
        if a.park_pond:
            grid=[s for s in native_reel_lines if s.startswith('WATER_REVIEW_CLOUD_GRID ')]
            if len(grid)!=1 or 'HISTORY=OFF' not in grid[0]:
                raise RuntimeError('POND_CURRENT_CLOUD_GRID_UNVERIFIED')
            if not any(s.startswith('WATER_UDS_RESOLVE_ASSET=') and s.endswith('SHA256='+sha(a.cloud_resolve))
                       for s in native_reel_lines):
                raise RuntimeError('POND_CLOUD_PACKAGE_NOT_BOUND')
            iso_lines=[s for s in native_reel_lines if s.startswith('WATER_POND_CAMERA_ISO=')]
            if len(iso_lines)!=1:
                raise RuntimeError('POND_CAMERA_ISO_UNVERIFIED')
            iso=dict(token.split('=',1) for token in iso_lines[0].split())
            if not math.isclose(float(iso['WATER_POND_CAMERA_ISO']),float(iso['SOURCE_ISO'])*(.69 if a.lake_cinematic else .73),rel_tol=.02):
                raise RuntimeError('POND_CAMERA_ISO_NOT_APPLIED')
            report['pond_cloud_grid']=grid[0]
            report['pond_physical_iso']=iso_lines[0]
        if a.ocean:
            sky_lines=[s for s in native_reel_lines if s.startswith('WATER_UDS_ACTIVE ')]
            if len(sky_lines)!=1:
                raise RuntimeError('WATER_UDS_CLOCK_UNVERIFIED')
            fields=dict(token.split('=',1) for token in sky_lines[0].split() if '=' in token)
            clock=float(fields['CLOCK']);dusk=float(fields['DUSK']);elevation=float(fields['SUN_ELEVATION'])
            if abs(clock-(dusk-35 if a.uds_sunset else dusk-38 if a.lake_cinematic else 1515 if a.map_lake_assets else 1000))>.01 or ((a.uds_sunset or a.lake_cinematic) and not 0<elevation<=(.10 if a.lake_cinematic else .20)):
                raise RuntimeError('WATER_UDS_SUNSET_GEOMETRY_MISMATCH')
            report['uds_runtime_state']=sky_lines[0]
        runup_widths=[float(s.split('=',1)[1]) for s in native_reel_lines
                      if s.startswith('WATER_SHORE_RUNUP_WIDTH_METRES=')]
        if len(runup_widths)!=1 or not 0<=runup_widths[0]<=2 or bool(runup_widths[0])!=a.shore_runup:
            raise RuntimeError('SHORE_RUNUP_BINDING_MISMATCH')
        report['shore_runup_blend_width_m']=runup_widths[0]
        shore_surf_log=[s for s in native_reel_lines if s.startswith('WATER_SHORE_SURF=')]
        if shore_surf_log!=['WATER_SHORE_SURF='+str(a.shore_surf).lower()]:
            raise RuntimeError('SHORE_SURF_BINDING_MISMATCH')
        movie=target/'reel.mp4';run('decode',['ffmpeg','-v','error','-xerror','-threads','1','-i',movie,'-f','null','-'])
        metadata=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_entries','stream=nb_read_frames,width,height,avg_frame_rate,duration','-of','json',str(movie)]))['streams'][0]
        if int(metadata['nb_read_frames'])!=a.frames:raise RuntimeError('REEL_FRAME_COUNT_MISMATCH')
        if [int(metadata['width']),int(metadata['height'])]!=report['requested_resolution']:raise RuntimeError('REEL_RESOLUTION_MISMATCH')
        if a.map_lake_assets:
            if abs(float(metadata['duration'])-a.frames/30)>1e-3 or metadata['avg_frame_rate']!='30/1':
                raise RuntimeError('MAP_LAKE_REEL_CLOCK_MISMATCH')
            marker=f'WATER_MAP_LAKE_REEL backend=VULKAN geometry=MAP_LAKE_V{2 if a.lake_cinematic else 1} frames={a.frames} ssr_requested=true'
            proof=[s for s in native_reel_lines if s.startswith(marker)]
            population='TREE_SPECIES=5 BOAT=JOLT_DYNAMICS' if a.lake_cinematic else 'TREE_COUNT=78'
            if len(proof)!=1 or not any(f'WATER_MAP_DRESSING ZONE=lake_wake {population}' in s for s in native_reel_lines):
                raise RuntimeError('MAP_LAKE_GEOMETRY_AND_VULKAN_NOT_VERIFIED')
            report['map_lake_render_proof']=proof[0]
            if a.lake_cinematic:
                for owner in ('WATER_GROUND_LAYERS','WATER_DREAM_SUN_APPLIED','WATER_DREAM_DIFFUSE_APPLIED',
                        'WATER_DREAM_FOG_APPLIED','WATER_MAP_UDS_FX','WATER_LAKE_POST','WATER_MAP_WIND',
                        'WATER_LAKE_FOLIAGE_AA','WATER_LAKE_BED_EDGE','WATER_LAKE_SHORE_ART',
                        'WATER_LAKE_WIND_COUPLING','WATER_LAKE_SUN_DUST','WATER_SKY_SNAPSHOT','WATER_LAKE_PLANAR_REFLECTION'):
                    matches=[s for s in native_reel_lines if s.startswith(owner+' ')]
                    if len(matches)!=1:raise RuntimeError('MAP_LAKE_OWNER_UNVERIFIED:'+owner)
                    report[owner.lower()]=matches[0]
                if ('SOLAR_DISC_BAKED=false MAIN_SKY_RESTORED=true' not in report['water_sky_snapshot']
                        or not any(s.startswith('WATER_BED_COLOUR_SOURCE=') and s.endswith('DIRECT_SUN=false')
                                   for s in native_reel_lines)):
                    raise RuntimeError('LAKE_INDIRECT_SUN_SEPARATION_UNVERIFIED')
                if 'SPOT_LIGHTS=8' not in report['water_lake_shore_art'] or 'EMISSIVE=DONOR_GLASS_MASK' not in report['water_lake_shore_art']:
                    raise RuntimeError('LAKE_SPOT_AND_EMISSIVE_UNVERIFIED')
                reflection=dict(word.split('=',1) for word in report['water_lake_planar_reflection'].split()[1:])
                if (int(reflection['FRAMES'])!=a.frames or int(reflection['HEIGHT'])!=a.height//2 or
                        int(reflection['WIDTH'])!=a.height*16//9//2):
                    raise RuntimeError('LAKE_CURRENT_PLANAR_COVERAGE_UNVERIFIED')
                sunfx=dict(word.split('=',1) for word in report['water_map_uds_fx'].split() if '=' in word)
                if (sunfx.get('SHAFT_COMPOSITE')!='AFTER_MAIN_EXCLUDED_FROM_SSR_HISTORY' or
                        not 0<int(sunfx['SHAFT_OVERLAY_FRAMES'])==int(sunfx['LIGHT_SHAFT_FRAMES'])<=a.frames):
                    raise RuntimeError('LAKE_UDS_SHAFT_POST_MAIN_NOT_VERIFIED')
                boat=[dict(token.split('=',1) for token in s.split()[1:])
                    for s in native_reel_lines if s.startswith('WATER_MAP_BOAT ')]
                moments=[0,150,299] if a.lake_quick else [*range(0,300,30),299]
                if [int(s['frame']) for s in boat]!=moments or not all(float(s['submerged'])>0 for s in boat):
                    raise RuntimeError('MAP_LAKE_BOAT_SUBMERSION_TRACE_INVALID')
                heights=[float(s['y']) for s in boat]
                normals=[(float(s['vx']),float(s['vz'])) for s in boat]
                if max(heights)-min(heights)<.002 or max(math.dist(normals[0],n) for n in normals)<.001:
                    raise RuntimeError('MAP_LAKE_BOAT_SWAY_NOT_OBSERVED')
                report['boat_dynamics']='JOLT_COMMITTED_FLOATING_HEAVE_AND_TILT'
                report['boat_pose_samples']=boat
        if a.terrace_assets:
            if abs(float(metadata['duration'])-10)>1e-3 or metadata['avg_frame_rate']!='30/1':
                raise RuntimeError('TERRACE_REEL_CLOCK_MISMATCH')
            if 'TERRACE_PAN=CLOSE_TO_WIDE capture_fps=30 physics_hz=60' not in native_reel_lines:
                raise RuntimeError('TERRACE_CLOSE_TO_WIDE_CAMERA_UNVERIFIED')
            samples=[dict(kv.split('=',1) for kv in s.split()[1:])
                     for s in native_reel_lines if s.startswith('TERRACE_FLOAT ')]
            if [(int(s['frame']),int(s['slot'])) for s in samples]!=[(f,i) for f in (0,150,299) for i in (0,1)]:
                raise RuntimeError('TERRACE_FLOAT_TRACE_MISSING')
            for i in (0,1):
                first=next(s for s in samples if s['frame']=='0' and int(s['slot'])==i)
                last=next(s for s in samples if s['frame']=='299' and int(s['slot'])==i)
                if (float(last['displaced_m3'])<=0 or not 3.10<float(last['world_y'])<3.60
                    or abs(float(last['world_y'])-float(first['world_y']))<.01):
                    raise RuntimeError('TERRACE_FLOAT_SETTLING_UNVERIFIED:'+str(i))
            report['terrace_native_float_trace']=samples
        sweep_csv=target/'defect_sweep.csv'
        if a.defect_sweep:
            report['defect_sweep']=validate_sweep(sweep_csv,a.frames)
            if any(not (target/f'frame_{i}.png').is_file() for i in SWEEP_MARKS if i<a.frames):
                raise RuntimeError('DEFECT_SWEEP_EVIDENCE_PNG_MISSING')
            report['defect_sweep']['pose_sha256']=sha(sweep_csv)
        for path,pin in {**report['source_sha256'],**report['render_source_sha256']}.items():
            if sha(Path(path))!=pin:raise RuntimeError('CAPTURE_SOURCE_DRIFT:'+path)
        # Owner explicitly wants ALL new successful tests in Download for
        # feedback. This is NOT permission to call them accepted or send to TG.
        delivery=Path('/storage/emulated/0/Download/SOLUM_WATER_20261119')/a.suffix
        outputs=[movie,*target.glob('frame_*.png'),*([sweep_csv] if a.defect_sweep else [])]
        if shutil.disk_usage(delivery.parent).free<1024**3+sum(f.stat().st_size for f in outputs)+1024**2:
            raise RuntimeError('DELIVERY_DISK_RESERVE_WOULD_BE_EXCEEDED_LOCAL_EVIDENCE_RETAINED')
        delivery.mkdir(exist_ok=False)
        for f in outputs:shutil.copyfile(f,delivery/f.name)
        report.update(status='VULKAN_JOLT_REEL_READY_NOT_VISUAL_ACCEPTED',video=metadata,video_sha256=sha(movie),delivery=str(delivery),delivery_policy='OWNER_REQUESTED_TESTS_DOWNLOAD_NOT_AUTOMATIC_TELEGRAM',limits='Native model2/shared bed;known-bottom bounded Newton refraction with visibility/residual rejection;objects retain screen-depth approximation,not exact intersection;'+('setup-only current UDS sky GGX IBL,not dynamic scene reflections;' if a.sky_snapshot else 'diagnostic raw UDS cube,not GGX;' if a.sky_snapshot_raw else 'static photo IBL,not current UDS capture;')+'phase-aged foam,not persistent wake/breaking surf;visual shore not terrain collider;cloud startup/blocks and underwater transport not accepted')
        save();shutil.copyfile(target/'receipt.json',delivery/'receipt.json')
        print(report['status'])
    except Exception as e:
        last=target/'last_action.txt'
        report.update(status='INCOMPLETE',OWNER='WATER_TARGET',REASON_CODE=str(e),INPUT_STATE=last.read_text().strip() if last.exists() else report.get('stage','preflight'),EXPECTED='native_controls_and_water_capture',ACTUAL='failed',ACTION_TAKEN='KEEP_PRIOR_SOURCE_EVIDENCE');save();raise
if __name__=='__main__':main()
