import unittest
from build_vfx_renderer_candidate import source_closure, object_name, retained_members


class RendererCandidateTests(unittest.TestCase):
    def test_source_paths_preserve_public_private_identity(self):
        sources = source_closure('set(SRCS src/View.cpp src/details/View.cpp)\nset(PRIVATE_HDRS x)')
        self.assertEqual(sources, ['src/View.cpp', 'src/details/View.cpp'])
        self.assertNotEqual(object_name(sources[0]), object_name(sources[1]))

    def test_duplicate_basename_is_counted_not_collapsed(self):
        self.assertEqual(retained_members(['View.cpp.o','View.cpp.o','dfg.S.o'],
                                         ['src/View.cpp','src/details/View.cpp']), ['dfg.S.o'])

    def test_missing_source_member_rejects(self):
        with self.assertRaisesRegex(ValueError, 'CLOSURE_MEMBER_MISMATCH'):
            retained_members(['View.cpp.o'], ['src/View.cpp','src/details/View.cpp'])

    def test_unknown_remaining_object_rejects(self):
        with self.assertRaisesRegex(ValueError, 'UNCLASSIFIED_MEMBER'):
            retained_members(['View.cpp.o','unknown.cpp.o'], ['src/View.cpp'])

    def test_unknown_cmake_token_rejects(self):
        with self.assertRaisesRegex(ValueError, 'SOURCE_TOKEN_UNSUPPORTED'):
            source_closure('set(SRCS src/View.cpp ${UNKNOWN})')


if __name__ == '__main__':
    unittest.main()
