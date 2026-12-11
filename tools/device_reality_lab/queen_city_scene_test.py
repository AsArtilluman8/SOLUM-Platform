import unittest
import numpy as np
from queen_city_scene import box_faces,entry_anchor
import queen_city_scene as city
from pathlib import Path


class CityGeometryTests(unittest.TestCase):
    def test_reverse_facade_corner_returns_bridge_both_junctions(self):
        volumes=city.street_closure(-34.)
        for side,x in [('RIGHT',3.5),('LEFT',-11.5)]:
            _,center,size=next(v for v in volumes if v[0]=='REVERSE_'+side+'_CORNER_RETURN')
            low=np.array(center)-np.array(size)/2;high=np.array(center)+np.array(size)/2
            self.assertLessEqual(low[0],x);self.assertGreaterEqual(high[0],x)
            self.assertLess(low[2],10.);self.assertGreater(high[2],10.2)
            self.assertEqual(low[1],0.);self.assertEqual(high[1],12.)
    def test_qa_batch_has_four_unique_views_with_two_samples_each(self):
        camera=city.qa_cameras(-34)
        self.assertEqual(len(camera['keys']),9)
        self.assertEqual(len(camera['diagnostic_views']),4)
        self.assertEqual(len(set(tuple(k[1:]) for k in camera['keys'])),4)
        np.testing.assert_allclose([k[0] for k in camera['keys']],np.arange(9)/60)

    def test_cold_fixture_initializes_bind_skin_even_without_animation(self):
        source=Path(__file__).with_name('probes').joinpath('SolumVfxReviewGltfFixture.java').read_text()
        constructor=source.split('    void sample(float time)')[0]
        # Structural ordering guard only; native before/after frame is the
        # independent check for visible effect, not this host assertion.
        marker='asset.getInstance().getAnimator().updateBoneMatrices();'
        self.assertIn(marker,constructor)
        self.assertLess(constructor.index('tm.setTransform('),constructor.index(marker))
        self.assertLess(constructor.index(marker),constructor.index('if(animated &&'))

    def test_street_closure_has_ground_under_both_facades_and_background(self):
        volumes=city.street_closure(-34.)
        ground=next(v for v in volumes if v[0]=='FOUNDATION_GROUND')
        low=np.array(ground[1])-np.array(ground[2])/2
        high=np.array(ground[1])+np.array(ground[2])/2
        self.assertLess(low[0],-20)
        self.assertGreater(high[0],12)
        self.assertLess(low[2],-40)
        self.assertGreater(high[2],15)
        for name in ['RIGHT_BUILDING_VOLUME','LEFT_BUILDING_VOLUME','REVERSE_BUILDING_VOLUME']:
            volume=next(v for v in volumes if v[0]==name)
            self.assertAlmostEqual(volume[1][1]-volume[2][1]/2,0)
            self.assertGreaterEqual(volume[1][1]+volume[2][1]/2,12)

    def test_forward_building_closes_left_horizon_without_blocking_portal(self):
        volumes=city.street_closure(-34.)
        left=next(v for v in volumes if v[0]=='FORWARD_LEFT_CLOSURE')
        right=next(v for v in volumes if v[0]=='FORWARD_RIGHT_CLOSURE')
        self.assertLess(left[1][0]-left[2][0]/2,-11.5)
        self.assertLess(left[1][0]+left[2][0]/2,-.68)
        self.assertGreater(right[1][0]-right[2][0]/2,.68)
        self.assertLess(left[1][2]+left[2][2]/2,-34.05)

    def test_faces_have_outward_winding_and_metric_uvs(self):
        p,n,uv,indices=box_faces([2,3,4],[4,6,8],2)
        for a,b,c in np.array(indices).reshape(-1,3):
            cross=np.cross(p[b]-p[a],p[c]-p[a])
            self.assertGreater(float(cross@n[a]),0)
        np.testing.assert_allclose(p.min(axis=0),[0,0,0])
        np.testing.assert_allclose(p.max(axis=0),[4,6,8])
        self.assertEqual(float(uv.max()),4.)

    def test_nonpositive_dimensions_rejected(self):
        with self.assertRaises(ValueError):box_faces([0,0,0],[1,-1,1],2)

    def test_entry_uses_existing_portal_frame_ahead_not_behind_actor(self):
        transform=np.eye(4);transform[:3,3]=[0,-.065,-34];transform[:3,:3]*=1.2
        result=entry_anchor(transform.flatten(order='F'))
        np.testing.assert_allclose(result['portal'],[0,-.065,-34])
        self.assertGreater(float(np.dot(np.asarray(result['sign'])-[0,1,0],[0,0,-1])),30)
        self.assertGreater(result['sign'][1],result['door_top'])

    def test_vertical_brick_uv_tracks_world_up_on_both_wall_axes(self):
        p,n,uv,indices=box_faces([0,0,0],[2,4,6],2)
        for normal in ([1,0,0],[-1,0,0],[0,0,1],[0,0,-1]):
            mask=np.all(n==normal,axis=1)
            np.testing.assert_allclose(uv[mask,1],(2-p[mask,1])/2)
