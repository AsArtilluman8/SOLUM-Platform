"""Read-only graphics environment probe. No packages, UE restore, or auth output."""
import ctypes as C
import ctypes.util
import glob
import json
import os
import subprocess
from pathlib import Path

# Actual Kaggle headless proof: GLX exports GIPA but no vkCreateInstance;
# EGL exposes it. Do not select CUDA/GLX availability as Vulkan evidence.
NVIDIA_LIBRARY=Path('/usr/local/nvidia/lib64/libEGL_nvidia.so.0')

def prepare_existing_nvidia_icd(directory):
    if not NVIDIA_LIBRARY.is_file():raise RuntimeError('NVIDIA_GRAPHICS_LIBRARY_UNAVAILABLE')
    directory.mkdir(parents=True,exist_ok=True)
    target=directory/'nvidia_icd.json'
    value=dict(file_format_version='1.0.0',ICD=dict(library_path=str(NVIDIA_LIBRARY),api_version='1.3.0'))
    raw=json.dumps(value,indent=2)
    if target.exists() and target.read_text()!=raw:raise RuntimeError('ICD_CONFIG_COLLISION')
    target.write_text(raw)
    return target

def probe():
    result={'schema':'SOLUM_VULKAN_DEVICE_PREFLIGHT_V1','packages_installed':False}
    for name in ('NVIDIA_DRIVER_CAPABILITIES','VK_ICD_FILENAMES','VK_DRIVER_FILES'):
        result[name]=os.environ.get(name)
    roots=('/usr/share/vulkan/icd.d','/etc/vulkan/icd.d','/usr/lib/x86_64-linux-gnu','/usr/local/nvidia/lib64','/usr/lib64')
    result['files']=sorted({p for r in roots for pattern in ('*.json','libGLX_nvidia*','libEGL_nvidia*','libvulkan*','libnvidia-glvkspirv*') for p in glob.glob(r+'/'+pattern)})
    result['driver_libraries']={}
    for library in ('libGLX_nvidia.so.0','libEGL_nvidia.so.0'):
        path='/usr/local/nvidia/lib64/'+library
        try:C.CDLL(path);result['driver_libraries'][library]='DLOPEN_PASS'
        except OSError as exc:result['driver_libraries'][library]=str(exc)[:400]
    result['driver_components']={}
    for pattern in ('libnvidia-glcore.so.*','libnvidia-eglcore.so.*','libnvidia-gpucomp.so.*'):
        for path in glob.glob('/usr/local/nvidia/lib64/'+pattern):
            try:C.CDLL(path);result['driver_components'][os.path.basename(path)]='DLOPEN_PASS'
            except OSError as exc:result['driver_components'][os.path.basename(path)]=str(exc)[:400]
    result['icd_entrypoints']={}
    for library in ('libGLX_nvidia.so.0','libEGL_nvidia.so.0'):
        try:
            driver=C.CDLL('/usr/local/nvidia/lib64/'+library)
            function=driver.vk_icdGetInstanceProcAddr
            function.argtypes=[C.c_void_p,C.c_char_p];function.restype=C.c_void_p
            result['icd_entrypoints'][library]=dict(exported=True,create_instance_available=bool(function(None,b'vkCreateInstance')))
        except (OSError,AttributeError) as exc:result['icd_entrypoints'][library]=dict(exported=False,reason=str(exc)[:300])
    p=subprocess.run(['nvidia-smi','--query-gpu=driver_version,name','--format=csv,noheader'],capture_output=True,text=True,timeout=20)
    result['nvidia_smi']=dict(exit=p.returncode,output=p.stdout.strip()[:256])
    class Application(C.Structure):
        _fields_=[('sType',C.c_uint32),('pNext',C.c_void_p),('name',C.c_char_p),('version',C.c_uint32),('engine',C.c_char_p),('engine_version',C.c_uint32),('api',C.c_uint32)]
    class Create(C.Structure):
        _fields_=[('sType',C.c_uint32),('pNext',C.c_void_p),('flags',C.c_uint32),('app',C.POINTER(Application)),('layer_count',C.c_uint32),('layers',C.POINTER(C.c_char_p)),('extension_count',C.c_uint32),('extensions',C.POINTER(C.c_char_p))]
    try:
        vk=C.CDLL('libvulkan.so.1')
        app=Application(0,None,b'SOLUM device proof',1,b'SOLUM',1,(1<<22))
        info=Create(1,None,0,C.pointer(app),0,None,0,None)
        instance=C.c_void_p()
        vk.vkCreateInstance.argtypes=[C.POINTER(Create),C.c_void_p,C.POINTER(C.c_void_p)]
        vk.vkCreateInstance.restype=C.c_int32
        code=vk.vkCreateInstance(C.byref(info),None,C.byref(instance));result['create_instance']=code
        if code==0:
            vk.vkEnumeratePhysicalDevices.argtypes=[C.c_void_p,C.POINTER(C.c_uint32),C.POINTER(C.c_void_p)]
            vk.vkEnumeratePhysicalDevices.restype=C.c_int32
            count=C.c_uint32()
            enum=vk.vkEnumeratePhysicalDevices(instance,C.byref(count),None)
            result['enumerate_devices']=enum;result['device_count']=count.value
            vk.vkDestroyInstance.argtypes=[C.c_void_p,C.c_void_p]
            vk.vkDestroyInstance(instance,None)
        result['status']='PHYSICAL_DEVICE_PRESENT_NOT_YET_UE_RHI_PASS' if code==0 and result.get('enumerate_devices')==0 and result.get('device_count',0)>0 else 'VULKAN_DEVICE_UNAVAILABLE'
    except Exception as exc:result['status']='VULKAN_PROBE_FAILED';result['reason']=type(exc).__name__+':'+str(exc)[:200]
    return result

if __name__=='__main__':
    result=probe()
    print(json.dumps(result),flush=True)
    from pathlib import Path
    output=Path('/kaggle/working')
    if output.is_dir():(output/'vulkan_environment.json').write_text(json.dumps(result,indent=2))
