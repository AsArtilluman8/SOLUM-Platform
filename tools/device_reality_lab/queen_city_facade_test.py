import unittest
from queen_city_facade import compact_geometry


class FacadeClosureTests(unittest.TestCase):
    def test_removes_unused_mesh_data_without_changing_retained_bytes(self):
        d={'nodes':[{'mesh':1}], 'meshes':[{'primitives':[{'attributes':{'POSITION':0}}]},
            {'primitives':[{'attributes':{'POSITION':1}}]}],
           'accessors':[{'bufferView':0},{'bufferView':1,'byteOffset':1}],
           'images':[{'bufferView':2}],
           'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':4},
              {'buffer':0,'byteOffset':4,'byteLength':5,'byteStride':4},
              {'buffer':0,'byteOffset':9,'byteLength':3}]}
        b=compact_geometry(d,b'JUNKabcdePNG')
        self.assertEqual(len(d['meshes']),1)
        self.assertEqual(d['nodes'][0]['mesh'],0)
        self.assertEqual(d['accessors'][0]['byteOffset'],1)
        self.assertEqual(d['bufferViews'][0]['byteStride'],4)
        for v,expected in zip(d['bufferViews'],[b'abcde',b'PNG']):
            self.assertEqual(b[v['byteOffset']:v['byteOffset']+v['byteLength']],expected)
