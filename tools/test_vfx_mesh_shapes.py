import math
import struct
import unittest
import subprocess
import tempfile
from pathlib import Path
try:
    from .vfx_mesh_shapes import arc_ribbon
except ImportError:
    from vfx_mesh_shapes import arc_ribbon


class MeshShapeTests(unittest.TestCase):
    def test_shape_cli_keeps_legacy_bytes_and_rejects_irrelevant_inputs(self):
        tool=Path(__file__).with_name('vfx_mesh_shapes.py')
        with tempfile.TemporaryDirectory() as temporary:
            target=Path(temporary)/'shape.svxm'
            result=subprocess.run(['python',str(tool),str(target)],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(target.read_bytes(),arc_ribbon()[0])
            rejected=Path(temporary)/'bad.svxm'
            for args in (['--shape','shell','--width','.5'],['--height','2'],['--shape','shell','--pitch','0']):
                result=subprocess.run(['python',str(tool),str(rejected),*args],capture_output=True,text=True,timeout=10)
                self.assertNotEqual(result.returncode,0);self.assertFalse(rejected.exists())

    def test_revolved_profile_spatial_topology_uv_seam_and_normals(self):
        from vfx_mesh_shapes import revolved_shell
        blob,receipt=revolved_shell(radius=1.2,height=2,segments=32,axial_segments=8,
            profile=[[0,.3],[.4,.55],[1,1]],twist=.9)
        self.assertEqual(blob,revolved_shell(radius=1.2,height=2,segments=32,axial_segments=8,
            profile=[[0,.3],[.4,.55],[1,1]],twist=.9)[0])
        version,nv,ni,stride=struct.unpack_from('<4I',blob,8)
        self.assertEqual((version,stride),(2,8))
        values=struct.unpack_from('<'+str(nv*8)+'f',blob,24)
        rows=[values[i:i+8] for i in range(0,len(values),8)]
        for start in range(0,nv,33):
            self.assertEqual(rows[start][:3],rows[start+32][:3])
            self.assertEqual(rows[start][3],0);self.assertEqual(rows[start+32][3],1)
        for row in rows:
            self.assertTrue(all(math.isfinite(v) for v in row))
            self.assertAlmostEqual(sum(v*v for v in row[5:]),1,places=5)
            self.assertTrue(0<=row[3]<=1 and 0<=row[4]<=1)
        ids=struct.unpack_from('<'+str(ni)+'H',blob,24+nv*32)
        for i in range(0,ni,3):
            a,b,c=[rows[ids[i+j]] for j in range(3)]
            u=[b[j]-a[j] for j in range(3)];v=[c[j]-a[j] for j in range(3)]
            cross=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
            self.assertGreater(sum(cross[j]*a[5+j] for j in range(3)),0)
        self.assertTrue(any(abs(r[4]-.4)<1e-6 for r in rows),'profile breakpoint must not be skipped')
        self.assertEqual(receipt['shape'],'REVOLVED_SHELL')

    def test_revolved_poles_skip_only_zero_area_faces_and_bad_profiles_reject(self):
        from vfx_mesh_shapes import revolved_shell
        blob,receipt=revolved_shell(segments=8,axial_segments=2,profile=[[0,0],[.5,1],[1,0]])
        self.assertEqual(receipt['indices'],48)
        self.assertEqual(len(blob),24+receipt['vertices']*32+receipt['indices']*2)
        for kwargs in (dict(height=0),dict(radius=True),dict(segments=True),dict(axial_segments=0),
                       dict(profile=[[0,0],[1,0]]),dict(profile=[[0,1],[.5,1],[.5,2],[1,1]]),
                       dict(profile=[[.1,1],[1,2]]),dict(twist=float('nan')),
                       dict(profile=[[0,1],[1e-310,2],[1,2]]),dict(twist=2*math.pi,axial_segments=1),
                       dict(profile=[[0,1],[1,5]]),dict(segments=128,axial_segments=64,
                       profile=[[0,1],[.123,1],[1,1]])):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):revolved_shell(**kwargs)

    def test_spatial_geometry_uv_normals_indices_and_determinism(self):
        blob,receipt=arc_ribbon();self.assertEqual(arc_ribbon()[0],blob)
        version,nv,ni,stride=struct.unpack_from('<4I',blob,8)
        self.assertEqual((version,stride),(2,8));self.assertEqual((nv,ni),(98,288))
        values=struct.unpack_from('<'+str(nv*8)+'f',blob,24)
        rows=[values[i:i+8] for i in range(0,len(values),8)]
        for row in rows:
            self.assertTrue(all(math.isfinite(v) for v in row));self.assertAlmostEqual(sum(v*v for v in row[5:]),1,places=5)
            self.assertTrue(0<=row[3]<=1 and 0<=row[4]<=1)
        self.assertGreater(max(r[1] for r in rows)-min(r[1] for r in rows),.2)
        self.assertGreater(max(r[2] for r in rows)-min(r[2] for r in rows),.5)
        ids=struct.unpack_from('<'+str(ni)+'H',blob,24+nv*32);self.assertLess(max(ids),nv)
        # Winding agrees with authored normals; no degenerate triangles.
        for i in range(0,len(ids),3):
            a,b,c=[rows[ids[i+j]] for j in range(3)]
            u=[b[j]-a[j] for j in range(3)];v=[c[j]-a[j] for j in range(3)]
            cross=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
            self.assertGreater(sum(cross[j]*a[5+j] for j in range(3)),0)
        self.assertEqual(receipt['runtime_status'],'PREPARED_NOT_EXECUTED')

    def test_invalid_geometry_rejects(self):
        for values in (dict(radius=float('nan')),dict(width=2),dict(segments=129),dict(sweep=0),dict(segments=True),dict(pitch=7),dict(pitch=float('nan'))):
            with self.assertRaises(ValueError):arc_ribbon(**values)

    def test_baked_pitch_preserves_uv_winding_and_rigid_geometry(self):
        base,_=arc_ribbon();rotated,receipt=arc_ribbon(pitch=math.pi/2)
        count=receipt['vertices']
        a=struct.unpack_from('<'+str(count*8)+'f',base,24)
        b=struct.unpack_from('<'+str(count*8)+'f',rotated,24)
        for i in range(0,len(a),8):
            self.assertAlmostEqual(b[i],a[i],places=6)
            self.assertAlmostEqual(b[i+1],-a[i+2],places=6)
            self.assertAlmostEqual(b[i+2],a[i+1],places=6)
            self.assertEqual(b[i+3:i+5],a[i+3:i+5])
            self.assertAlmostEqual(b[i+5],a[i+5],places=6)
            self.assertAlmostEqual(b[i+6],-a[i+7],places=6)
            self.assertAlmostEqual(b[i+7],a[i+6],places=6)
        self.assertEqual(base[24+count*32:],rotated[24+count*32:])

    def test_width_curve_tips_no_degenerate_triangles_or_uv_change(self):
        profile=[[0,0],[.5,1],[1,0]]
        blob,receipt=arc_ribbon(width_profile=profile,pitch=1.15)
        count=receipt['vertices'];ni=receipt['indices']
        self.assertEqual((count,ni),(98,282))
        values=struct.unpack_from('<'+str(count*8)+'f',blob,24)
        rows=[values[i:i+8] for i in range(0,len(values),8)]
        for step in range(49):
            a,b=rows[2*step:2*step+2];t=step/48
            expected=.25*(2*t if t<=.5 else 2-2*t)
            self.assertAlmostEqual(math.dist(a[:3],b[:3]),expected,places=6)
            self.assertAlmostEqual(a[3],t,places=6)
            self.assertEqual((a[4],b[4]),(0,1))
        ids=struct.unpack_from('<'+str(ni)+'H',blob,24+count*32)
        for i in range(0,ni,3):
            a,b,c=[rows[ids[i+j]] for j in range(3)]
            u=[b[j]-a[j] for j in range(3)];v=[c[j]-a[j] for j in range(3)]
            cross=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
            self.assertGreater(sum(x*x for x in cross),1e-20)
            self.assertGreater(sum(cross[j]*a[5+j] for j in range(3)),0)
        profile[1][1]=0
        self.assertEqual(receipt['parameters']['width_profile'][1],(.5,1))

    def test_width_curve_validation_and_legacy_bytes(self):
        self.assertEqual(arc_ribbon()[0],arc_ribbon(width_profile=[[0,1],[1,1]])[0])
        invalid=([],[[0,0],[1,0]],[[.1,1],[1,1]],[[0,1],[.5,1],[.5,2],[1,1]],
                 [[0,1],[1,4]],[[0,True],[1,1]],[[0,1],[1,float('nan')]],[[0,1],[1]],
                 [[0,1],[2,1]])
        for profile in invalid:
            with self.subTest(profile=profile):
                with self.assertRaises(ValueError):arc_ribbon(width_profile=profile)
        with self.assertRaisesRegex(ValueError,'UNRESOLVED_AT_SEGMENT_RESOLUTION'):
            arc_ribbon(segments=2,width_profile=[[0,0],[.1,1],[.2,0],[1,0]])
        with self.assertRaisesRegex(ValueError,'FLOAT32_COLLAPSE'):
            arc_ribbon(radius=100,width=.001,width_profile=[[0,1e-10],[1,1e-10]])
