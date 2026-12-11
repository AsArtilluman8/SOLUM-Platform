#!/usr/bin/env python3
"""Cold local constructor compiler: bounded UTF-8 source on stdin -> SVXSTG.

Uses the existing authored/source GPU compiler,not another evaluator or a
source-name cache. The caller selects this trusted tool; imported assets never
select a command. Android in-app packaging is a separate deployment boundary.
"""
import argparse,json,sys,subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/ue_asset_tool/src'))
from ueassettool.gpu_particle_program import cook_authored_gpu_programme

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capacity',type=int,required=True)
    args=parser.parse_args()
    try:
        if not 1<=args.capacity<=4096:raise ValueError('CAPACITY_RANGE')
        raw=sys.stdin.buffer.read(65537)
        if not raw or len(raw)>65536:raise ValueError('SOURCE_BYTE_BUDGET')
        source=json.loads(raw.decode('utf-8'))
        packet=cook_authored_gpu_programme(source,args.capacity)
        if not 20<=len(packet)<=1024*1024:raise ValueError('PACKET_BYTE_BUDGET')
        sys.stdout.buffer.write(packet)
        return 0
    except (ValueError,UnicodeError,RuntimeError,OSError,subprocess.SubprocessError) as error:
        # No environment/account/file dumps. Keep diagnostic work cold/bounded.
        reason=('LOCAL_SHADER_COMPILER_TIMEOUT' if isinstance(error,subprocess.TimeoutExpired)
                else str(error).splitlines()[0][:160])
        print(json.dumps(dict(OWNER='SOLUM_STAGE_COLD_COMPILER',REASON_CODE=reason,
            INPUT_STATE='BOUNDED_SOURCE_AND_CAPACITY',EXPECTED='SOURCE_DERIVED_SVXSTG',ACTUAL='REJECTED',
            ACTION_TAKEN='NO_RUNTIME_PUBLICATION')),file=sys.stderr)
        return 1

if __name__=='__main__':raise SystemExit(main())
