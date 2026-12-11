"""Cold, bounded vertical linear-RGB LUT; no renderer, gamma curve or thermal model."""
import math
from PIL import Image


def color_ramp(keys):
    """2..16 [density,R,G,B] keys; RGB are LINEAR_DATA, not sRGB swatches.

    PNG row zero is density zero, matching existing emitter LUT texture upload.
    Fixed16x256 RGBA8 keeps this helper's allocation/quantization explicit.
    """
    if not isinstance(keys,(list,tuple)) or not 2<=len(keys)<=16:
        raise ValueError('COLOR_RAMP_KEY_BUDGET')
    copied=[]
    for key in keys:
        if not isinstance(key,(list,tuple)) or len(key)!=4 or any(
                type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in key):
            raise ValueError('COLOR_RAMP_LINEAR_KEY_RANGE')
        if copied and key[0]<=copied[-1][0]:raise ValueError('COLOR_RAMP_KEY_ORDER')
        copied.append(tuple(key))
    if copied[0][0]!=0 or copied[-1][0]!=1:raise ValueError('COLOR_RAMP_ENDPOINTS')
    pixels=[];segment=0
    for row in range(256):
        density=row/255
        while segment<len(copied)-2 and density>copied[segment+1][0]:segment+=1
        a,b=copied[segment],copied[segment+1];t=(density-a[0])/(b[0]-a[0])
        rgba=tuple(round(255*(a[c]+(b[c]-a[c])*t)) for c in (1,2,3))+(255,)
        pixels.extend([rgba]*16)
    image=Image.new('RGBA',(16,256));image.putdata(pixels)
    return image
