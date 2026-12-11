package com.solum.engine.uiprobe;

import android.app.Activity;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.ViewGroup;
import android.view.SurfaceView;
import android.view.MotionEvent;
import android.view.TextureView;
import android.view.Surface;
import android.graphics.SurfaceTexture;
import android.graphics.Matrix;
import android.media.MediaPlayer;
import android.content.res.AssetFileDescriptor;
import org.json.JSONObject;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.TextView;
import android.widget.ProgressBar;
import android.view.Gravity;
import android.graphics.Color;
import java.util.IdentityHashMap;
import java.util.Map;
import org.qtproject.qt.android.QtQmlStatus;
import org.qtproject.qt.android.QtQmlStatusChangeListener;
import org.qtproject.qt.android.QtQuickView;
import org.qtproject.qt.android.QtQuickViewContent;
import com.solum.engine.editor.SolumEditorOverlay;

/** Android presentation adapter packaged by the admitted engine Qt build.
 * Owns only its Qt View. Existing Activity/Filament/scene owners are untouched.
 * Caller must admit verified packaging first; a true flag is NOT runtime proof.
 */
public final class SolumQtEditorOverlay implements SolumEditorOverlay {
    public enum Mode { SOURCE, LOADING, EDITOR, CLOSED }
    public interface Observer { void receipt(String value); }
    private final Activity activity;
    private final FrameLayout root;
    private final Observer observer;
    private final boolean packagingAdmitted;
    private final SolumEditorOverlay.Callbacks callbacks;
    private final boolean engineShell;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private QtQuickView view;
    private QtQuickViewContent loadedContent;
    private Mode mode = Mode.SOURCE;
    private boolean resumed, requested, ready,presentationBlocked;
    private int hostResumeSerial;
    private boolean cleanupUnverified;
    private long epoch;
    private Runnable timeout;
    private String lastReceipt = "";
    private String snapshot = "{}";
    private boolean scenePlaying;
    private String telemetry = "{}";
    private int commandListener=-1;
    private int previewListener=-1;
    private int loadingListener=-1;
    private boolean loadingWanted,loadingFailed;
    private TextureView loadingTexture;
    private MediaPlayer loadingPlayer;
    private Surface loadingSurface;
    private FrameLayout bootstrapCover;
    private ImageView bootstrapPoster;
    private String previewId="";
    private String qmlStatus="NOT_REPORTED";
    private String lastViewState="NONE";
    private int backSerial;
    private SurfaceView sceneSurface;
    private FrameLayout.LayoutParams sourceSurfaceLayout;
    private double viewportX,viewportY,viewportWidth=1,viewportHeight=1;
    private double inputX,inputY,inputWidth=1,inputHeight=1;
    private boolean viewportActive,sceneGesture;
    private String viewportMetrics="UNAVAILABLE";
    private String viewportSubmission="UNAVAILABLE";
    private final View.OnLayoutChangeListener surfaceLayoutListener=(v,l,t,r,b,ol,ot,or,ob)->{
        if(l!=ol||t!=ot||r!=or||b!=ob)report("QT_SCENE_SURFACE_LAYOUT_ACTUAL","EXISTING_SURFACE_BOUNDS_RECORDED");
    };
    private final IdentityHashMap<View,Integer> sourceVisibility=new IdentityHashMap<>();

    public static SolumEditorOverlay create(Activity activity,FrameLayout root,SolumEditorOverlay.Callbacks callbacks) {
        return new SolumQtEditorOverlay(activity,root,true,callbacks::receipt,callbacks,true);
    }

    public SolumQtEditorOverlay(Activity activity, FrameLayout root,
            boolean packagingAdmitted, Observer observer) {
        this(activity,root,packagingAdmitted,observer,null,false);
    }
    private SolumQtEditorOverlay(Activity activity,FrameLayout root,boolean packagingAdmitted,
            Observer observer,SolumEditorOverlay.Callbacks callbacks,boolean engineShell) {
        if (activity == null || root == null) throw new IllegalArgumentException(
            "OWNER=QtEditorHost REASON_CODE=QT_HOST_NULL INPUT_STATE=CONSTRUCT"
            + " EXPECTED=ACTIVITY_AND_ROOT ACTUAL=NULL ACTION_TAKEN=NO_VIEW_CREATED");
        this.activity=activity; this.root=root; this.packagingAdmitted=packagingAdmitted;
        this.observer=observer;
        this.callbacks=callbacks;this.engineShell=engineShell;
        mainThread();
    }
    public Mode mode() { mainThread(); return mode; }
    public String lastReceipt() { mainThread(); return lastReceipt; }
    public static boolean supportedSdk(int sdk) { return sdk >= 28; }
    @Override public boolean isVisible() { mainThread(); return mode==Mode.EDITOR; }
    @Override public void setSnapshot(String json) {
        mainThread();
        if(json==null||json.length()>65536) {report("QT_SNAPSHOT_BUDGET","KEEP_PREVIOUS_SNAPSHOT");return;}
        snapshot=json;try{scenePlaying=new JSONObject(json).optBoolean("playActive",false);}catch(org.json.JSONException ignored){scenePlaying=false;}
        if(ready&&view!=null&&engineShell) {
            view.setProperty("snapshotJson",snapshot);
            if(mode==Mode.EDITOR)sourceChromeVisible(false);
        }
    }
    @Override public void navigateBack() {
        mainThread();
        if(ready&&view!=null&&engineShell)view.setProperty("backSerial",++backSerial);
    }
    @Override public void setTelemetry(String json) {
        mainThread();if(json==null||json.length()>4096)return;
        telemetry=json;if(ready&&view!=null&&engineShell)view.setProperty("telemetryJson",json);
    }

    public void open() {
        mainThread();
        if (mode==Mode.CLOSED) { report("QT_HOST_CLOSED", "KEEP_SOURCE"); return; }
        if (cleanupUnverified) { report("QT_PREVIOUS_CLEANUP_UNVERIFIED", "KEEP_SOURCE_NO_NEW_VIEW"); return; }
        if (!packagingAdmitted || !supportedSdk(Build.VERSION.SDK_INT)) {
            report(!packagingAdmitted ? "QT_PACKAGING_NOT_ADMITTED" : "QT_API_BELOW_28", "KEEP_SOURCE");
            return;
        }
        requested=true;
        // Editor intent, not transient readiness/resume, owns legacy chrome.
        sourceChromeVisible(false);
        // Initial bootstrap must register Qt's delegate and start its application
        // before Android dispatches the real Resume. Presentation remains gated.
        if (!resumed) report("QT_BOOTSTRAP_BEFORE_RESUME", "NO_VISIBLE_UI_OR_INPUT_UNTIL_RESUME_AND_READY");
        if (view!=null) { updateVisibility(); return; }
        final long generation=++epoch;
        try {
            mode=Mode.LOADING;
            qmlStatus="NOT_REPORTED";
            lastViewState="NONE";
            // Only trusted bundled content. Never a user-provided URI/library name.
            view=new QtQuickView(activity) {
                @Override public boolean dispatchTouchEvent(MotionEvent event) {
                    if(!ready || !requested || !resumed)return false;
                    // Fix the gesture owner at DOWN, including subsequent multi-touch.
                    // Coordinates enter Qt in Android pixels, not QML logical units.
                    if(event.getActionMasked()==MotionEvent.ACTION_DOWN) {
                        sceneGesture=viewportActive&&sceneSurface!=null
                            &&event.getX()>=inputX*root.getWidth()&&event.getX()<(inputX+inputWidth)*root.getWidth()
                            &&event.getY()>=inputY*root.getHeight()&&event.getY()<(inputY+inputHeight)*root.getHeight()
                            &&event.getX()>=sceneSurface.getLeft()&&event.getX()<sceneSurface.getRight()
                            &&event.getY()>=sceneSurface.getTop()&&event.getY()<sceneSurface.getBottom();
                        report("QT_INPUT_DOWN_"+(sceneGesture?"SCENE":"QT")+"_"+Math.round(event.getX())+"_"+Math.round(event.getY()),"CAPTURE_OWNER_UNTIL_UP_OR_CANCEL");
                    }
                    if(!sceneGesture)return super.dispatchTouchEvent(event);
                    MotionEvent local=MotionEvent.obtain(event);
                    local.offsetLocation(-sceneSurface.getLeft(),-sceneSurface.getTop());
                    try {sceneSurface.dispatchTouchEvent(local);}finally {local.recycle();}
                    if(event.getActionMasked()==MotionEvent.ACTION_UP||event.getActionMasked()==MotionEvent.ACTION_CANCEL)
                        sceneGesture=false;
                    return true;
                }
            };
            // Qt owns native child windows/SurfaceViews. INVISIBLE suppresses their
            // surface/window exposure, which is not a valid readiness bootstrap.
            // Keep attached/visible but transparent and non-interactive until READY.
            view.setAlpha(0f);
            view.setVisibility(View.VISIBLE);
            report("QT_VIEW_CONSTRUCTED", "TRANSPARENT_BOOTSTRAP_NO_INPUT");
            view.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
                @Override public void onViewAttachedToWindow(View v) {report("QT_VIEW_ATTACHED","WAIT_QML_READY");}
                @Override public void onViewDetachedFromWindow(View v) {report("QT_VIEW_DETACHED","SOURCE_RETAINED");}
            });
            view.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob)->{
                if(r>l && b>t && (or==ol || ob==ot))report("QT_VIEW_LAID_OUT","WAIT_QML_READY");
                if(mode==Mode.EDITOR)applyViewport();
            });
            QtQmlStatusChangeListener statusListener=new QtQmlStatusChangeListener() {
                @Override public void onStatusChanged(QtQmlStatus status) { deliver(status,generation); }
                @Override public void onStatusChanged(QtQmlStatus status, QtQuickViewContent content) {
                    deliver(status,generation);
                }
            };
            timeout=()->{
                if (generation!=epoch || ready || mode==Mode.CLOSED || view==null)return;
                QtQmlStatus actual=view.getStatus();
                if(actual==QtQmlStatus.READY || actual==QtQmlStatus.ERROR) {
                    report("QT_CALLBACK_STATE_RECONCILED","USE_PUBLIC_QML_STATUS_NOT_FALSE_TIMEOUT");
                    deliver(actual,generation);
                } else fail("QT_READY_TIMEOUT");
            };
            handler.postDelayed(timeout,15000);
            // Deprecated URI constructor intentionally avoided; use the public content API.
            // Set content BEFORE attachment: an already-running Qt delegate may
            // create its native root synchronously from onAttachedToWindow.
            loadedContent=new QtQuickViewContent() {
                @Override public String getLibraryName() { return "solum_editor_probe"; }
                @Override public String getModuleName() { return "Solum.EditorProbe"; }
                @Override public String getFilePath() {
                    return engineShell ? "qrc:/qt/qml/Solum/EditorProbe/EditorShell.qml"
                        : "qrc:/qt/qml/Solum/EditorProbe/EditorHostProbe.qml";
                }
            };
            // Qt6.11 loadContent -> attachView installs the CONTENT's listener,
            // replacing any listener previously installed directly on the View.
            loadedContent.setStatusChangeListener(statusListener);
            view.loadContent(loadedContent);
            report("QT_CONTENT_LOAD_RETURNED", "ATTACH_CONTENT_CONFIGURED_VIEW");
            root.addView(view,new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,ViewGroup.LayoutParams.MATCH_PARENT));
            syncBootstrapCover();
            report("QT_LOAD_REQUESTED_NOT_READY", "KEEP_SOURCE_UNTIL_READY");
        } catch (LinkageError | RuntimeException error) {
            fail("QT_LOAD_EXCEPTION_"+error.getClass().getSimpleName());
        }
    }
    private void deliver(QtQmlStatus status,long generation) {
        // Callback may arrive after pause, detach or another View. It owns no game state.
        handler.post(()->{
            if (generation!=epoch || mode==Mode.CLOSED || view==null) return;
            qmlStatus=status.name();
            if (status==QtQmlStatus.READY) {
                if(ready)return;
                if(engineShell) {
                    commandListener=view.connectSignalListener("commandRequested",String.class,(signal,value)->{
                        if(value==null||value.length()>4096)return;
                        handler.post(()->{
                            if(generation!=epoch||mode!=Mode.EDITOR||callbacks==null)return;
                            try {
                                JSONObject request=new JSONObject(value);
                                if("ui.viewport".equals(request.optString("op"))) {setViewport(request);return;}
                                if("graph.preview.begin".equals(request.optString("op"))) {
                                    disconnectPreview();final String token=request.getString("previewId");
                                    if(!token.matches("[A-Za-z0-9_.:-]{1,96}"))throw new IllegalArgumentException("QT_PREVIEW_ID");
                                    previewId=token;
                                    previewListener=view.connectSignalListener("previewDeltaRequested",Double.class,(name,delta)->{
                                        if(delta==null)return;
                                        handler.post(()->{if(generation==epoch&&mode==Mode.EDITOR&&resumed&&token.equals(previewId)&&callbacks!=null)
                                            try {callbacks.previewValue(token,delta);}catch(RuntimeException error){fail("QT_PREVIEW_HOST_EXCEPTION");}});
                                    });
                                } else if("graph.preview.end".equals(request.optString("op")))disconnectPreview();
                                callbacks.command(value);
                            }catch(Exception error){fail("QT_COMMAND_HOST_EXCEPTION");}
                        });
                    });
                    loadingListener=view.connectSignalListener("loadingBackdropRequested",Boolean.class,(signal,value)->{
                        handler.post(()->{
                            if(generation!=epoch||view==null)return;
                            loadingWanted=Boolean.TRUE.equals(value);syncLoadingVideo();
                        });
                    });
                    view.setProperty("snapshotJson",snapshot);
                    view.setProperty("telemetryJson",telemetry);
                    view.setProperty("androidDensity",(double)activity.getResources().getDisplayMetrics().density);
                }
                ready=true; cancelTimeout(); updateVisibility();
                republishInput(); // Also requests the actual current loading presentation state.
                if(callbacks!=null)callbacks.ready();
                report("QT_QML_READY_NOT_VISUAL_PROOF", "SHOW_ONLY_IF_RESUMED_AND_REQUESTED");
            } else if (status==QtQmlStatus.ERROR) fail("QT_QML_ERROR");
        });
    }
    public void onResume() {
        mainThread(); resumed=true;
        if (requested && view==null && mode!=Mode.CLOSED) open(); else updateVisibility();
        republishInput();
        report("QT_ANDROID_RESUMED","PRESENT_ONLY_REQUESTED_READY_VIEW");
    }
    public void onPause() { mainThread();disconnectPreview();resumed=false; updateVisibility();report("QT_ANDROID_PAUSED","NO_INPUT_OR_VISIBLE_EDITOR"); }
    public void hide() { mainThread(); requested=false; updateVisibility(); }
    public void trimHiddenView() { trimHiddenView(android.content.ComponentCallbacks2.TRIM_MEMORY_BACKGROUND); }
    @Override public void trimHiddenView(int level) {
        mainThread();
        report("QT_TRIM_LEVEL_"+level,"KEEP_REQUESTED_SESSION_AND_ACTIVE_VIEW");
        boolean severe=level>=android.content.ComponentCallbacks2.TRIM_MEMORY_BACKGROUND
            ||level==android.content.ComponentCallbacks2.TRIM_MEMORY_RUNNING_CRITICAL;
        if (mode!=Mode.CLOSED && !resumed && severe) {
            detach(); mode=Mode.SOURCE; report("QT_HIDDEN_VIEW_DETACHED", "KEEP_SOURCE_NO_PROCESS_UNLOAD_CLAIM");
            if(requested)sourceChromeVisible(false);
        }
    }
    @Override public void onConfigurationChanged() {
        mainThread();viewportActive=false;cancelSceneGesture();
        if(view!=null&&ready&&engineShell)view.setProperty("androidDensity",(double)activity.getResources().getDisplayMetrics().density);
        republishInput();
        report("QT_CONFIGURATION_CHANGED","CANCEL_OLD_INPUT_WAIT_NEW_QML_APERTURE");
    }
    @Override public void setPresentationBlocked(boolean blocked) {
        mainThread();presentationBlocked=blocked;updateVisibility();if(!blocked)republishInput();
    }
    private void republishInput(){if(ready&&view!=null&&engineShell)view.setProperty("hostResumeSerial",++hostResumeSerial);}
    private void updateVisibility() {
        if (mode==Mode.CLOSED || view==null) return;
        boolean visible=ready && requested && resumed && !presentationBlocked;
        sourceChromeVisible(!requested);
        boolean bootstrap=!ready && requested && resumed;
        view.setAlpha(visible ? 1f : 0f);
        view.setVisibility(visible || bootstrap ? View.VISIBLE : View.INVISIBLE);
        mode=visible ? Mode.EDITOR : ready ? Mode.SOURCE : Mode.LOADING;
        if(visible)applyViewport();else restoreSurface();
        syncBootstrapCover();
        syncLoadingVideo();
    }
    // Android media adapter only. Actual work/phase/progress stays in native project
    // and scene owners. No timer, fake completion, extra engine or per-frame JNI.
    private boolean canPlayLoadingVideo() {
        return engineShell&&(!ready||loadingWanted)&&requested&&resumed&&!presentationBlocked&&view!=null&&mode!=Mode.CLOSED;
    }
    // Presentation before QML READY, not another engine/load-progress owner.
    // Never admits Qt input or delays a ready picker to finish a movie.
    private void syncBootstrapCover() {
        boolean wanted=engineShell&&!ready&&requested&&resumed&&!presentationBlocked&&mode!=Mode.CLOSED;
        if(!wanted){removeBootstrapCover();return;}
        if(bootstrapCover!=null)return;
        FrameLayout cover=new FrameLayout(activity);bootstrapCover=cover;
        cover.setTag("solum.startup.cover");cover.setClickable(true);
        cover.setBackgroundColor(Color.rgb(6,16,24));
        int poster=activity.getResources().getIdentifier("solum_boot_poster","drawable",activity.getPackageName());
        int logo=activity.getResources().getIdentifier("solum_boot_logo","drawable",activity.getPackageName());
        if(poster!=0){ImageView image=new ImageView(activity);bootstrapPoster=image;image.setImageResource(poster);image.setScaleType(ImageView.ScaleType.CENTER_CROP);cover.addView(image,new FrameLayout.LayoutParams(-1,-1));}
        if(logo!=0){ImageView image=new ImageView(activity);image.setImageResource(logo);image.setScaleType(ImageView.ScaleType.FIT_CENTER);
            FrameLayout.LayoutParams layout=new FrameLayout.LayoutParams(-1,-1);layout.gravity=Gravity.CENTER;int inset=(int)(36*activity.getResources().getDisplayMetrics().density);layout.setMargins(inset,inset,inset,inset);cover.addView(image,layout);}
        TextView title=new TextView(activity);title.setText("Подготовка редактора");title.setTextColor(Color.rgb(195,218,221));title.setGravity(Gravity.CENTER);title.setTextSize(12);
        FrameLayout.LayoutParams label=new FrameLayout.LayoutParams(-1,(int)(40*activity.getResources().getDisplayMetrics().density),Gravity.BOTTOM);label.bottomMargin=(int)(48*activity.getResources().getDisplayMetrics().density);cover.addView(title,label);
        ProgressBar spinner=new ProgressBar(activity);spinner.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(Color.rgb(97,201,205)));
        int dp20=(int)(20*activity.getResources().getDisplayMetrics().density);FrameLayout.LayoutParams progress=new FrameLayout.LayoutParams(dp20,dp20,Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);progress.bottomMargin=dp20;cover.addView(spinner,progress);
        root.addView(cover,new FrameLayout.LayoutParams(-1,-1));
        report("QT_BOOTSTRAP_PRESENTATION_ATTACHED","POSTER_THEN_MEDIA_UNTIL_ACTUAL_QML_READY_NO_TIMER");
    }
    private void removeBootstrapCover(){FrameLayout old=bootstrapCover;bootstrapCover=null;bootstrapPoster=null;if(old!=null&&old.getParent()==root)root.removeView(old);}
    private void setLoadingVideoReady(boolean rendered) {
        if(view!=null&&ready&&engineShell)view.setProperty("loadingVideoReady",rendered);
    }
    private void syncLoadingVideo() {
        if(!canPlayLoadingVideo()) {stopLoadingVideo();return;}
        if(loadingTexture!=null||loadingFailed)return;
        final TextureView texture=new TextureView(activity);
        loadingTexture=texture;texture.setTag("solum.loading.video");
        texture.setOpaque(true);texture.setAlpha(0f);texture.setClickable(false);
        texture.setSurfaceTextureListener(new TextureView.SurfaceTextureListener(){
            @Override public void onSurfaceTextureAvailable(SurfaceTexture surface,int width,int height){
                if(texture==loadingTexture&&canPlayLoadingVideo())prepareLoadingVideo(surface);
            }
            @Override public void onSurfaceTextureSizeChanged(SurfaceTexture surface,int width,int height){cropLoadingVideo();}
            @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture surface){
                if(texture==loadingTexture){
                    releaseLoadingPlayer();setLoadingVideoReady(false);
                    if(bootstrapPoster!=null)bootstrapPoster.setVisibility(View.VISIBLE);
                }return true;
            }
            @Override public void onSurfaceTextureUpdated(SurfaceTexture surface){}
        });
        // TextureView avoids adding another SurfaceView z-order layer above Qt.
        int layer=bootstrapCover!=null?root.indexOfChild(bootstrapCover):root.indexOfChild(view);
        root.addView(texture,Math.max(0,layer),new FrameLayout.LayoutParams(-1,-1));
    }
    private void prepareLoadingVideo(SurfaceTexture surfaceTexture) {
        if(loadingFailed||loadingPlayer!=null||!canPlayLoadingVideo())return;
        try {
            final MediaPlayer player=new MediaPlayer();loadingPlayer=player;
            loadingSurface=new Surface(surfaceTexture);player.setSurface(loadingSurface);
            try(AssetFileDescriptor source=activity.getAssets().openFd("solum/ui/loading-loop.mp4")) {
                player.setDataSource(source.getFileDescriptor(),source.getStartOffset(),source.getLength());
            }
            player.setLooping(true);player.setVolume(0f,0f);
            player.setOnPreparedListener(prepared->{
                if(prepared!=loadingPlayer||!canPlayLoadingVideo())return;
                try {cropLoadingVideo();prepared.start();}catch(RuntimeException error){loadingVideoFailure("MEDIA_START_REJECTED");}
            });
            player.setOnVideoSizeChangedListener((changed,width,height)->{if(changed==loadingPlayer)cropLoadingVideo();});
            player.setOnInfoListener((current,what,extra)->{
                if(current==loadingPlayer&&canPlayLoadingVideo()&&what==MediaPlayer.MEDIA_INFO_VIDEO_RENDERING_START) {
                    if(bootstrapCover!=null){bootstrapCover.setBackgroundColor(Color.TRANSPARENT);if(bootstrapPoster!=null)bootstrapPoster.setVisibility(View.INVISIBLE);}
                    if(loadingTexture!=null)loadingTexture.setAlpha(1f);setLoadingVideoReady(true);
                }return false;
            });
            player.setOnErrorListener((failed,what,extra)->{if(failed==loadingPlayer)loadingVideoFailure("MEDIA_ERROR_"+what+"_"+extra);return true;});
            player.prepareAsync();
        }catch(java.io.IOException|RuntimeException error){loadingVideoFailure("MEDIA_PREPARE_"+error.getClass().getSimpleName());}
    }
    private void cropLoadingVideo() {
        if(loadingTexture==null||loadingPlayer==null||loadingTexture.getWidth()<=0||loadingTexture.getHeight()<=0)return;
        try {
            int width=loadingPlayer.getVideoWidth(),height=loadingPlayer.getVideoHeight();if(width<=0||height<=0)return;
            float ratio=(float)width/height/((float)loadingTexture.getWidth()/loadingTexture.getHeight());
            Matrix transform=new Matrix();transform.setScale(Math.max(1f,ratio),Math.max(1f,1f/ratio),loadingTexture.getWidth()/2f,loadingTexture.getHeight()/2f);
            loadingTexture.setTransform(transform);
        }catch(RuntimeException error){loadingVideoFailure("MEDIA_GEOMETRY_REJECTED");}
    }
    private void loadingVideoFailure(String reason) {
        loadingFailed=true;releaseLoadingPlayer();setLoadingVideoReady(false);
        if(bootstrapPoster!=null)bootstrapPoster.setVisibility(View.VISIBLE);
        if(loadingTexture!=null)loadingTexture.setAlpha(0f);
        report("LOADING_VIDEO_"+reason,"KEEP_STATIC_POSTER_AND_GENUINE_PROGRESS_NO_RETRY_THIS_LOAD");
    }
    private void releaseLoadingPlayer() {
        MediaPlayer old=loadingPlayer;loadingPlayer=null;
        if(old!=null)try {old.release();}catch(RuntimeException ignored){cleanupUnverified=true;}
        Surface oldSurface=loadingSurface;loadingSurface=null;if(oldSurface!=null)oldSurface.release();
    }
    private void stopLoadingVideo() {
        setLoadingVideoReady(false);releaseLoadingPlayer();
        if(bootstrapPoster!=null)bootstrapPoster.setVisibility(View.VISIBLE);
        TextureView old=loadingTexture;loadingTexture=null;
        if(old!=null&&old.getParent()==root)root.removeView(old);
        loadingFailed=false;
    }
    private void setViewport(JSONObject rect) throws org.json.JSONException {
        if(!rect.optBoolean("active",false)) {
            viewportActive=false;cancelSceneGesture();return;
        }
        double x=rect.optDouble("x",Double.NaN),y=rect.optDouble("y",Double.NaN),w=rect.optDouble("width",Double.NaN),h=rect.optDouble("height",Double.NaN);
        double ix=rect.optDouble("inputX",x),iy=rect.optDouble("inputY",y),iw=rect.optDouble("inputWidth",w),ih=rect.optDouble("inputHeight",h);
        viewportSubmission="surface:"+x+","+y+","+w+","+h+";input:"+ix+","+iy+","+iw+","+ih;
        if(!Double.isFinite(x)||!Double.isFinite(y)||!Double.isFinite(w)||!Double.isFinite(h)
            ||x<0||y<0||w<=0||h<=0||x+w>1.001||y+h>1.001) {
            rejectViewport("QT_VIEWPORT_RECT_REJECTED");return;
        }
        if(!Double.isFinite(ix)||!Double.isFinite(iy)||!Double.isFinite(iw)||!Double.isFinite(ih)
            ||iw<0||ih<0||ix<x||iy<y||ix+iw>x+w+.001||iy+ih>y+h+.001) {
            rejectViewport("QT_VIEWPORT_INPUT_RECT_REJECTED");return;
        }
        viewportX=x;viewportY=y;viewportWidth=w;viewportHeight=h;
        inputX=ix;inputY=iy;inputWidth=iw;inputHeight=ih;
        viewportMetrics="qml:"+rect.optDouble("qmlWidth",0)+"x"+rect.optDouble("qmlHeight",0)
            +",qtDpr:"+rect.optDouble("qtDpr",0)+",uiScale:"+rect.optDouble("uiScale",0);
        viewportActive=rect.optBoolean("active",false);
        if(!viewportActive)cancelSceneGesture();
        applyViewport();
    }
    private void rejectViewport(String reason) {
        viewportActive=false;cancelSceneGesture();
        report(reason,"KEEP_PREVIOUS_SURFACE_DISABLE_SCENE_INPUT_UNTIL_VALID_RECT");
    }
    private void applyViewport() {
        if(mode!=Mode.EDITOR||view==null||root.getWidth()<=0||root.getHeight()<=0)return;
        if(sceneSurface==null)for(int i=0;i<root.getChildCount();++i) {
            View child=root.getChildAt(i);
            if("solum.play.controls".equals(child.getTag())){
                if(!sourceVisibility.containsKey(child))sourceVisibility.put(child,child.getVisibility());
                child.setVisibility(scenePlaying?View.VISIBLE:View.GONE);
                if(scenePlaying)child.bringToFront();
                continue;
            }
            if(child instanceof SurfaceView&&child.getLayoutParams() instanceof FrameLayout.LayoutParams) {
                sceneSurface=(SurfaceView)child;
                sourceSurfaceLayout=new FrameLayout.LayoutParams((FrameLayout.LayoutParams)child.getLayoutParams());
                sceneSurface.addOnLayoutChangeListener(surfaceLayoutListener);break;
            }
        }
        if(sceneSurface==null)return;
        int left=(int)Math.round(viewportX*root.getWidth()),top=(int)Math.round(viewportY*root.getHeight());
        int width=Math.max(1,Math.min(root.getWidth()-left,(int)Math.round(viewportWidth*root.getWidth())));
        int height=Math.max(1,Math.min(root.getHeight()-top,(int)Math.round(viewportHeight*root.getHeight())));
        FrameLayout.LayoutParams current=(FrameLayout.LayoutParams)sceneSurface.getLayoutParams();
        if(current.width==width&&current.height==height&&current.leftMargin==left&&current.topMargin==top)return;
        cancelSceneGesture();
        FrameLayout.LayoutParams next=new FrameLayout.LayoutParams(width,height);
        next.leftMargin=left;next.topMargin=top;sceneSurface.setLayoutParams(next);
        // Existing UiHelper.onResized updates Filament viewport/camera aspect.
        report("QT_VIEWPORT_LAYOUT_APPLIED","EXISTING_FILAMENT_SURFACE_RESIZED");
    }
    private void restoreSurface() {
        cancelSceneGesture();
        if(sceneSurface!=null) {
            sceneSurface.removeOnLayoutChangeListener(surfaceLayoutListener);
            if(sourceSurfaceLayout!=null)sceneSurface.setLayoutParams(sourceSurfaceLayout);
        }
        sceneSurface=null;sourceSurfaceLayout=null;
    }
    private void cancelSceneGesture() {
        if(sceneGesture&&sceneSurface!=null) {
            long now=android.os.SystemClock.uptimeMillis();
            MotionEvent cancel=MotionEvent.obtain(now,now,MotionEvent.ACTION_CANCEL,0,0,0);
            try {sceneSurface.dispatchTouchEvent(cancel);}finally {cancel.recycle();}
        }
        sceneGesture=false;
    }
    private void fail(String reason) {
        // Capture actual view admission before detach destroys the evidence.
        lastViewState=viewState();
        requested=false; detach(); mode=Mode.SOURCE; report(reason,"DETACH_OWN_VIEW_KEEP_SOURCE");
    }
    private void cancelTimeout() {
        if (timeout!=null) { handler.removeCallbacks(timeout); timeout=null; }
    }
    private void detach() {
        disconnectPreview();
        loadingWanted=false;stopLoadingVideo();
        removeBootstrapCover();
        restoreSurface();
        sourceChromeVisible(true);
        ++epoch; cancelTimeout(); ready=false;
        QtQuickView old=view; view=null;
        if(loadedContent!=null) {
            try {loadedContent.setStatusChangeListener(null);}
            catch(LinkageError|RuntimeException error) {cleanupUnverified=true;}
            loadedContent=null;
        }
        if (old!=null) {
            if(loadingListener>=0){
                try {old.disconnectSignalListener(loadingListener);}catch(LinkageError|RuntimeException error){cleanupUnverified=true;}
                loadingListener=-1;
            }
            if(commandListener>=0) {
                try {old.disconnectSignalListener(commandListener);}catch(LinkageError|RuntimeException error){cleanupUnverified=true;}
                commandListener=-1;
            }
            try { old.setVisibility(View.INVISIBLE); }
            catch (LinkageError | RuntimeException error) { cleanupUnverified=true; }
            try { old.setStatusChangeListener(null); }
            catch (LinkageError | RuntimeException error) { cleanupUnverified=true; }
            try { if (old.getParent()==root) root.removeView(old); }
            catch (LinkageError | RuntimeException error) { cleanupUnverified=true; }
        }
        // Qt's embedded delegate owns window teardown; do not quit the process/global Qt app.
    }
    private void disconnectPreview() {
        previewId="";
        if(view!=null&&previewListener>=0)try {view.disconnectSignalListener(previewListener);}
            catch(LinkageError|RuntimeException error){cleanupUnverified=true;}
        previewListener=-1;
    }
    @Override public void close() {
        mainThread();
        if (mode==Mode.CLOSED) return;
        requested=false; detach(); mode=Mode.CLOSED; report("QT_HOST_CLOSED","DETACH_OWN_VIEW_KEEP_SOURCE");
    }
    private static void mainThread() {
        if (Looper.myLooper()!=Looper.getMainLooper())
            throw new IllegalStateException("OWNER=QtEditorHost REASON_CODE=QT_WRONG_THREAD"
                + " INPUT_STATE=VIEW_OPERATION EXPECTED=ANDROID_MAIN ACTUAL=OTHER_THREAD ACTION_TAKEN=NO_MUTATION");
    }
    private String viewState() {
        if(view==null)return lastViewState;
        String status;
        try {status=String.valueOf(view.getStatus());} catch(LinkageError|RuntimeException e) {status="UNAVAILABLE_"+e.getClass().getSimpleName();}
        return view.getWidth()+"x"+view.getHeight()+";shown:"+view.isShown()
            +";attached:"+view.isAttachedToWindow()+";visibility:"+view.getVisibility()
            +";alpha:"+view.getAlpha()+";children:"+view.getChildCount()+";publicQmlStatus:"+status;
    }
    private void sourceChromeVisible(boolean visible) {
        if(visible) {
            for(Map.Entry<View,Integer> entry:sourceVisibility.entrySet())
                if(entry.getKey().getParent()==root)entry.getKey().setVisibility(entry.getValue());
            sourceVisibility.clear();return;
        }
        // Android chrome draws above SurfaceViews even when the Qt View was added last.
        // Hide only sibling controls after READY. Keep Filament's SurfaceView attached:
        // no surface destruction, renderer replacement, or simulation pause.
        for(int i=0;i<root.getChildCount();++i) {
            View child=root.getChildAt(i);
            if(child==view || child instanceof SurfaceView || "solum.startup.cover".equals(child.getTag()) || "solum.loading.video".equals(child.getTag()))continue;
            if(!sourceVisibility.containsKey(child))sourceVisibility.put(child,child.getVisibility());
            child.setVisibility(View.INVISIBLE);
        }
    }
    private void report(String reason,String action) {
        lastReceipt="OWNER=QtEditorHost REASON_CODE="+reason+" INPUT_STATE=sdk:"+Build.VERSION.SDK_INT
            +";mode:"+mode+";qml:"+qmlStatus+";resumed:"+resumed
            +";requested:"+requested+";view:"+viewState()
            +";density:"+activity.getResources().getDisplayMetrics().density
            +";viewportMetrics:"+viewportMetrics
            +";viewportSubmission:"+viewportSubmission
            +";viewport:"+viewportX+","+viewportY+","+viewportWidth+","+viewportHeight+";viewportInput:"+viewportActive
            +";sceneSurface:"+(sceneSurface==null?"UNAVAILABLE":sceneSurface.getLeft()+","+sceneSurface.getTop()
                +","+sceneSurface.getWidth()+","+sceneSurface.getHeight())
            +" EXPECTED="+(reason.startsWith("QT_VIEWPORT")?"FINITE_CONTAINED_NORMALIZED_SURFACE_AND_INPUT_RECTS":"ADMITTED_READY_QT_VIEW")+" ACTUAL="+mode
            +(cleanupUnverified ? ";cleanup:UNVERIFIED" : "")+" ACTION_TAKEN="+action;
        android.util.Log.i("SolumQtEditor",lastReceipt);
        if (observer!=null) {
            try { observer.receipt(lastReceipt); } catch (RuntimeException ignored) {
                // Optional telemetry cannot break fallback. Owner can still read lastReceipt().
            }
        }
    }
}
