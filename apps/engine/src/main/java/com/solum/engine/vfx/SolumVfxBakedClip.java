package com.solum.engine.vfx;

import java.util.ArrayList;
import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import com.solum.engine.vfx.SolumVfxSystem.*;
import com.solum.engine.vfx.SolumVfxSystem.Module;

/** Cold data factory, not a second clock/renderer. Publish through AuthoringApi.
 * A non-repeating layer is one shot within an event. The existing editor preview
 * may retrigger the entire recipe; callers requiring a finite session must STOP
 * that preview explicitly. A baked card is never a recovered 3D simulation. */
public final class SolumVfxBakedClip {
    private SolumVfxBakedClip() {}

    public static Layer layer(String id, String textureId, int columns, int rows,
            int validFrames, float duration, float onset, boolean repeat,
            float fadeIn, float fadeOut, float sizeMeters) {
        if (id == null || !id.matches("[A-Za-z0-9_.-]+") || textureId == null
                || columns < 1 || columns > 16 || rows < 1 || rows > 16
                || validFrames < 2 || validFrames > columns * rows
                || !range(duration,.05f,60) || !range(onset,0,5)
                || !range(fadeIn,0,duration) || !range(fadeOut,0,duration)
                || fadeIn + fadeOut > duration || !range(sizeMeters,.001f,100))
            throw new IllegalArgumentException("BAKED_CLIP_INPUT_INVALID");
        ArrayList<SolumCurveAssetV1.Key> keys = new ArrayList<>();
        keys.add(key(0,fadeIn > 0 ? 0 : 1));
        if (fadeIn > 0 && fadeIn < duration) keys.add(key(fadeIn / duration,1));
        double fadeStart=1.0-(double)fadeOut/duration;
        if (fadeOut > 0 && fadeStart > keys.get(keys.size()-1).time)
            keys.add(key(fadeStart,1));
        keys.add(key(1,fadeOut > 0 ? 0 : 1));
        SolumVfxParameterSource opacity = SolumVfxParameterSource.curve(
            SolumCurveAssetV1.of(id+".opacity", keys.toArray(new SolumCurveAssetV1.Key[0])));
        MaterialDefinition material = new MaterialDefinition(id+".material",1,
            SolumVfxColorSource.constant(1,1,1,1),SolumVfxParameterSource.constant(1),opacity,
            BlendMode.ALPHA,DepthBehavior.TEST_NO_WRITE,textureId,columns,rows,
            SolumVfxParameterSource.constant(0),"none",false,false,false,false,false,
            SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(0));
        Module[] modules = new Module[repeat ? 3 : 2];
        modules[0]=Module.scalar(id+".onset",ModuleType.LAYER_DELAY,SolumVfxParameterSource.constant(onset));
        if (repeat) modules[1]=Module.scalar(id+".loop",ModuleType.CONTINUOUS_EMISSION,SolumVfxParameterSource.constant(1));
        modules[modules.length-1]=Module.scalar(id+".frames",ModuleType.UV_ANIMATION,
            SolumVfxParameterSource.constant((validFrames-1f)/(columns*rows-1f)));
        return new Layer(id,1,true,Space.WORLD,SpawnShape.POINT,RendererType.FLIPBOOK,
            SurfaceFilter.ANY,1,SolumVfxParameterSource.constant(duration),
            SolumVfxParameterSource.constant(0),SolumVfxParameterSource.constant(sizeMeters),
            material,modules,new EventBinding[0],"none",
            SolumVfxResourceCatalog.defaultMaskId(textureId),CoverageMode.QUAD);
    }

    private static SolumCurveAssetV1.Key key(double time,double value) {
        return new SolumCurveAssetV1.Key(time,value,0,0,SolumCurveAssetV1.Interpolation.LINEAR);
    }

    private static boolean range(float value,float min,float max) {
        return Float.isFinite(value) && value >= min && value <= max;
    }
}
