package com.solum.engine.vfx;

/** Engine-neutral frame boundary for the single SOLUM VFX runtime owner. */
public final class SolumVfxFrameContext {
    public static final String SOURCE_GAME_TIME = "Engine.GameTime";
    public static final String SOURCE_REAL_TIME = "Engine.RealTime";
    public final long frameId;
    public final float deltaSeconds;
    public final boolean runtimeActive;
    public final SolumVfxSceneQuery sceneQuery;
    public final float cameraX;
    public final float cameraY;
    public final float cameraZ;
    public final float cameraForwardX;
    public final float cameraForwardY;
    public final float cameraForwardZ;
    /** Actual current view up,including camera roll. NaN means unavailable. */
    public final float cameraUpX,cameraUpY,cameraUpZ;
    public final float ambientFogR;
    public final float ambientFogG;
    public final float ambientFogB;
    /** Immutable once-per-frame world snapshot supplied by the world owner. */
    public final SolumVfxParameterSource.Resolver worldValues;

    /** Cached component-local binding,not a new world owner. The presenter
     * snapshots all values into its existing pending-tick ring immediately.
     * No strings/arrays/matrices are allocated on successful frame reads. */
    public static final class OwnerValues implements SolumVfxParameterSource.Resolver {
        private static final String[] MATRICES={"Engine.Owner.SystemLocalToWorld","Engine.Owner.SystemWorldToLocal",
            "Engine.Owner.SystemLocalToWorldNoScale","Engine.Owner.SystemWorldToLocalNoScale"};
        private static final String[] AXES={"Engine.Owner.SystemXAxis","Engine.Owner.SystemYAxis","Engine.Owner.SystemZAxis"};
        private final SolumVfxBirthProgram.Context source=new SolumVfxBirthProgram.Context();
        private final float[] matrix=new float[16],origin=new float[6];
        private SolumVfxFrameContext frame;
        private SolumVfxSpacePose pose;
        private boolean matrixReady,originReady,explicitMatrix;
        public void bind(SolumVfxFrameContext current,SolumVfxSpacePose owner) {
            if(current==null||owner==null||!owner.isLive())throw new IllegalStateException("VFX_FRAME_OWNER_UNAVAILABLE");
            frame=current;pose=owner;matrixReady=false;originReady=false;explicitMatrix=false;
        }
        /** Actual native component pose, copied into the same owner-value
         * adapter. No second transform convention or allocation per tick. */
        public void bind(SolumVfxFrameContext current,float[] nativeWorldMatrix) {
            if(current==null||nativeWorldMatrix==null||nativeWorldMatrix.length!=16)
                throw new IllegalStateException("VFX_NATIVE_FRAME_OWNER_UNAVAILABLE");
            for(float value:nativeWorldMatrix)if(!Float.isFinite(value))throw new IllegalStateException("VFX_NATIVE_FRAME_OWNER_NONFINITE");
            System.arraycopy(nativeWorldMatrix,0,matrix,0,16);
            frame=current;pose=null;matrixReady=false;originReady=false;explicitMatrix=true;
        }
        private SolumVfxParameterSource.Resolver delegate() {
            if(frame==null||frame.worldValues==null)throw new IllegalStateException("VFX_FRAME_WORLD_PROVIDER_UNAVAILABLE");
            return frame.worldValues;
        }
        private void origin() {
            if(!originReady) {frame.readSourceWorldOrigin(origin);originReady=true;}
        }
        private double worldOrigin(int axis) {origin();return (double)origin[axis]*2097152.0+(double)origin[axis+3];}
        private void matrices() {
            // Existing source adapter is proven for unre-based UE matrices.
            // Do not silently invent an LWC matrix convention in this seam.
            if(worldOrigin(0)!=0||worldOrigin(1)!=0||worldOrigin(2)!=0)
                throw new IllegalStateException("VFX_OWNER_MATRIX_LWC_PROFILE_UNAVAILABLE");
            transforms();
        }
        private void transforms() {
            if(matrixReady)return;
            if(!explicitMatrix) {
            matrix[0]=pose.rightX*pose.sourceRightScale;matrix[1]=pose.rightY*pose.sourceRightScale;matrix[2]=pose.rightZ*pose.sourceRightScale;matrix[3]=0;
            matrix[4]=pose.upX*pose.sourceUpScale;matrix[5]=pose.upY*pose.sourceUpScale;matrix[6]=pose.upZ*pose.sourceUpScale;matrix[7]=0;
            matrix[8]=pose.forwardX*pose.sourceForwardScale;matrix[9]=pose.forwardY*pose.sourceForwardScale;matrix[10]=pose.forwardZ*pose.sourceForwardScale;matrix[11]=0;
            matrix[12]=pose.positionX;matrix[13]=pose.positionY;matrix[14]=pose.positionZ;matrix[15]=1;
            }
            source.setCurrentOwnerFilamentTransform(matrix);matrixReady=true;
        }
        @Override public float resolve(String key,float fallback) {
            if(frame==null)throw new IllegalStateException("VFX_FRAME_BINDING_NOT_CURRENT");
            if(key.startsWith("SOLUM.View."))return billboardAxis(key);
            for(int axis=0;axis<AXES.length;axis++) {
                String prefix=AXES[axis];int at=prefix.length();
                if(key.length()!=at+2||!key.startsWith(prefix)||key.charAt(at)!='.')continue;
                int component=key.charAt(at+1)=='X'?0:key.charAt(at+1)=='Y'?1:key.charAt(at+1)=='Z'?2:-1;
                if(component<0)throw new IllegalArgumentException("VFX_OWNER_AXIS_COMPONENT");
                // UE5.1.1 SystemInstance1985-1987 uses quaternion unit axes,
                // not scaled matrix rows. Translation/LWC origin is irrelevant.
                transforms();return(float)source.ownerLocalToWorldNoScale[axis*4+component];
            }
            for(int i=0;i<MATRICES.length;i++) {
                String prefix=MATRICES[i];int at=prefix.length();
                if(key.length()!=at+4||!key.startsWith(prefix)||key.charAt(at)!='.'||key.charAt(at+1)!='M')continue;
                int row=key.charAt(at+2)-'0',column=key.charAt(at+3)-'0';
                if(row<0||row>3||column<0||column>3)throw new IllegalArgumentException("VFX_OWNER_MATRIX_COMPONENT");
                matrices();double[] values=i==0?source.ownerLocalToWorld:i==1?source.ownerWorldToLocal:i==2?source.ownerLocalToWorldNoScale:source.ownerWorldToLocalNoScale;
                float value=(float)values[row*4+column];
                if(!Float.isFinite(value))throw new IllegalStateException("VFX_OWNER_MATRIX_VALUE_NONFINITE");
                return value;
            }
            return delegate().resolve(key,fallback);
        }
        private float billboardAxis(String key) {
            boolean right=key.startsWith("SOLUM.View.Right"),up=key.startsWith("SOLUM.View.Up");
            boolean local=key.contains("Local.");
            String prefix="SOLUM.View."+(right?"Right":"Up")+(local?"Local.":"World.");
            int n=prefix.length(),lane=key.length()==n+1?"XYZ".indexOf(key.charAt(n)):-1;
            if((!right&&!up)||!key.startsWith(prefix)||lane<0)throw new IllegalArgumentException("VFX_SPRITE_VIEW_KEY");
            float fx=frame.cameraForwardX,fy=frame.cameraForwardY,fz=frame.cameraForwardZ;
            float ux=frame.cameraUpX,uy=frame.cameraUpY,uz=frame.cameraUpZ;
            float fl=(float)Math.sqrt(fx*fx+fy*fy+fz*fz);
            if(!Float.isFinite(fl)||fl<1e-6f)throw new IllegalStateException("VFX_SPRITE_VIEW_FORWARD_UNAVAILABLE");
            fx/=fl;fy/=fl;fz/=fl;
            float rx=fy*uz-fz*uy,ry=fz*ux-fx*uz,rz=fx*uy-fy*ux;
            float rl=(float)Math.sqrt(rx*rx+ry*ry+rz*rz);
            if(!Float.isFinite(rl)||rl<1e-6f)throw new IllegalStateException("VFX_SPRITE_VIEW_UP_UNAVAILABLE_OR_COLLINEAR");
            rx/=rl;ry/=rl;rz/=rl;
            float x=right?rx:ry*fz-rz*fy,y=right?ry:rz*fx-rx*fz,z=right?rz:rx*fy-ry*fx;
            if(local) {
                // Vector inverse (w=0),including nonuniform scale. Translation
                // is never applied to camera axes;no second owner convention.
                transforms();
                float a=matrix[0],b=matrix[4],c=matrix[8],d=matrix[1],e=matrix[5],f=matrix[9],g=matrix[2],h=matrix[6],i=matrix[10];
                float det=a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g);
                if(!Float.isFinite(det)||Math.abs(det)<1e-8f)throw new IllegalStateException("VFX_SPRITE_OWNER_SINGULAR");
                float result=lane==0?((e*i-f*h)*x+(c*h-b*i)*y+(b*f-c*e)*z)/det:
                    lane==1?((f*g-d*i)*x+(a*i-c*g)*y+(c*d-a*f)*z)/det:
                        ((d*h-e*g)*x+(b*g-a*h)*y+(a*e-b*d)*z)/det;
                if(!Float.isFinite(result))throw new IllegalStateException("VFX_SPRITE_LOCAL_AXIS_NONFINITE");return result;
            }
            return lane==0?x:lane==1?y:z;
        }
        @Override public int resolveInteger(String key) {return delegate().resolveInteger(key);}
        @Override public boolean resolveBoolean(String key) {return delegate().resolveBoolean(key);}
        @Override public double resolvePositionComponent(String key) {
            if(frame==null)throw new IllegalStateException("VFX_FRAME_BINDING_NOT_CURRENT");
            if(key.equals("Engine.Owner.Position.X"))return worldOrigin(0)-(double)(explicitMatrix?matrix[14]:pose.positionZ)*100.0;
            if(key.equals("Engine.Owner.Position.Y"))return worldOrigin(1)+(double)(explicitMatrix?matrix[12]:pose.positionX)*100.0;
            if(key.equals("Engine.Owner.Position.Z"))return worldOrigin(2)+(double)(explicitMatrix?matrix[13]:pose.positionY)*100.0;
            return delegate().resolvePositionComponent(key);
        }
    }

    /** UE origin represented by Filament USER world position zero. This is
     * not the particle/component location. The world owner publishes the
     * current Tile/Offset snapshot in UE axes/cm after any origin rebase. */
    private static final String[] SOURCE_WORLD_ORIGIN_KEYS = {
        "Engine.SourceWorldOrigin.Tile.X", "Engine.SourceWorldOrigin.Tile.Y",
        "Engine.SourceWorldOrigin.Tile.Z", "Engine.SourceWorldOrigin.OffsetCm.X",
        "Engine.SourceWorldOrigin.OffsetCm.Y", "Engine.SourceWorldOrigin.OffsetCm.Z"
    };

    public void readSourceWorldOrigin(float[] destination) {
        if (destination == null || destination.length != 6)
            throw new IllegalArgumentException("vfx_source_world_origin_destination_invalid");
        // Complete validation before publishing any destination value. No
        // allocation or default-zero origin on the per-frame material path.
        float tx=sourceWorldOriginValue(0),ty=sourceWorldOriginValue(1),tz=sourceWorldOriginValue(2);
        float ox=sourceWorldOriginValue(3),oy=sourceWorldOriginValue(4),oz=sourceWorldOriginValue(5);
        destination[0]=tx;destination[1]=ty;destination[2]=tz;
        destination[3]=ox;destination[4]=oy;destination[5]=oz;
    }

    private float sourceWorldOriginValue(int index) {
        String key=SOURCE_WORLD_ORIGIN_KEYS[index];
        float value=worldValues==null?Float.NaN:worldValues.resolve(key,Float.NaN);
        if (!Float.isFinite(value) || (index>=3 && Math.abs(value)>1048576.0f))
            throw new IllegalStateException("vfx_source_world_origin_unbound_or_out_of_range:"+key);
        return value;
    }

    /** Actual world's already-dilated game clock or undilated real clock.
     * These are independent current inputs, not age, renderer delta or an
     * accumulated VFX-local timer. Missing authority rejects source materials. */
    public float sourceWorldTime(boolean real) {
        String id=real?SOURCE_REAL_TIME:SOURCE_GAME_TIME;
        float time=worldValues==null?Float.NaN:worldValues.resolve(id,Float.NaN);
        if(!Float.isFinite(time) || time<0)
            throw new IllegalStateException("vfx_source_world_clock_unbound:"+id);
        return time;
    }

    /** Per-current-component Engine.DeltaTime after its source tick policy.
     * World registration publishes this value under the component's cached
     * identity. Render delta, frame age and a different component are not
     * fallback authorities. This method deliberately does not clamp it again. */
    public float sourceComponentDelta(String inputId) {
        if(inputId==null || !inputId.startsWith("Niagara.Component."))
            throw new IllegalArgumentException("vfx_source_component_clock_identity_invalid");
        float delta=worldValues==null?Float.NaN:worldValues.resolve(inputId,Float.NaN);
        if(!Float.isFinite(delta) || delta<0)
            throw new IllegalStateException("vfx_source_component_clock_unbound:"+inputId);
        return delta;
    }

    public SolumVfxFrameContext(long frameId, float deltaSeconds, boolean runtimeActive) {
        this(
            frameId, deltaSeconds, runtimeActive, null,
            0.0f, 0.0f, 0.0f,
            0.0f, 0.0f, -1.0f,
            0.0f, 0.0f, 0.0f);
    }

    public SolumVfxFrameContext(
            long frameId,
            float deltaSeconds,
            boolean runtimeActive,
            SolumVfxSceneQuery sceneQuery,
            float cameraX,
            float cameraY,
            float cameraZ,
            float cameraForwardX,
            float cameraForwardY,
            float cameraForwardZ) {
        this(
            frameId, deltaSeconds, runtimeActive, sceneQuery,
            cameraX, cameraY, cameraZ,
            cameraForwardX, cameraForwardY, cameraForwardZ,
            0.0f, 0.0f, 0.0f);
    }

    public SolumVfxFrameContext(
            long frameId,
            float deltaSeconds,
            boolean runtimeActive,
            SolumVfxSceneQuery sceneQuery,
            float cameraX,
            float cameraY,
            float cameraZ,
            float cameraForwardX,
            float cameraForwardY,
            float cameraForwardZ,
            float ambientFogR,
            float ambientFogG,
            float ambientFogB) {
        this(frameId, deltaSeconds, runtimeActive, sceneQuery, cameraX, cameraY, cameraZ,
            cameraForwardX, cameraForwardY, cameraForwardZ, ambientFogR, ambientFogG,
            ambientFogB, null);
    }

    public SolumVfxFrameContext(long frameId, float deltaSeconds, boolean runtimeActive,
            SolumVfxSceneQuery sceneQuery, float cameraX, float cameraY, float cameraZ,
            float cameraForwardX, float cameraForwardY, float cameraForwardZ,
            float ambientFogR, float ambientFogG, float ambientFogB,
            SolumVfxParameterSource.Resolver worldValues) {
        this(frameId,deltaSeconds,runtimeActive,sceneQuery,cameraX,cameraY,cameraZ,
            cameraForwardX,cameraForwardY,cameraForwardZ,
            worldValues==null?Float.NaN:worldValues.resolve("Engine.CameraUp.X",Float.NaN),
            worldValues==null?Float.NaN:worldValues.resolve("Engine.CameraUp.Y",Float.NaN),
            worldValues==null?Float.NaN:worldValues.resolve("Engine.CameraUp.Z",Float.NaN),
            ambientFogR,ambientFogG,ambientFogB,worldValues);
    }
    public SolumVfxFrameContext(long frameId,float deltaSeconds,boolean runtimeActive,
            SolumVfxSceneQuery sceneQuery,float cameraX,float cameraY,float cameraZ,
            float cameraForwardX,float cameraForwardY,float cameraForwardZ,
            float cameraUpX,float cameraUpY,float cameraUpZ,
            float ambientFogR,float ambientFogG,float ambientFogB,
            SolumVfxParameterSource.Resolver worldValues) {
        this.worldValues = worldValues;
        this.cameraUpX=cameraUpX;this.cameraUpY=cameraUpY;this.cameraUpZ=cameraUpZ;
        this.frameId = Math.max(0L, frameId);
        this.deltaSeconds = finiteDelta(deltaSeconds);
        this.runtimeActive = runtimeActive;
        this.sceneQuery = sceneQuery;
        this.cameraX = finite(cameraX);
        this.cameraY = finite(cameraY);
        this.cameraZ = finite(cameraZ);
        float length = (float)Math.sqrt(
            cameraForwardX * cameraForwardX
            + cameraForwardY * cameraForwardY
            + cameraForwardZ * cameraForwardZ);
        if (!Float.isFinite(length) || length <= 1.0e-6f) {
            this.cameraForwardX = 0.0f;
            this.cameraForwardY = 0.0f;
            this.cameraForwardZ = -1.0f;
        } else {
            this.cameraForwardX = cameraForwardX / length;
            this.cameraForwardY = cameraForwardY / length;
            this.cameraForwardZ = cameraForwardZ / length;
        }
        this.ambientFogR = finiteNonNegative(ambientFogR);
        this.ambientFogG = finiteNonNegative(ambientFogG);
        this.ambientFogB = finiteNonNegative(ambientFogB);
    }

    private static float finiteDelta(float value) {
        if (!Float.isFinite(value)) return 0.0f;
        return Math.max(0.0f, Math.min(0.1f, value));
    }

    private static float finite(float value) {
        return Float.isFinite(value) ? value : 0.0f;
    }

    private static float finiteNonNegative(float value) {
        return Float.isFinite(value) ? Math.max(0.0f, value) : 0.0f;
    }
}
