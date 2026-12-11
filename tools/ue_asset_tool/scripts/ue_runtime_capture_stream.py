"""Read original UE concatenated pretty JSON or JSONL without loading a life trace."""
import json

def iter_native_frames(stream, max_record_chars=64*1024*1024):
    decoder=json.JSONDecoder()
    pending=''
    eof=False
    while True:
        pending=pending.lstrip()
        if pending:
            try:
                value,end=decoder.raw_decode(pending)
            except json.JSONDecodeError:
                if eof:raise ValueError('NATIVE_FRAME_JSON_TRUNCATED_OR_INVALID')
            else:
                if not isinstance(value,dict) or 'step' not in value:
                    raise ValueError('NATIVE_FRAME_SCHEMA_INVALID')
                yield value
                pending=pending[end:]
                continue
        elif eof:return
        if len(pending)>max_record_chars:raise ValueError('NATIVE_FRAME_RECORD_LIMIT')
        chunk=stream.read(65536)
        if not chunk:eof=True
        else:pending+=chunk
