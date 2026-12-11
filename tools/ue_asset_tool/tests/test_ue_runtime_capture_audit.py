import base64
import gzip
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).parents[1]/'scripts'))
from ue_runtime_capture_audit import decode_attribute, audit_frames, recover_completed_empty_tail
from ue_runtime_capture_native_v1 import CPP


def attribute(name='Position', values=(1,2,3,4,5,6), components=3):
    return dict(name=name, float_components=components, half_components=0, int_components=0,
        float32_le_aos_base64=base64.b64encode(struct.pack('<'+'f'*len(values), *values)).decode(),
        float16_le_aos_base64='', int32_le_aos_base64='')


class CaptureAuditTests(unittest.TestCase):
    def test_empty_tail_recovery_needs_completed_trace_and_saved_chunks(self):
        native=dict(status='CAPTURE_INCOMPLETE',completed_before_horizon=True,cache_valid=False,
            failures=[],frames_written=300,native_cache_chunks=10)
        audit=dict(frames=301,rejected_frames=1,typed_issues=[],layouts=['PARTICLE_AOS_V2'])
        tail=dict(cache_frame_accepted=False,component_complete=True)
        self.assertEqual(recover_completed_empty_tail(native,audit,tail,300)['status'],'STATE_RECOVERED_EMPTY_TAIL_METADATA_BUG')
        for field,value in [('failures',['CACHE_SAVE_FAILED']),('completed_before_horizon',False),('native_cache_chunks',9)]:
            self.assertEqual(recover_completed_empty_tail(dict(native,**{field:value}),audit,tail,300)['status'],'RECOVERY_NOT_PROVEN')
        self.assertEqual(recover_completed_empty_tail(native,audit,dict(tail,component_complete=False),300)['status'],'RECOVERY_NOT_PROVEN')
        self.assertEqual(recover_completed_empty_tail(native,audit,tail,299)['status'],'RECOVERY_NOT_PROVEN')

    def test_legacy_soa_decode_is_not_guessed_from_misleading_aos_key(self):
        self.assertEqual(decode_attribute(attribute(),2,'UE51_COMPONENT_SOA_V1')['float'],[1,3,5,2,4,6])
        self.assertEqual(decode_attribute(attribute(),2,'PARTICLE_AOS_V2')['float'],[1,2,3,4,5,6])
        with self.assertRaisesRegex(ValueError,'LAYOUT_UNAVAILABLE'):
            decode_attribute(attribute(),2,None)
        with self.assertRaisesRegex(ValueError,'SHAPE_INVALID'):
            decode_attribute(attribute(),3,'PARTICLE_AOS_V2')

    def test_layer_inventory_preserves_missing_and_empty_siblings(self):
        frames=[dict(step=0,cache_frame_accepted=True,attribute_layout='PARTICLE_AOS_V2',emitters=[
            dict(emitter_index=0,emitter_name='Live_123',instances=2,attributes=[attribute()]),
            dict(emitter_index=1,emitter_name='Empty',instances=0,attributes=[])])]
        metadata=[dict(emitter_name='Live',cache_emitter_name='Live_123',sim_target=1),
                  dict(emitter_name='Empty'),dict(emitter_name='Missing')]
        result=audit_frames(frames,metadata)
        self.assertEqual([r['state'] for r in result['layers']],
            ['PARTICLES_OBSERVED','NO_PARTICLES_OBSERVED','EMITTER_NOT_CAPTURED'])
        self.assertEqual(result['typed_issues'],[])
        self.assertEqual(result['visual_completeness'],'NOT_PROVEN')
        self.assertEqual(result['unexpected_emitters'],[])

    def test_duplicate_identity_is_accumulated_not_last_frame_only(self):
        a=attribute('UniqueID',(),0);a['int_components']=1
        frames=[]
        for i, ids in enumerate(((1,1),(1,2))):
            b=dict(a,int32_le_aos_base64=base64.b64encode(struct.pack('<ii',*ids)).decode())
            frames.append(dict(step=i,cache_frame_accepted=True,attribute_layout='PARTICLE_AOS_V2',
                emitters=[dict(emitter_index=0,emitter_name='A',instances=2,attributes=[b])]))
        result=audit_frames(frames,[dict(emitter_name='A')])
        self.assertEqual(result['layers'][0]['duplicate_id_frames'],1)
        self.assertEqual(result['temporal_identity'],'NOT_CERTIFIED_BY_UNIQUE_IDS_ALONE')

    def test_actual_cpp_interleave_body_with_typed_arrays(self):
        compiler=shutil.which('c++') or shutil.which('clang++')
        if not compiler:self.skipTest('HOST_CPP_COMPILER_UNAVAILABLE')
        function=CPP.split('template<typename T> bool Interleave',1)[1].split('\n}\n\nFString',1)[0]
        source='''#include <vector>
#include <cstdint>
#include <utility>
#include <cassert>
using int32=int32_t;using int64=int64_t;
template<class T> struct TArray: std::vector<T> {
 using std::vector<T>::vector;
 int32 Num() const{return this->size();}
 void SetNumUninitialized(int32 n){this->resize(n);}
};
#define MoveTemp(x) std::move(x)
template<typename T> bool Interleave'''+function+'''
int main(){
 TArray<float> f{1,2,3,4,5,6};assert(Interleave(f,2,3));
 assert((f==TArray<float>{1,3,5,2,4,6}));
 TArray<int32> i{-1,2,3,4};assert(Interleave(i,2,2));
 assert((i==TArray<int32>{-1,3,2,4}));
 TArray<uint16_t> h{10,20,30,40};assert(Interleave(h,2,2));
 assert((h==TArray<uint16_t>{10,30,20,40}));
 assert(!Interleave(f,3,3));TArray<float> empty;assert(Interleave(empty,0,4));
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);(path/'proof.cpp').write_text(source)
            subprocess.run([compiler,'-std=c++17',str(path/'proof.cpp'),'-o',str(path/'proof')],check=True,capture_output=True)
            subprocess.run([str(path/'proof')],check=True)


if __name__=='__main__':unittest.main()
