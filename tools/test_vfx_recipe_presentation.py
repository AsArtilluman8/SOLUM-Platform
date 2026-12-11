import math,unittest
from vfx_recipe_presentation import centre,make
class PresentationTests(unittest.TestCase):
    def test_ballistics(self):
        b=dict(p=[1,2,3],v=[2,0,0],g=[0,-10,0],birth=1,life=3,drag=0)
        self.assertEqual(centre(b,0),[1,2,3]);self.assertEqual(centre(b,2),[3,-3,3]);self.assertEqual(centre(b,9),[7,-43,3])
    def test_drag(self):
        b=dict(p=[0,0,0],v=[3,0,0],g=[0,0,0],birth=0,life=3,drag=.5)
        self.assertAlmostEqual(centre(b,1)[0],6*(1-math.exp(-.5)))
    def test_far_to_near_not_array_order(self):
        def row(name,z):return dict(layer=name,sprite=True,births=[dict(p=[0,0,z],v=[0,0,0],g=[0,0,0],birth=0,life=5,drag=0)])
        d=dict(recipe=dict(camera=dict(position=[0,0,0],target=[0,-1,0])),rows=[row('near',1),row('far',4)])
        r=make(d,'a','b');self.assertEqual(len(r['order_far_to_near']),117);self.assertTrue(all(x==['far','near']for x in r['order_far_to_near']))
        self.assertEqual(r['minimum_sampled_depth_gap_m'],3)
if __name__=='__main__':unittest.main()
