package com.solum.engine.vfx;

import com.google.android.filament.Engine;
import com.google.android.filament.Renderer;

/** Native UI only. Caller applies intents through its canonical authoring session.
 * All calls belong to the Engine owner thread. Close before destroying Engine.
 * Library loading/availability is explicit: no automatic production activation.
 */
public final class SolumVfxNativeStudio implements AutoCloseable {
    private long handle;
    private final Thread owner = Thread.currentThread();
    public SolumVfxNativeStudio(Engine engine) {
        if (engine == null) throw new IllegalArgumentException("STUDIO_UI_ENGINE_REQUIRED");
        handle = nCreate(engine.getNativeObject());
        if (handle == 0) throw new IllegalStateException("STUDIO_UI_CREATE_FAILED");
    }
    private void check() {
        if (Thread.currentThread() != owner) throw new IllegalStateException("STUDIO_UI_OWNER_THREAD");
        if (handle == 0) throw new IllegalStateException("STUDIO_UI_CLOSED");
    }
    /** values per node: x,y,current,min,max. IDs are authoritative stable graph IDs. */
    public void snapshot(int revision, String[] ids, String[] labels, int[] types,
            float[] values, int[] links) {
        // Legacy diagnostic descriptors only. Product graph clients supply the
        // real per-pin overload below; never infer schema pins from UI geometry.
        String[] pinIds=new String[ids.length*2],pinLabels=new String[ids.length*2];
        int[] pinInfo=new int[ids.length*8],edges=new int[links.length];
        for(int i=0;i<ids.length;i++)for(int d=0;d<2;d++) {
            int p=i*2+d;pinIds[p]=ids[i]+(d==0?".legacy_input":".out");pinLabels[p]="";
            pinInfo[p*4]=i;pinInfo[p*4+1]=types[i];pinInfo[p*4+2]=d;pinInfo[p*4+3]=0;
        }
        for(int i=0;i<links.length;i++)edges[i]=links[i]*2+(i%2==0?1:0);
        snapshot(revision,ids,labels,types,values,edges,pinIds,pinLabels,pinInfo);
    }
    /** pinInfo per pin: node index,color type,input0/output1,row. links index pins. */
    public void snapshot(int revision,String[] ids,String[] labels,int[] types,float[] values,
            int[] links,String[] pinIds,String[] pinLabels,int[] pinInfo) {
        check();nSnapshot(handle,revision,ids,labels,types,values,links,pinIds,pinLabels,pinInfo);
    }
    public void status(int revision,String message,boolean rejected) {check();nStatus(handle,revision,message,rejected);}
    public void pointer(float x, float y, boolean down) { check(); nInput(handle,x,y,down); }
    /** Call inside existing accepted frame AFTER world View, BEFORE endFrame. */
    public void render(Renderer renderer, int width, int height, float deltaSeconds) {
        check(); nRender(handle,renderer.getNativeObject(),width,height,deltaSeconds);
    }
    /** code,revision,index,value,other. Value/reset index nodes; link indexes source/target pins.
     * Codes1..8: value/link/reset/reserved/restart/undo/redo/save;9=node,x,y layout release.
     * Reject stale intents. Layout does not mutate particle transforms.
     */
    public float[] takeAction() { check(); return nTakeAction(handle); }
    @Override public void close() {
        if (Thread.currentThread()!=owner) throw new IllegalStateException("STUDIO_UI_OWNER_THREAD");
        if(handle!=0) {nClose(handle);handle=0;}
    }
    private static native long nCreate(long engine);
    private static native void nClose(long handle);
    private static native void nSnapshot(long handle,int revision,String[] ids,String[] labels,
            int[] types,float[] values,int[] links,String[] pinIds,String[] pinLabels,int[] pinInfo);
    private static native void nStatus(long handle,int revision,String message,boolean rejected);
    private static native void nInput(long handle,float x,float y,boolean down);
    private static native void nRender(long handle,long renderer,int width,int height,float dt);
    private static native float[] nTakeAction(long handle);
}
