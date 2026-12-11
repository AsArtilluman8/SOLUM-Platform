#!/usr/bin/env python3
"""Render the ACTUAL HTML canvas to a PNG pipe, not a frame directory.

No SOLUM GPU capture, package installs or duplicate camera math. Deterministic
60Hz script time; recorded preview cadence is not device performance evidence.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request


class CDP:
    def __init__(self,url):
        from urllib.parse import urlsplit
        u=urlsplit(url);self.sock=socket.create_connection((u.hostname,u.port),timeout=20)
        key=base64.b64encode(os.urandom(16)).decode();self.seq=0
        self.sock.sendall((f'GET {u.path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        header=bytearray()
        while not header.endswith(b'\r\n\r\n'):header.extend(self.sock.recv(1))
        if b' 101 ' not in header: raise ValueError('LOCAL_CDP_HANDSHAKE')

    def read(self,count):
        data=bytearray()
        while len(data)<count:
            block=self.sock.recv(count-len(data))
            if not block:raise EOFError('CDP_CLOSED')
            data.extend(block)
        return bytes(data)

    def send(self,data,opcode=1):
        n=len(data);mask=os.urandom(4)
        prefix=bytes([128|opcode,128|n]) if n<126 else bytes([128|opcode,128|126])+struct.pack('!H',n) if n<65536 else bytes([128|opcode,128|127])+struct.pack('!Q',n)
        self.sock.sendall(prefix+mask+bytes(v^mask[i%4] for i,v in enumerate(data)))

    def call(self,method,params):
        self.seq+=1; wanted=self.seq; self.send(json.dumps(dict(id=wanted,method=method,params=params)).encode())
        chunks=bytearray()
        while True:
            a,b=self.read(2);length=b&127
            if length==126:length=struct.unpack('!H',self.read(2))[0]
            elif length==127:length=struct.unpack('!Q',self.read(8))[0]
            if length>16*1024*1024:raise ValueError('CDP_RESPONSE_LIMIT')
            mask=self.read(4) if b&128 else None; payload=self.read(length)
            if mask:payload=bytes(v^mask[i%4] for i,v in enumerate(payload))
            if a&15==9:self.send(payload,10);continue
            if a&15==8:raise EOFError('CDP_CLOSE')
            chunks.extend(payload)
            if not a&128:continue
            data=json.loads(chunks);chunks.clear()
            if data.get('id')==wanted:
                if 'error' in data:raise ValueError(data['error'])
                return data['result']

    def evaluate(self,expression):
        result=self.call('Runtime.evaluate',dict(expression=expression,returnByValue=True))
        if result.get('exceptionDetails'):raise ValueError(result['exceptionDetails'])
        return result['result'].get('value')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',required=True)
    parser.add_argument('--allow-heavy-host-render',action='store_true',help='Host-only; forbidden for current phone workstream')
    args=parser.parse_args();directory=Path(args.directory).resolve()
    if not args.allow_heavy_host_render:
        parser.error('DISABLED_AFTER_PHONE_FREEZE: use render_camera_previs_safe.py, no Chromium/720p capture')
    html=directory/'index.html';reference=directory/'reference_camera.mp4';final=directory/'CAMERA_MUSIC_PREVIS.mp4'
    with tempfile.TemporaryDirectory(prefix='solum-camera-browser-') as profile:
        browser=subprocess.Popen(['chromium-browser','--headless','--no-sandbox','--disable-gpu',
            '--disable-dev-shm-usage','--disable-background-networking','--remote-debugging-port=0',
            '--user-data-dir='+profile,html.as_uri()],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        encoder=None
        try:
            active=Path(profile)/'DevToolsActivePort'; deadline=time.monotonic()+30
            while not active.exists():
                if browser.poll() is not None or time.monotonic()>deadline:raise ValueError('PREVIS_BROWSER_NOT_READY')
                time.sleep(.1)
            port=int(active.read_text().splitlines()[0])
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list',timeout=10) as response:pages=json.load(response)
            page=next(p for p in pages if p.get('type')=='page');cdp=CDP(page['webSocketDebuggerUrl'])
            while True:
                try:
                    if cdp.evaluate("typeof draw==='function' && typeof shots!=='undefined'"):break
                except ValueError:pass
                if time.monotonic()>deadline:raise ValueError('PREVIS_SCRIPT_NOT_READY')
                time.sleep(.1)
            metadata=cdp.evaluate("({schema:'solum.camera-spatial-previs/v1',authority:'RELATIVE_STAGING_HYPOTHESIS_NOT_AUTHOR_XYZ',shots})")
            cdp.evaluate('pause();canvas.width=720;canvas.height=1280;ctx.scale(2,2);true')
            duration=metadata['shots'][-1]['end']; frames=round(duration*60)
            encoder=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','2',
                '-filter_threads','1','-f','image2pipe','-framerate','60','-vcodec','png','-i','pipe:0',
                '-i',str(reference),'-map','0:v:0','-map','1:a:0','-frames:v',str(frames),
                '-c:v','libx264','-threads','2','-preset','fast','-crf','18','-pix_fmt','yuv420p',
                '-c:a','aac','-b:a','192k','-t',str(duration),'-movflags','+faststart',str(final)],stdin=subprocess.PIPE)
            for frame in range(frames):
                encoded=cdp.evaluate(f"t={frame}/60;draw();canvas.toDataURL('image/png').split(',')[1]")
                encoder.stdin.write(base64.b64decode(encoded))
                if frame%120==0:print(f'CAMERA_PREVIS_FRAME={frame}/{frames}',flush=True)
            encoder.stdin.close()
            if encoder.wait(timeout=90)!=0:raise ValueError('PREVIS_ENCODER_FAILED')
            comparison=directory/'CAMERA_VS_REFERENCE.mp4'
            filters="[0:v]scale=540:960,setsar=1,drawtext=fontfile=/system/fonts/Roboto-Regular.ttf:text='Наша камера':x=16:y=16:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.5[a];[1:v]fps=60,scale=540:960,setsar=1,drawtext=fontfile=/system/fonts/Roboto-Regular.ttf:text='Референс':x=16:y=16:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.5[b];[a][b]hstack=inputs=2[out]"
            subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','2',
                '-filter_complex_threads','1','-i',str(final),'-i',str(reference),'-filter_complex',filters,
                '-map','[out]','-map','1:a:0','-c:v','libx264','-threads','2','-preset','fast','-crf','18',
                '-pix_fmt','yuv420p','-c:a','copy','-frames:v',str(frames),'-t',str(duration),
                '-movflags','+faststart',str(comparison)],check=True)
            metadata.update(video=str(final),comparison_video=str(comparison),fps=60,frames=frames,raster=[720,1280],duration=duration,
                html_sha256=hashlib.sha256(html.read_bytes()).hexdigest(),video_sha256=hashlib.sha256(final.read_bytes()).hexdigest(),
                authority='ACTUAL_HTML_CANVAS_BÉZIER_CAMERA_NOT_SOLUM_VFX_OR_AUTHOR_XYZ')
            (directory/'camera_spatial_plan.json').write_text(json.dumps(metadata,indent=2,ensure_ascii=False)+'\n')
            print(json.dumps(dict(video=str(final),frames=frames,duration=duration)),flush=True)
            cdp.sock.close()
        finally:
            if encoder and encoder.poll() is None:encoder.terminate();encoder.wait(timeout=10)
            if browser.poll() is None:browser.terminate();browser.wait(timeout=10)


if __name__=='__main__':main()
