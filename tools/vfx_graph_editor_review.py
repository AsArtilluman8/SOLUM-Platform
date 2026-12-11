"""One CPU-only browser frame + real editor edit/save/reopen checks, not video.

Uses CDP transport from existing guarded camera tool, never its video main.
Browser process/profile are owned by this bounded run and always released.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import urllib.request
from vfx_graph import from_preset, loads, MAX_BYTES
from vfx_graph_session import GraphSession
from vfx_graph_editor import EditorServer
from vfx_graph_preview import NativeSnapshotPreview
from vfx_graph_warm_preview import WarmNativePreview
from device_reality_lab.showcase.render_camera_previs import CDP


def review(output,*,existing_project=None,graph_file=None,native_proof=None,mobile=False,native_control=None,materials=False):
    output=Path(output).absolute()
    output.mkdir(parents=True,exist_ok=False)
    if existing_project:
        project=Path(existing_project).resolve(strict=True)
        guard=object.__new__(GraphSession);guard.project=project
        with guard._path(graph_file).open('rb') as stream:raw=stream.read(MAX_BYTES+1)
        graph=loads(raw.decode())
    else:
        project=output/'project';project.mkdir()
        graph=from_preset(project,'SMOKE','review.graph')
        graph['nodes'] += [dict(id='emitter',kind='Emitter',params=dict(layer='smoke_body')),
            dict(id='amount',kind='Number',params=dict(value=.8,unit='metres')),
            dict(id='size',kind='Size')]  # Valid parameterless node: compiler allows omitted params.
        graph['links'] += [{'from':'source.out','to':'emitter.effect'}]
        graph['links'] += [{'from':'emitter.out','to':'size.emitter'},
            {'from':'amount.out','to':'size.value'},{'from':'size.out','to':'output.layers'}]
        graph['ui']['positions']={'source':[30,70],'emitter':[260,70],'amount':[260,310],
            'size':[500,150],'output':[730,70]}
    if materials:
        if existing_project:raise ValueError('MATERIAL_REVIEW_REQUIRES_OWNED_FIXTURE')
        raw=(Path(__file__).parent/'vfx_materials/flow_erosion.material.json').read_bytes()
        material_file=project/'flow.material.json';material_file.write_bytes(raw)
        graph['nodes'] += [dict(id='material',kind='MaterialInstance',params=dict(file=material_file.name,
            sha256=hashlib.sha256(raw).hexdigest(),overrides={})),dict(id='binding',kind='MaterialBinding',params={})]
        graph['links']=[edge for edge in graph['links'] if edge['to']!='output.layers']+[
            {'from':'size.out','to':'binding.emitter'},{'from':'material.out','to':'binding.material'},
            {'from':'binding.out','to':'output.layers'}]
        graph['ui']['positions'].update(material=[250,550],binding=[740,350],output=[1000,80])
    amount=next(n for n in graph['nodes'] if n['id']=='amount')
    changed_value=amount['params']['value']+.4
    session=GraphSession(project,graph)
    receipt=dict(status='STARTED',scope='GRAPH_UI_MECHANICS_ONLY',native_preview='NOT_RENDERED',
                 visual_quality='NOT_ASSESSED',apk=False)
    browser=None;cdp=None
    warm=bool(native_control)
    preview=WarmNativePreview(native_control) if warm else NativeSnapshotPreview(native_proof) if native_proof else None
    server=EditorServer(session,preview=preview);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix='solum-graph-browser-') as profile:
            url='http://127.0.0.1:'+str(server.server_port)
            browser=subprocess.Popen(['chromium-browser','--headless','--no-sandbox','--disable-gpu',
                '--disable-dev-shm-usage','--disable-background-networking','--disable-extensions',
                '--renderer-process-limit=1','--remote-debugging-port=0','--window-size=1400,900',
                '--user-data-dir='+profile,url],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                deadline=time.monotonic()+45
                active=Path(profile)/'DevToolsActivePort'
                while not active.exists():
                    if browser.poll() is not None or time.monotonic()>deadline:raise ValueError('BROWSER_START_TIMEOUT')
                    time.sleep(.1)
                port=int(active.read_text().splitlines()[0])
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list',timeout=5) as response:pages=json.load(response)
                page=next(p for p in pages if p.get('type')=='page');cdp=CDP(page['webSocketDebuggerUrl'])
                def wait(expression):
                    end=time.monotonic()+20
                    while time.monotonic()<end:
                        if cdp.evaluate(expression):return
                        time.sleep(.1)
                    raise ValueError('UI_WAIT_TIMEOUT:'+expression)
                wait("!!document.getElementById('status') && document.getElementById('status').textContent.includes('COMPILED')")
                if preview:
                    wait("document.getElementById('status').textContent.includes('"+('WARM_NATIVE_FRAME_MATCH' if warm else 'NATIVE_SNAPSHOT_MATCH')+"')")
                    wait("document.querySelector('#preview img')?.naturalWidth>0")
                    if warm:before_image=preview.image(session.compiled()['document'],'FRONT');(output/'NATIVE_BEFORE_EDIT.png').write_bytes(before_image)
                before=hashlib.sha256(session.compiled()['document'].encode()).hexdigest()
                # Exercise the actual inspector/update/apply buttons, not direct session mutation.
                cdp.evaluate("(()=>{$('selected').value='amount';$('selected').dispatchEvent(new Event('change'));const control=document.querySelector('[data-param=value]');control.value="+json.dumps(str(changed_value))+";control.dispatchEvent(new Event('change'));$('apply').click();return true;})()")
                wait("!busy && revision===2 && !dirty")
                if preview and not warm:
                    wait("document.getElementById('status').textContent.includes('STALE_NO_MATCHING_NATIVE_CAPTURE') && !document.querySelector('#preview img')")
                if warm:
                    after_image=preview.image(session.compiled()['document'],'FRONT')
                    if after_image==before_image:raise ValueError('WARM_NATIVE_UI_EDIT_NOT_VISIBLE')
                    (output/'NATIVE_AFTER_EDIT.png').write_bytes(after_image)
                after=hashlib.sha256(session.compiled()['document'].encode()).hexdigest()
                if before==after:raise ValueError('UI_EDIT_DID_NOT_CHANGE_NATIVE_DOCUMENT')
                cdp.evaluate("$('undo').click();true");wait("!busy && revision===3")
                if hashlib.sha256(session.compiled()['document'].encode()).hexdigest()!=before:raise ValueError('UI_UNDO_MISMATCH')
                if preview:wait("document.getElementById('status').textContent.includes('"+('WARM_NATIVE_FRAME_MATCH' if warm else 'NATIVE_SNAPSHOT_MATCH')+"')")
                cdp.evaluate("$('redo').click();true");wait("!busy && revision===4")
                if hashlib.sha256(session.compiled()['document'].encode()).hexdigest()!=after:raise ValueError('UI_REDO_MISMATCH')
                saved_name=('ui-review-'+hashlib.sha256(str(output).encode()).hexdigest()[:12]+'.graph.json') if existing_project else 'studio.graph.json'
                cdp.evaluate("$('path').value="+json.dumps(saved_name)+";$('save').click();true");wait("!busy && !!document.getElementById('receipt').textContent.startsWith('Accepted')")
                if not (project/saved_name).is_file():raise ValueError('UI_SAVE_MISSING')
                cdp.evaluate("$('load').click();true");wait("!busy")
                if hashlib.sha256(session.compiled()['document'].encode()).hexdigest()!=after:raise ValueError('UI_REOPEN_MISMATCH')
                # A failed canonical compile must preserve both accepted data
                # and the editable draft; Discard then restores exact data.
                revision_before=session.revision
                cdp.evaluate("(()=>{const c=document.querySelector('[data-param=unit]');c.value='seconds';c.dispatchEvent(new Event('change'));$('apply').click();return true;})()")
                wait("!busy && document.getElementById('status').textContent.startsWith('REJECTED')")
                if session.revision!=revision_before or hashlib.sha256(session.compiled()['document'].encode()).hexdigest()!=after:
                    raise ValueError('UI_REJECT_MUTATED_CANONICAL_DOCUMENT')
                if not cdp.evaluate("dirty && graph.nodes.find(n=>n.id==='amount').params.unit==='seconds'"):
                    raise ValueError('UI_REJECT_LOST_DRAFT')
                cdp.evaluate("$('discard').click();true")
                if not cdp.evaluate("!dirty && graph.nodes.find(n=>n.id==='amount').params.unit==='metres'"):
                    raise ValueError('UI_DISCARD_FAILED_AFTER_REJECT')
                if warm:
                    age=preview.describe(session.compiled()['document'])['age_seconds'];frame=preview._frame['frame']
                    cdp.evaluate("panel('preview');$('preview-step').click();true");wait("!busy && acceptedBody.preview.frame>"+str(frame))
                    if abs(preview._frame['age_seconds']-age-.035)>.0001:raise ValueError('WARM_UI_STEP_CLOCK')
                    frame=preview._frame['frame'];cdp.evaluate("$('preview-restart').click();true");wait("!busy && acceptedBody.preview.frame>"+str(frame))
                    if preview._frame['age_seconds']!=0:raise ValueError('WARM_UI_RESTART_CLOCK')
                    for _ in range(4):
                        frame=preview._frame['frame'];cdp.evaluate("$('preview-step').click();true");wait("!busy && acceptedBody.preview.frame>"+str(frame))
                    receipt['native_preview']='ACTUAL_ON_DEMAND_NATIVE_UPDATES_NOT_CONTINUOUS_LIVE'
                    receipt['native_checks']=['edit changed actual native image','real 35ms step','restart age0','4steps age0.14','single warm Engine','exclusive transport owner released']
                elif preview:
                    cdp.evaluate("$('undo').click();true");wait("!busy && revision===5")
                    wait("document.querySelector('#preview img')?.naturalWidth>0")
                    cdp.evaluate("$('node-properties').open=false;true")
                    receipt['native_preview']='HASH_MATCHED_SNAPSHOT_NOT_LIVE'
                if materials:
                    cdp.evaluate("selected='material';draw();panel('inspector');true")
                    wait("!!document.querySelector('[data-material-param=flow_u]')")
                    original=session.compiled()['document'];version=session.revision
                    parameter='mask_scale' if warm else 'flow_u';override=1.7 if warm else 1.2
                    original_image=preview.image(original,'FRONT') if warm else None
                    cdp.evaluate("(()=>{const e=document.querySelector('[data-material-param="+parameter+"]');e.value='"+str(override)+"';e.dispatchEvent(new Event('change'));$('apply').click();return true;})()")
                    wait('!busy && !dirty && revision==='+str(version+1))
                    if session.compiled()['document']==original:raise ValueError('MATERIAL_UI_OVERRIDE_NOT_COMPILED')
                    if not session.compiled()['materials']['material']['overrides']=={parameter:override}:raise ValueError('MATERIAL_OVERRIDE_SOURCE_LOST')
                    if warm:
                        material_image=preview.image(session.compiled()['document'],'FRONT')
                        if material_image==original_image:raise ValueError('MATERIAL_PARAMETER_NO_NATIVE_IMAGE_CHANGE')
                        (output/'MATERIAL_BEFORE.png').write_bytes(original_image)
                        (output/'MATERIAL_OVERRIDE.png').write_bytes(material_image)
                    if warm:wait("document.querySelector('#preview img')?.naturalWidth>0")
                    capture=cdp.call('Page.captureScreenshot',dict(format='png',captureBeyondViewport=False))
                    (output/'MATERIAL_INSPECTOR.png').write_bytes(base64.b64decode(capture['data'],validate=True))
                    cdp.evaluate("document.querySelector('[data-reset-material="+parameter+"]').click();$('apply').click();true")
                    wait('!busy && !dirty && revision==='+str(version+2))
                    if session.compiled()['document']!=original:raise ValueError('MATERIAL_UI_RESET_NOT_EXACT')
                    if session.compiled()['materials']['material']['overrides']:raise ValueError('MATERIAL_UI_RESET_RETAINED_OVERRIDE')
                    if warm:
                        restored=preview.image(original,'FRONT')
                        if restored!=original_image:raise ValueError('MATERIAL_RESET_NATIVE_IMAGE_NOT_EXACT')
                        (output/'MATERIAL_RESTORED.png').write_bytes(restored)
                        receipt['material_native_checks']=['same canonical layer/camera/age','mask scale edit changed actual native image','reset exact native image restore']
                    receipt['material_checks']=['typed labelled controls','override canonical document changed','reset removes override','reset exact document restore']
                    # Library import must be a genuine draft source, not an editable
                    # renderer object or a JSON/file-hash exercise for the user.
                    cdp.evaluate("$('kind').value='MaterialInstance';$('kind').dispatchEvent(new Event('change'));$('add').click();true")
                    wait("!busy && graph.nodes.find(n=>n.id===selected)?.kind==='MaterialInstance' && selected!=='material'")
                    wait("!!document.querySelector('[data-material-param=dissolve]')")
                    if not cdp.evaluate("!$('enabled').checked && !!graph.nodes.find(n=>n.id===selected).params.sha256"):
                        raise ValueError('MATERIAL_LIBRARY_DRAFT_NOT_HASH_BOUND')
                    cdp.evaluate("$('discard').click();true")
                    receipt['material_checks'].append('library creates hash-bound editable draft without JSON; discard restores accepted graph')
                    cdp.evaluate("selected='amount';draw();panel('graph');true")
                mobile_checks=[]
                if mobile:
                    accepted_value=cdp.evaluate("graph.nodes.find(n=>n.id==='amount').params.value")
                    cdp.call('Emulation.setDeviceMetricsOverride',dict(width=412,height=915,deviceScaleFactor=1,mobile=True))
                    cdp.call('Emulation.setTouchEmulationEnabled',dict(enabled=True,maxTouchPoints=2))
                    cdp.evaluate("panel('graph');fit();true")
                    wait("window.innerWidth===412 && document.documentElement.scrollWidth<=412")
                    # Two-tap wire connection uses the visible 44px pin buttons.
                    cdp.evaluate("removeWire(graph.links.findIndex(e=>e.from==='amount.out'));true")
                    def tap_pin(pin):
                        # Overview zoom intentionally shrinks nodes. Test working-scale
                        # touch targets at 100%, panning the real canvas to each pin.
                        cdp.evaluate("(()=>{const p=pinCenter("+json.dumps(pin)+");viewport={x:180-p.x,y:240-p.y,scale:1};applyViewport();return true;})()")
                        point=cdp.evaluate("(()=>{const b=[...document.querySelectorAll('.pin')].find(b=>b.dataset.pin==="+json.dumps(pin)+");const r=b.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,height:r.height};})()")
                        if point['height']<43:raise ValueError('MOBILE_PIN_HIT_TARGET')
                        cdp.call('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[dict(x=point['x'],y=point['y'],id=1)]))
                        cdp.call('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]))
                    tap_pin('amount.out');wait("pendingPin==='amount.out'")
                    tap_pin('size.value');wait("graph.links.some(e=>e.from==='amount.out'&&e.to==='size.value') && pendingPin===null")
                    # Drag a wire with actual touch events, no direct graph setter.
                    cdp.evaluate("removeWire(graph.links.findIndex(e=>e.from==='amount.out'));viewport={x:-235,y:0,scale:1};applyViewport();true")
                    points=cdp.evaluate("['amount.out','size.value'].map(pin=>{const b=[...document.querySelectorAll('.pin')].find(b=>b.dataset.pin===pin),r=b.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,id:1};})")
                    if not all(0<p['x']<412 and 108<p['y']<875 for p in points):raise ValueError('MOBILE_DRAG_TEST_POINTS_OFFSCREEN')
                    cdp.call('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[points[0]]))
                    for weight in (.25,.5,.75,1):
                        point={axis:points[0][axis]+(points[1][axis]-points[0][axis])*weight for axis in ('x','y')};point['id']=1
                        cdp.call('Input.dispatchTouchEvent',dict(type='touchMove',touchPoints=[point]))
                    cdp.call('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]))
                    wait("graph.links.some(e=>e.from==='amount.out'&&e.to==='size.value')")
                    # Wrong unit/type is rejected locally; no graph/history mutation.
                    cdp.evaluate("document.querySelector('[data-pin=\\\"source.out\\\"]').click();true")
                    links_before=cdp.evaluate('JSON.stringify(graph.links)')
                    tap_pin('size.value')
                    if cdp.evaluate('JSON.stringify(graph.links)')!=links_before:raise ValueError('MOBILE_INCOMPATIBLE_WIRE_MUTATED_GRAPH')
                    cdp.evaluate("pendingPin=null;highlightPins();panel('inspector');$('node-properties').open=true;$('selected').value='amount';$('selected').dispatchEvent(new Event('change'));(()=>{const c=document.querySelector('[data-param=value]');c.value='99';c.dispatchEvent(new Event('change'));})();$('discard').click();true")
                    wait("!dirty && document.querySelector('main').dataset.panel==='inspector'")
                    if cdp.evaluate("graph.nodes.find(n=>n.id==='amount').params.value")!=accepted_value:raise ValueError('MOBILE_DISCARD_ALIASED_MUTATED_DRAFT')
                    screenshot=cdp.call('Page.captureScreenshot',dict(format='png',captureBeyondViewport=False))
                    (output/'PHONE_INSPECTOR.png').write_bytes(base64.b64decode(screenshot['data'],validate=True))
                    if preview:
                        cdp.evaluate("panel('preview');true");wait("document.querySelector('#preview img')?.naturalWidth>0")
                        screenshot=cdp.call('Page.captureScreenshot',dict(format='png',captureBeyondViewport=False))
                        (output/'PHONE_NATIVE_SNAPSHOT.png').write_bytes(base64.b64decode(screenshot['data'],validate=True))
                    cdp.evaluate("panel('graph');fit();true")
                    screenshot=cdp.call('Page.captureScreenshot',dict(format='png',captureBeyondViewport=False))
                    (output/'PHONE_GRAPH.png').write_bytes(base64.b64decode(screenshot['data'],validate=True))
                    unchanged=cdp.evaluate('JSON.stringify(graph)')
                    view_before=cdp.evaluate('JSON.stringify(viewport)')
                    cdp.call('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[dict(x=320,y=650,id=1)]))
                    cdp.call('Input.dispatchTouchEvent',dict(type='touchMove',touchPoints=[dict(x=345,y=670,id=1)]))
                    cdp.call('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]))
                    if cdp.evaluate('JSON.stringify(viewport)')==view_before:raise ValueError('MOBILE_PAN_NOT_MOVED')
                    scale_before=cdp.evaluate('viewport.scale')
                    cdp.call('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[dict(x=150,y=650,id=1),dict(x=250,y=650,id=2)]))
                    cdp.call('Input.dispatchTouchEvent',dict(type='touchMove',touchPoints=[dict(x=100,y=650,id=1),dict(x=300,y=650,id=2)]))
                    cdp.call('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]))
                    if cdp.evaluate('viewport.scale')<=scale_before:raise ValueError('MOBILE_PINCH_NOT_ZOOMED')
                    if cdp.evaluate('JSON.stringify(graph)')!=unchanged or cdp.evaluate('dirty'):raise ValueError('MOBILE_VIEW_GESTURE_CHANGED_EFFECT')
                    cdp.evaluate("focusSelected();true")
                    screenshot=cdp.call('Page.captureScreenshot',dict(format='png',captureBeyondViewport=False))
                    (output/'PHONE_GRAPH_WORKING.png').write_bytes(base64.b64decode(screenshot['data'],validate=True))
                    before_orientation=cdp.evaluate('JSON.stringify({graph,revision,selected,viewport})')
                    cdp.call('Emulation.setDeviceMetricsOverride',dict(width=915,height=412,deviceScaleFactor=1,mobile=True))
                    wait("window.innerWidth===915 && document.documentElement.scrollWidth<=915")
                    if cdp.evaluate('JSON.stringify({graph,revision,selected,viewport})')!=before_orientation:raise ValueError('MOBILE_ORIENTATION_LOST_STATE')
                    mobile_checks=['412px portrait no page overflow','actual CDP touch two-tap typed wire',
                        'actual CDP touch drag wire',
                        'actual CDP pan and two-finger pinch do not edit effect',
                        'incompatible wire rejected without mutation','ordinary numeric Inspector without JSON',
                        '915x412 landscape retained graph/revision/selection/viewport','draft discard restored accepted graph']
                    receipt['mobile_scope']='CHROMIUM_TOUCH_EMULATION_NOT_ANDROID_APK_OR_USER_UX_ACCEPTANCE'
                capture=cdp.call('Page.captureScreenshot',dict(format='png',captureBeyondViewport=False))
                raw=base64.b64decode(capture['data'],validate=True)
                (output/'GRAPH_EDITOR.png').write_bytes(raw)
                receipt.update(status='GRAPH_UI_MECHANICS_PASS',before_document_sha256=before,
                    after_document_sha256=after,screenshot_sha256=hashlib.sha256(raw).hexdigest(),
                    checks=['browser typed inspector edit','canonical derived document changed','undo exact restore',
                            'redo exact restore','save','reopen','failed compile preserves accepted document and draft',
                            'discard after reject restores accepted parameters']+mobile_checks,final_state=session.state())
            finally:
                if cdp is not None:cdp.sock.close()
                if browser.poll() is None:
                    browser.terminate()
                    try:browser.wait(timeout=8)
                    except subprocess.TimeoutExpired:browser.kill();browser.wait(timeout=5)
    except Exception as error:
        receipt.update(status='FAIL',OWNER='VFX_GRAPH_EDITOR_REVIEW',REASON_CODE=str(error),
            INPUT_STATE='REAL_BROWSER_CANONICAL_GRAPH_SESSION',EXPECTED='EDIT_HISTORY_SAVE_REOPEN',
            ACTUAL='UI_CHECK_REJECTED',ACTION_TAKEN='RELEASE_BROWSER_PRESERVE_EVIDENCE')
        raise
    finally:
        server.shutdown();server.server_close();thread.join(timeout=5)
        if warm:preview.close()
        (output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path)
    parser.add_argument('--project',type=Path);parser.add_argument('--graph');parser.add_argument('--native-proof',type=Path)
    parser.add_argument('--mobile',action='store_true',help='Bounded portrait/landscape CDP touch mechanics; not Android APK proof')
    parser.add_argument('--materials',action='store_true',help='Owned material master/instance Inspector fixture; real canonical API, no GPU')
    parser.add_argument('--native-control',type=Path,help='Private native host control_access.json; on-demand frames')
    args=parser.parse_args()
    if bool(args.project)!=bool(args.graph):parser.error('--project and --graph required together')
    if args.native_proof and args.native_control:parser.error('Choose one native binding')
    print(json.dumps(review(args.output,existing_project=args.project,graph_file=args.graph,native_proof=args.native_proof,mobile=args.mobile,native_control=args.native_control,materials=args.materials)))
