"""Run existing C++ owner tests unchanged; not ordinary GPU/renderer proof."""
import json
import shlex
import shutil
import subprocess
import unittest
from pathlib import Path
import vfx_core_analyze_111 as analysis

ROOT=analysis.core.ROOT
SOURCE=ROOT/'apps/engine/src/main/cpp/vfx'
TARGET=ROOT/'_work/vfx_core111_native_geometry'
EVIDENCE_INPUTS=set()


class NativeGeometryTests(unittest.TestCase):
    def check_owner(self,source):
        TARGET.mkdir(exist_ok=True)
        stem=source.stem;binary=TARGET/stem;receipt=TARGET/(stem+'.json');deps=TARGET/(stem+'.d')
        compiler='/data/data/com.termux/files/usr/bin/clang++'
        flags=['-std=c++17','-O0','-g0','-I'+str(SOURCE),
            '-I'+str(ROOT/'_work/filament_v1714_patchcheck/libs/math/include'),
            '-I'+str(ROOT/'_work/filament_v1714_patchcheck/third_party/libassimp/contrib/rapidjson/include')]
        version=subprocess.run([compiler,'--version'],capture_output=True,text=True,check=True,timeout=3).stdout.splitlines()[0]
        stamp=json.loads(receipt.read_bytes())if receipt.exists()else{}
        current=(binary.exists()and stamp.get('compiler')==version and stamp.get('flags')==flags
            and stamp.get('binary_sha256')==analysis.sha(binary)
            and bool(stamp.get('input_pins'))
            and all(analysis.sha(p)==pin for p,pin in stamp['input_pins'].items()))
        if not current:
            built=subprocess.run([compiler,*flags,'-MMD','-MF',str(deps),str(source),'-o',str(binary)],
                capture_output=True,text=True,timeout=25)
            self.assertEqual(built.returncode,0,built.stderr[-4000:])
            analysis.HASHES.pop(binary.resolve(),None)
            dependency_paths=shlex.split(deps.read_text().replace('\\\n',' ').split(':',1)[1])
            stamp=dict(compiler=version,flags=flags,binary_sha256=analysis.sha(binary),
                input_pins={str(Path(p).resolve()):analysis.sha(p)for p in dependency_paths},
                scope='Existing assertions enabled;native owner CPU test;not ordinary GPU rendering')
            analysis.write(receipt,json.dumps(stamp,indent=2)+'\n')
        executed=subprocess.run([str(binary)],capture_output=True,text=True,timeout=3)
        EVIDENCE_INPUTS.update(map(Path,stamp['input_pins']))
        EVIDENCE_INPUTS.update((receipt,binary))
        self.assertEqual(executed.returncode,0,(executed.stdout+executed.stderr)[-4000:])

    def java_probe(self,source,classname,library=None):
        target=ROOT/'_work/vfx_core111_java_profiles_02'
        stamp=json.loads((target/'compile_receipt.json').read_bytes());jar=target/'classes.jar'
        self.assertEqual(analysis.sha(jar),stamp['artifact_sha256'])
        for path,pin in stamp['inputs_sha256'].items():self.assertEqual(analysis.sha(path),pin,path)
        classes=TARGET/'java';classes.mkdir(parents=True,exist_ok=True)
        filament=ROOT/'_work/device_twin_java_prereq/filament/classes.jar'
        cp=str(jar)+':'+str(filament)
        compiled=subprocess.run(['javac','-J-Xmx96m','-sourcepath','','-cp',cp,'-d',str(classes),str(source)],
            capture_output=True,text=True,timeout=15)
        self.assertEqual(compiled.returncode,0,compiled.stderr[-4000:])
        command=['java','-Xmx96m','-cp',str(classes)+':'+cp]
        if library:command+=['-Djava.library.path='+str(library)]
        executed=subprocess.run([*command,classname],capture_output=True,text=True,timeout=5)
        EVIDENCE_INPUTS.update((source,jar,filament,target/'compile_receipt.json'))
        EVIDENCE_INPUTS.update(map(Path,stamp['inputs_sha256']))
        self.assertEqual(executed.returncode,0,(executed.stdout+executed.stderr)[-4000:])

    def test_camera_facing(self):self.check_owner(SOURCE/'SolumVfxMeshFacingTest.cpp')
    def test_ribbon_path_uv_order_tessellation(self):self.check_owner(SOURCE/'SolumVfxRibbonPathTest.cpp')
    def test_surface_frames_particles_and_transitions(self):self.check_owner(SOURCE/'SolumVfxSurfaceFramesTest.cpp')
    def test_particle_camera_views_and_world_centres(self):self.check_owner(SOURCE/'SolumVfxConstructionViewTest.cpp')
    def test_particle_spin_seek_and_arbitrary_plane(self):self.check_owner(SOURCE/'SolumVfxConstructionSpinTest.cpp')
    def test_resource_arena_storage_and_identity(self):self.check_owner(ROOT/'tools/native/SolumVfxResourceDataTest.cpp')
    def test_connected_ribbon_topology(self):
        self.java_probe(ROOT/'tools/device_reality_lab/probes/SolumVfxConnectedRibbonTopologyTest.java',
            'SolumVfxConnectedRibbonTopologyTest')
    def test_current_java_to_existing_native_ribbon(self):
        from test_vfx_programme import verify_cold_jni_dependencies
        library=analysis.core.LAB/'target_integration/construction_instance_jni_02'
        stamp=json.loads((library/'build_receipt.json').read_bytes())
        self.assertEqual(analysis.sha(library/'libsolum-vfx-facing.so'),stamp['library_sha256'])
        verify_cold_jni_dependencies(stamp)
        EVIDENCE_INPUTS.update((library/'libsolum-vfx-facing.so',library/'build_receipt.json'))
        # Android's native namespace cannot dlopen the relay's /root path.
        # Copy identical verified bytes into this test's executable work path;
        # do not rebuild JNI or change engine loading to satisfy a host test.
        local=TARGET/'jni';local.mkdir(exist_ok=True)
        original=library/'libsolum-vfx-facing.so';shared=local/original.name
        if not shared.exists()or analysis.sha(shared)!=stamp['library_sha256']:
            shutil.copyfile(original,shared);analysis.HASHES.pop(shared.resolve(),None)
        self.assertEqual(analysis.sha(shared),stamp['library_sha256'])
        EVIDENCE_INPUTS.add(shared)
        self.java_probe(ROOT/'tools/device_reality_lab/probes/SolumVfxMeshFacingNativeProof.java',
            'com.solum.engine.vfx.SolumVfxMeshFacingNativeProof',local)
