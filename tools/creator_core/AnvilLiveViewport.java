package com.solum.engine.creator;

import android.graphics.Bitmap;
import android.os.Handler;
import android.os.HandlerThread;
import com.google.android.filament.*;
import com.google.android.filament.gltfio.*;
import java.io.*;
import java.nio.ByteBuffer;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.JSONArray;
import org.json.JSONObject;

/** Offscreen adapter. The document, operations and identity all belong to C++/MCP. */
public final class AnvilLiveViewport {
    private static final int W = 1280, H = 720;
    private final Engine engine;
    private final Scene scene;
    private final EntityManager em;
    private final AssetLoader loader;
    private final ResourceLoader resources;
    private final UbershaderProvider materials;
    private final Renderer renderer;
    private final View view;
    private final SwapChain swap;
    private final IndirectLight sky;
    private final int sun, cameraId;
    private final HandlerThread handlerThread = new HandlerThread("AnvilReadback");
    private final Handler handler;
    private final ByteBuffer rgba = ByteBuffer.allocateDirect(W*H*4);
    private final int[] argb = new int[W*H];
    private final Bitmap bitmap = Bitmap.createBitmap(W,H,Bitmap.Config.ARGB_8888);
    private final Map<String,Integer> baseEntities = new HashMap<>();
    private final Map<String,FilamentAsset> replacements = new HashMap<>();
    private final Set<String> visible = new HashSet<>();
    private FilamentAsset base;

    private AnvilLiveViewport() {
        Filament.init();
        engine=Engine.create(Engine.Backend.VULKAN);
        if(engine.getBackend()!=Engine.Backend.VULKAN) throw new IllegalStateException("ANVIL_PREVIEW_NOT_VULKAN");
        Gltfio.init();
        em=EntityManager.get();
        scene=engine.createScene();
        materials=new UbershaderProvider(engine);
        loader=new AssetLoader(engine,materials,em);
        resources=new ResourceLoader(engine,true);
        sky=new IndirectLight.Builder().irradiance(1,new float[]{.88f,.91f,1.f})
            .intensity(33000).build(engine);
        scene.setIndirectLight(sky);
        sun=em.create();
        LightManager.ShadowOptions shadow=new LightManager.ShadowOptions();
        shadow.mapSize=1024;shadow.shadowFar=194;
        new LightManager.Builder(LightManager.Type.DIRECTIONAL).shadowOptions(shadow)
            .direction(.59f,-.72f,-.38f).color(1,.91f,.80f).intensity(86500)
            .castShadows(true).build(engine,sun);
        scene.addEntity(sun);
        cameraId=em.create();
        Camera camera=engine.createCamera(cameraId);
        camera.setProjection(40,(double)W/H,.5,340,Camera.Fov.VERTICAL);
        camera.lookAt(52,43,84,-1,1,2,0,1,0);
        camera.setExposure(13,1/100f,120);
        view=engine.createView();view.setScene(scene);view.setCamera(camera);
        view.setViewport(new Viewport(0,0,W,H));view.setAntiAliasing(View.AntiAliasing.FXAA);
        view.setShadowingEnabled(true);
        renderer=engine.createRenderer();
        Renderer.ClearOptions clear=new Renderer.ClearOptions();
        clear.clear=true;clear.clearColor=new float[]{.22f,.28f,.33f,1.f};
        renderer.setClearOptions(clear);
        swap=engine.createSwapChain(W,H,SwapChainFlags.CONFIG_READABLE);
        handlerThread.start(); handler=new Handler(handlerThread.getLooper());
    }

    private FilamentAsset load(Path p) throws IOException {
        long length=Files.size(p);
        if(length<=0||length>8*1024*1024) throw new IOException("ANVIL_PREVIEW_GLB_BUDGET");
        ByteBuffer bytes=ByteBuffer.allocateDirect((int)length);
        bytes.put(Files.readAllBytes(p)).flip();
        FilamentAsset asset=loader.createAsset(bytes);
        if(asset==null) throw new IOException("ANVIL_PREVIEW_GLB_REJECTED");
        try {
            resources.loadResources(asset);
            asset.releaseSourceData();
            RenderableManager rm=engine.getRenderableManager();
            for(int entity:asset.getEntities()) {
                int i=rm.getInstance(entity);
                if(i!=0) {rm.setCastShadows(i,true);rm.setReceiveShadows(i,true);}
            }
            return asset;
        } catch(RuntimeException failure) {
            loader.destroyAsset(asset);throw failure;
        }
    }

    private Map<String,Integer> renderables(FilamentAsset asset) throws IOException {
        Map<String,Integer> found=new HashMap<>();
        for(int entity:asset.getEntities()) if(engine.getRenderableManager().getInstance(entity)!=0) {
            String name=asset.getName(entity);
            if(name==null||!name.matches("entity:[0-9a-f-]{36}")||found.put(name,entity)!=null)
                throw new IOException("ANVIL_PREVIEW_ENTITY_NAME");
        }
        if(found.isEmpty()||found.size()>64) throw new IOException("ANVIL_PREVIEW_ENTITY_BUDGET");
        return found;
    }

    private void open(Path file) throws IOException {
        if(base!=null) throw new IOException("ANVIL_PREVIEW_OPEN_TWICE");
        base=load(file);baseEntities.putAll(renderables(base));
        for(int entity:baseEntities.values()) scene.addEntity(entity);
        visible.addAll(baseEntities.keySet());
    }

    private int apply(Path work,JSONObject command) throws Exception {
        Map<String,FilamentAsset> staged=new LinkedHashMap<>();
        JSONArray up=command.getJSONArray("upsert"),remove=command.getJSONArray("remove");
        if(up.length()+remove.length()>24) throw new IOException("ANVIL_PREVIEW_DELTA_BUDGET");
        try {
            for(int i=0;i<up.length();i++) {
                JSONObject item=up.getJSONObject(i);
                String name=item.getString("id"),file=item.getString("file");
                if(!file.matches("delta_[0-9]{1,2}\\.glb")||staged.containsKey(name))
                    throw new IOException("ANVIL_PREVIEW_DELTA_FILE");
                FilamentAsset a=load(work.resolve(file));
                staged.put(name,a);
                if(!renderables(a).keySet().equals(Collections.singleton(name)))
                    throw new IOException("ANVIL_PREVIEW_DELTA_NAME");
            }
            Set<String> deleted=new HashSet<>();
            for(int i=0;i<remove.length();i++) {
                String id=remove.getString(i);
                if(!visible.contains(id)||staged.containsKey(id)||!deleted.add(id))
                    throw new IOException("ANVIL_PREVIEW_REMOVE_ID");
            }
            Set<String> next=new HashSet<>(visible);
            next.removeAll(deleted);next.addAll(staged.keySet());
            if(next.isEmpty()||next.size()>64) throw new IOException("ANVIL_PREVIEW_ENTITY_BUDGET");
            for(String id:deleted) hide(id);
            for(Map.Entry<String,FilamentAsset> e:staged.entrySet()) {
                hide(e.getKey());
                scene.addEntities(e.getValue().getEntities());
                replacements.put(e.getKey(),e.getValue());
            }
            visible.clear();visible.addAll(next);staged.clear();
            return up.length();
        } finally {
            for(FilamentAsset asset:staged.values()) loader.destroyAsset(asset);
        }
    }

    private void hide(String id) {
        FilamentAsset old=replacements.remove(id);
        if(old!=null){scene.removeEntities(old.getEntities());loader.destroyAsset(old);}
        Integer original=baseEntities.get(id);
        if(original!=null) scene.remove(original);
    }

    private long capture(Path file) throws Exception {
        long start=System.nanoTime();
        long deadline=start+3_000_000_000L;
        rgba.clear();
        while(!renderer.beginFrame(swap,System.nanoTime())) {
            if(System.nanoTime()>=deadline) throw new IOException("ANVIL_PREVIEW_FRAME_REFUSED");
            Thread.sleep(4);
        }
        CountDownLatch done=new CountDownLatch(1);
        renderer.render(view);
        renderer.readPixels(0,0,W,H,new Texture.PixelBufferDescriptor(rgba,Texture.Format.RGBA,
            Texture.Type.UBYTE,1,0,0,0,handler,done::countDown));
        renderer.endFrame();engine.flushAndWait();
        if(!done.await(8,TimeUnit.SECONDS)) throw new IOException("ANVIL_PREVIEW_READBACK_TIMEOUT");
        rgba.rewind();
        for(int i=0;i<argb.length;i++) {
            int r=rgba.get()&255,g=rgba.get()&255,b=rgba.get()&255;rgba.get();
            argb[i]=0xff000000|r<<16|g<<8|b;
        }
        bitmap.setPixels(argb,0,W,0,0,W,H);
        try(OutputStream out=Files.newOutputStream(file)) {
            if(!bitmap.compress(Bitmap.CompressFormat.PNG,100,out)) throw new IOException("ANVIL_PREVIEW_PNG");
        }
        return TimeUnit.NANOSECONDS.toMillis(System.nanoTime()-start);
    }

    private void close() throws Exception {
        engine.flushAndWait();
        handlerThread.quitSafely();handlerThread.join(2000);bitmap.recycle();
        for(String id:new HashSet<>(visible)) hide(id);
        if(base!=null) loader.destroyAsset(base);
        resources.destroy();loader.destroy();materials.destroyMaterials();materials.destroy();
        engine.destroyView(view);engine.destroyRenderer(renderer);engine.destroySwapChain(swap);
        scene.setIndirectLight(null);engine.destroyIndirectLight(sky);
        engine.destroyEntity(sun);em.destroy(sun);
        engine.destroyCameraComponent(cameraId);em.destroy(cameraId);
        engine.destroyScene(scene);engine.destroy();
    }

    public static void main(String[] args) throws Exception {
        if(args.length!=1) throw new IllegalArgumentException("ANVIL_PREVIEW_ARGS");
        Path work=Paths.get(args[0]);
        AnvilLiveViewport session=new AnvilLiveViewport();
        ExecutorService reader=Executors.newSingleThreadExecutor(r->{Thread t=new Thread(r);t.setDaemon(true);return t;});
        BufferedReader stdin=new BufferedReader(new InputStreamReader(System.in));
        try {
            for(int seq=0;seq<12;seq++) {
                String message;
                try { message=reader.submit(stdin::readLine).get(120,TimeUnit.SECONDS); }
                catch(TimeoutException idle){break;}
                if(message==null||message.equals("CLOSE")) break;
                if(!message.equals(seq==0?"OPEN":"APPLY")) throw new IOException("ANVIL_PREVIEW_PROTOCOL");
                int loaded;
                if(seq==0) {session.open(work.resolve("base.glb"));loaded=session.visible.size();}
                else {
                    Path manifest=work.resolve("delta.json");
                    if(Files.size(manifest)>16384) throw new IOException("ANVIL_PREVIEW_MANIFEST_BUDGET");
                    loaded=session.apply(work,new JSONObject(new String(Files.readAllBytes(manifest),"UTF-8")));
                }
                long ms=session.capture(work.resolve("pending.png"));
                System.out.println("ANVIL_PREVIEW_OK "+seq+" "+loaded+" "+session.visible.size()+" "+ms);
                System.out.flush();
            }
        } finally {reader.shutdownNow();session.close();}
    }
}
