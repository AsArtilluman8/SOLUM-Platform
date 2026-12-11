package com.solum.engine.vfx;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Handler;
import android.os.HandlerThread;
import com.google.android.filament.*;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.ShortBuffer;
import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.json.JSONArray;
import org.json.JSONObject;

/** Current full-res Structure depth input gate; not a complete Warrior effect. */
public final class SolumVfxDepthFadePhysicalProof {
    private static final int WIDTH = 512, HEIGHT = 512;

    private static final class Quad {
        final int entity;
        final VertexBuffer vertices;
        final IndexBuffer indices;
        final TransformManager transforms;
        final int transform;
        Quad(Engine engine, Scene scene, MaterialInstance material, boolean slanted) {
            this(engine,scene,material,slanted,false);
        }
        Quad(Engine engine, Scene scene, MaterialInstance material, boolean slanted,boolean reversed) {
            entity = EntityManager.get().create();
            transforms = engine.getTransformManager();
            transform = transforms.create(entity);
            vertices = new VertexBuffer.Builder().vertexCount(4).bufferCount(1)
                .attribute(VertexBuffer.VertexAttribute.POSITION, 0,
                    VertexBuffer.AttributeType.FLOAT3, 0, 68)
                .attribute(VertexBuffer.VertexAttribute.TANGENTS, 0,
                    VertexBuffer.AttributeType.FLOAT4, 12, 68)
                .attribute(VertexBuffer.VertexAttribute.UV0, 0,
                    VertexBuffer.AttributeType.FLOAT2, 28, 68)
                .attribute(VertexBuffer.VertexAttribute.COLOR, 0,
                    VertexBuffer.AttributeType.FLOAT4, 36, 68)
                .attribute(VertexBuffer.VertexAttribute.CUSTOM2, 0,
                    VertexBuffer.AttributeType.FLOAT4, 52, 68)
                .build(engine);
            FloatBuffer data = ByteBuffer.allocateDirect(4 * 68)
                .order(ByteOrder.nativeOrder()).asFloatBuffer();
            for (int i = 0; i < 4; i++) {
                boolean left = i == 0 || i == 3;
                float x = left ? -1.15f : 1.15f;
                float y = i < 2 ? -0.62f : 0.62f;
                float z = slanted ? (left ? 0.04f : 1.0f) : 0.0f;
                data.put(x).put(y).put(z);
                data.put(0).put(0).put(0).put(1);
                data.put(left ? 0 : 1).put(i < 2 ? 0 : 1);
                data.put(1).put(1).put(1).put(1);
                data.put(0.5f).put(0).put(0).put(0);
            }
            data.flip();
            vertices.setBufferAt(engine, 0, data);
            indices = new IndexBuffer.Builder().indexCount(6)
                .bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
            ShortBuffer ids = ByteBuffer.allocateDirect(12)
                .order(ByteOrder.nativeOrder()).asShortBuffer();
            ids.put(reversed?new short[]{0,2,1,2,0,3}:new short[]{0, 1, 2, 2, 3, 0}).flip();
            indices.setBuffer(engine, ids);
            new RenderableManager.Builder(1)
                .geometry(0, RenderableManager.PrimitiveType.TRIANGLES, vertices, indices)
                .material(0, material)
                .boundingBox(new Box(0, 0, slanted ? .52f : 0,
                    1.16f, .63f, slanted ? .5f : .01f))
                .culling(false).castShadows(false).receiveShadows(false)
                .build(engine, entity);
            scene.addEntity(entity);
        }
        void setZ(float z) {
            transforms.setTransform(transform, new float[]{
                1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, z, 1});
        }
        void destroy(Engine engine, Scene scene) {
            scene.removeEntity(entity);
            engine.destroyEntity(entity);
            EntityManager.get().destroy(entity);
            engine.destroyVertexBuffer(vertices);
            engine.destroyIndexBuffer(indices);
        }
    }

    private static Material loadMaterial(Engine engine, String path) throws Exception {
        byte[] bytes = Files.readAllBytes(new File(path).toPath());
        ByteBuffer payload = ByteBuffer.allocateDirect(bytes.length)
            .order(ByteOrder.nativeOrder());
        payload.put(bytes).flip();
        return new Material.Builder().payload(payload, bytes.length).build(engine);
    }

    private static byte[] verifiedFile(JSONObject identity) throws Exception {
        byte[] bytes = Files.readAllBytes(new File(identity.getString("path")).toPath());
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(bytes);
        StringBuilder hash = new StringBuilder();
        for (byte value : digest) hash.append(String.format("%02x", value & 255));
        if (!hash.toString().equals(identity.getString("sha256")))
            throw new IllegalArgumentException("IMPORTED_BINDING_SHA_MISMATCH");
        return bytes;
    }

    private static Texture loadImportedTexture(Engine engine, JSONObject identity) throws Exception {
        if("TSF_G16".equals(identity.getString("source_format"))) {
            if(!"R32F_NPY".equals(identity.optString("transport_format"))
                    || !"LINEAR_DATA".equals(identity.getString("color_space")))
                throw new IllegalArgumentException("IMPORTED_G16_PRECISION_TRANSPORT_REQUIRED");
            ByteBuffer pixels=SolumVfxHalfFloatTexture.decodeFloat32Red(verifiedFile(identity),
                identity.getInt("width"),identity.getInt("height"));
            Texture texture=new Texture.Builder().width(identity.getInt("width")).height(identity.getInt("height"))
                .levels(1).sampler(Texture.Sampler.SAMPLER_2D).format(Texture.InternalFormat.R32F)
                .usage(Texture.Usage.SAMPLEABLE|Texture.Usage.UPLOADABLE).build(engine);
            try {
                texture.setImage(engine,0,new Texture.PixelBufferDescriptor(pixels,Texture.Format.R,Texture.Type.FLOAT,1));
                return texture;
            }catch(RuntimeException failure){engine.destroyTexture(texture);throw failure;}
        }
        if (!"TSF_G8".equals(identity.getString("source_format"))
                && !"TSF_BGRA8".equals(identity.getString("source_format")))
            throw new IllegalArgumentException("IMPORTED_BINDING_TEXTURE_TRANSPORT_UNSUPPORTED");
        byte[] bytes = verifiedFile(identity);
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inScaled = false;
        Bitmap bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.length, options);
        if (bitmap == null || bitmap.getWidth() != identity.getInt("width")
                || bitmap.getHeight() != identity.getInt("height"))
            throw new IllegalArgumentException("IMPORTED_BINDING_TEXTURE_DIMENSIONS");
        try {
            int[] argb = new int[bitmap.getWidth() * bitmap.getHeight()];
            bitmap.getPixels(argb, 0, bitmap.getWidth(), 0, 0,
                bitmap.getWidth(), bitmap.getHeight());
            ByteBuffer rgba = ByteBuffer.allocateDirect(argb.length * 4);
            for (int pixel : argb) rgba.put((byte)(pixel >> 16)).put((byte)(pixel >> 8))
                .put((byte)pixel).put((byte)(pixel >>> 24));
            rgba.flip();
            Texture.InternalFormat format = "SRGB_COLOR".equals(identity.getString("color_space"))
                ? Texture.InternalFormat.SRGB8_A8 : Texture.InternalFormat.RGBA8;
            Texture texture = new Texture.Builder().width(bitmap.getWidth()).height(bitmap.getHeight())
                .levels(1).sampler(Texture.Sampler.SAMPLER_2D).format(format)
                .usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE).build(engine);
            try {
                texture.setImage(engine, 0, new Texture.PixelBufferDescriptor(
                    rgba, Texture.Format.RGBA, Texture.Type.UBYTE, 1));
                return texture;
            } catch (RuntimeException failure) {
                engine.destroyTexture(texture);
                throw failure;
            }
        } finally { bitmap.recycle(); }
    }

    private static Texture solidWhiteTexture(Engine engine) {
        Texture texture = new Texture.Builder().width(1).height(1).levels(1)
            .sampler(Texture.Sampler.SAMPLER_2D).format(Texture.InternalFormat.SRGB8_A8)
            .usage(Texture.Usage.SAMPLEABLE | Texture.Usage.UPLOADABLE).build(engine);
        ByteBuffer pixel = ByteBuffer.allocateDirect(4).put(new byte[]{-1, -1, -1, -1});
        pixel.flip();
        texture.setImage(engine, 0, new Texture.PixelBufferDescriptor(
            pixel, Texture.Format.RGBA, Texture.Type.UBYTE, 1));
        return texture;
    }

    private static int[] frame(Engine engine, Renderer renderer, View view,
            SwapChain swap, Handler readback, File image) throws Exception {
        return frame(engine,renderer,view,swap,readback,image,image!=null);
    }
    private static int[] frame(Engine engine, Renderer renderer, View view,
            SwapChain swap, Handler readback, File image,boolean capturePixels) throws Exception {
        boolean started = false;
        for (int attempt = 0; attempt < 8; attempt++) {
            if (renderer.beginFrame(swap, System.nanoTime())) {
                started = true;
                break;
            }
            Thread.sleep(4L);
        }
        if (!started) throw new IllegalStateException("DEPTH_PROOF_FRAME_REJECTED");
        renderer.render(view);
        ByteBuffer pixels = null;
        CountDownLatch done = null;
        if (capturePixels) {
            pixels = ByteBuffer.allocateDirect(WIDTH * HEIGHT * 4);
            done = new CountDownLatch(1);
            renderer.readPixels(0, 0, WIDTH, HEIGHT,
                new Texture.PixelBufferDescriptor(pixels, Texture.Format.RGBA,
                    Texture.Type.UBYTE, 1, 0, 0, 0, readback, done::countDown));
        }
        renderer.endFrame();
        engine.flushAndWait();
        if (!capturePixels) return null;
        if (!done.await(10, TimeUnit.SECONDS))
            throw new IllegalStateException("DEPTH_PROOF_READBACK_TIMEOUT");
        pixels.rewind();
        int[] argb = new int[WIDTH * HEIGHT];
        for (int i = 0; i < argb.length; i++) {
            int r = pixels.get() & 255, g = pixels.get() & 255;
            int b = pixels.get() & 255, a = pixels.get() & 255;
            argb[i] = a << 24 | r << 16 | g << 8 | b;
        }
        if(image==null)return argb; // Numeric proof, no extra raw screenshots.
        Bitmap bitmap = Bitmap.createBitmap(argb, WIDTH, HEIGHT, Bitmap.Config.ARGB_8888);
        try (FileOutputStream out = new FileOutputStream(image)) {
            if (!bitmap.compress(Bitmap.CompressFormat.PNG, 100, out))
                throw new IllegalStateException("DEPTH_PROOF_PNG_WRITE_FAILED");
        }
        bitmap.recycle();
        // Coverage regions are fixed, away from projected silhouette edges.
        float near = redExcess(argb, 165, 240, 195, 272);
        float far = redExcess(argb, 316, 240, 346, 272);
        System.out.println("DEPTH_PROOF_IMAGE=" + image.getName()
            + " NEAR_RED_EXCESS=" + near + " FAR_RED_EXCESS=" + far);
        return argb;
    }

    private static float redExcess(int[] argb, int x0, int y0, int x1, int y1) {
        long sum = 0;
        for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) {
            int rgb = argb[y * WIDTH + x];
            sum += ((rgb >> 16) & 255) - ((rgb >> 8) & 255);
        }
        return sum / (float)((x1 - x0) * (y1 - y0));
    }

    private static void stage(Engine engine, Renderer renderer, View view, SwapChain swap,
            Handler readback, RenderableManager renderables, int instance,
            MaterialInstance material, boolean depth, File output, String name)
            throws Exception {
        renderables.setMaterialInstanceAt(instance, 0, material);
        view.setSolumVfxSceneDepthEnabled(depth);
        if (view.isSolumVfxSceneDepthEnabled() != depth)
            throw new IllegalStateException("DEPTH_PROOF_VIEW_STATE_MISMATCH_" + name);
        frame(engine, renderer, view, swap, readback, null);
        String start = renderer.startSolumGpuProfiler(24, 1) ? "AVAILABLE" : "UNAVAILABLE";
        for (int i = 0; i < 24; i++) frame(engine, renderer, view, swap, readback, null);
        String profile = renderer.stopSolumGpuProfiler();
        Files.write(new File(output, name + "_gpu.json").toPath(),
            profile.getBytes(StandardCharsets.UTF_8));
        frame(engine, renderer, view, swap, readback, new File(output, name + ".png"));
        System.out.println("DEPTH_PROOF_STAGE=" + name + " VIEW_OPT_IN=" + depth
            + " GPU_PROFILER=" + start + " PROFILE_BYTES=" + profile.length());
    }

    private static long pixelDifference(int[] a,int[] b) {
        long sum=0;
        for(int i=0;i<a.length;i++)for(int shift=0;shift<24;shift+=8)
            sum+=Math.abs(((a[i]>>shift)&255)-((b[i]>>shift)&255));
        return sum;
    }

    /** Actual projected-depth pixel proof, not source actor/DBuffer/video parity.
     * Uses one exit-face fixture; production volume geometry is NOT certified. */
    private static void sharedProjection(String opaquePath,String decalPath,File output) throws Exception {
        Thread.setDefaultUncaughtExceptionHandler((t,f)->{f.printStackTrace(System.err);System.exit(1);});
        Filament.init();Engine engine=Engine.create(Engine.Backend.VULKAN);
        Scene scene=engine.createScene();Renderer renderer=engine.createRenderer();View view=engine.createView();
        int cameraEntity=EntityManager.get().create();Camera camera=engine.createCamera(cameraEntity);
        HandlerThread thread=new HandlerThread("SharedProjectionReadback");thread.start();
        Material opaque=null,decal=null;MaterialInstance receiver=null,shared=null;
        Quad background=null,left=null,right=null;SwapChain swap=null;
        try {
            Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;
            clear.clearColor=new float[]{0,0,0,1};renderer.setClearOptions(clear);
            camera.setProjection(50,1,.1,100,Camera.Fov.VERTICAL);
            camera.lookAt(0,0,5,0,0,0,0,1,0);camera.setExposure(1);
            view.setScene(scene);view.setCamera(camera);view.setViewport(new Viewport(0,0,WIDTH,HEIGHT));
            view.setPostProcessingEnabled(false);view.setSampleCount(1);
            View.AmbientOcclusionOptions ao=view.getAmbientOcclusionOptions();ao.enabled=false;view.setAmbientOcclusionOptions(ao);
            view.setSolumVfxSceneDepthEnabled(true);
            swap=engine.createSwapChain(WIDTH,HEIGHT,SwapChainFlags.CONFIG_READABLE);
            opaque=loadMaterial(engine,opaquePath);decal=loadMaterial(engine,decalPath);
            receiver=opaque.createInstance();shared=decal.createInstance();
            shared.setParameter("decalScreenFade",1f);shared.setParameter("decalLifetimeOpacity",1f);
            shared.setParameter("sceneColorPreExposure",1f);
            background=new Quad(engine,scene,receiver,true);
            left=new Quad(engine,scene,shared,false,true);right=new Quad(engine,scene,shared,false,true);
            // Controlled unit-volume transforms. These are not source actor poses.
            float[] l={.5f,0,0,0, 0,.7f,0,0, 0,0,2f,0, -.57f,0,-.6f,1};
            float[] r=l.clone();r[12]=.57f;
            left.transforms.setTransform(left.transform,l);right.transforms.setTransform(right.transform,r);
            SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(engine.getRenderableManager(),engine.getRenderableManager().getInstance(left.entity),0,shared);
            SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(engine.getRenderableManager(),engine.getRenderableManager().getInstance(right.entity),0,shared);
            Handler readback=new Handler(thread.getLooper());
            scene.removeEntity(left.entity);scene.removeEntity(right.entity);
            int[] source=frame(engine,renderer,view,swap,readback,new File(output,"01_SOURCE.png"));
            scene.addEntity(left.entity);
            int[] onlyLeft=frame(engine,renderer,view,swap,readback,null,true);
            scene.removeEntity(left.entity);scene.addEntity(right.entity);
            int[] onlyRight=frame(engine,renderer,view,swap,readback,null,true);
            scene.addEntity(left.entity);
            int[] both=frame(engine,renderer,view,swap,readback,new File(output,"02_SHARED_BOTH.png"));
            long leftPixels=0,rightPixels=0,isolatedError=0;
            for(int i=0;i<source.length;i++) {
                if(onlyLeft[i]!=source[i]){leftPixels++;if(both[i]!=onlyLeft[i])isolatedError++;}
                if(onlyRight[i]!=source[i]){rightPixels++;if(both[i]!=onlyRight[i])isolatedError++;}
            }
            l[12]=-20f;left.transforms.setTransform(left.transform,l);
            int[] moved=frame(engine,renderer,view,swap,readback,new File(output,"03_LEFT_MOVED.png"));
            long movementError=pixelDifference(onlyRight,moved);
            shared.setParameter("decalLifetimeOpacity",0f);
            int[] hidden=frame(engine,renderer,view,swap,readback,null,true);
            long hideError=pixelDifference(source,hidden);
            scene.removeEntity(left.entity);scene.removeEntity(right.entity);
            int[] restore=frame(engine,renderer,view,swap,readback,new File(output,"04_RESTORE.png"));
            long restoreError=pixelDifference(source,restore);
            JSONObject truth=new JSONObject().put("schema","solum.shared-projection-proof/v1")
                .put("left_pixels",leftPixels).put("right_pixels",rightPixels).put("simultaneous_error",isolatedError)
                .put("movement_error",movementError).put("shared_scalar_hide_error",hideError).put("restore_error",restoreError)
                .put("shared_native_mid",true).put("source_actor_geometry_parity","NOT_TESTED");
            boolean pass=leftPixels>0&&rightPixels>0&&isolatedError==0&&movementError==0&&hideError==0&&restoreError==0;
            truth.put("status",pass?"PASS":"FAIL");
            Files.write(new File(output,"truth.json").toPath(),truth.toString(2).getBytes(StandardCharsets.UTF_8));
            if(!pass)throw new IllegalStateException("SHARED_PROJECTION_CAUSAL_GATE_FAILED:"+truth);
            System.out.println("SHARED_PROJECTION_PASS "+truth);
        } finally {
            if(left!=null)left.destroy(engine,scene);if(right!=null)right.destroy(engine,scene);
            if(background!=null)background.destroy(engine,scene);
            if(shared!=null)engine.destroyMaterialInstance(shared);if(receiver!=null)engine.destroyMaterialInstance(receiver);
            if(decal!=null)engine.destroyMaterial(decal);if(opaque!=null)engine.destroyMaterial(opaque);
            if(swap!=null)engine.destroySwapChain(swap);
            engine.destroyView(view);engine.destroyRenderer(renderer);engine.destroyScene(scene);
            engine.destroyCameraComponent(cameraEntity);EntityManager.get().destroy(cameraEntity);
            engine.destroy();thread.quitSafely();thread.join(1500);
        }
    }

    private static void projectedDecal(String opaquePath,String decalPath,File output) throws Exception {
        projectedDecal(opaquePath,decalPath,output,null,null,null,null,null);
    }

    private static void projectedDecal(String opaquePath,String decalPath,File output,
            JSONObject binding,JSONObject sourceMember,JSONObject sourceOwner,JSONObject scalarPacket,JSONObject timelineBinding) throws Exception {
        System.out.println("PROJECTED_DECAL_PHASE=JAVA_MAIN");
        Filament.init();Engine engine=Engine.create(Engine.Backend.VULKAN);
        if(engine==null)throw new IllegalStateException("PROJECTED_DECAL_VULKAN_UNAVAILABLE");
        Scene scene=engine.createScene();Renderer renderer=engine.createRenderer();View view=engine.createView();
        int cameraEntity=EntityManager.get().create();Camera camera=engine.createCamera(cameraEntity);
        HandlerThread thread=new HandlerThread("ProjectedDecalReadback");thread.start();
        Handler readback=new Handler(thread.getLooper());
        Material opaque=null,decal=null;MaterialInstance receiver=null,mid=null;
        SolumFilamentVfxMaterialScalars.OwnedInstance owned=null;
        SolumFilamentVfxMaterialScalars.NativeCreationActions factory=null;
        SolumVfxRuntime.BoundOwnerExecution sourceExecution=null;
        SolumVfxRuntime.OwnerInstanceData sourceFields=null;
        SolumFilamentVfxMaterialScalars.CurrentDecalSlot sourceSlot=null;
        java.util.ArrayList<SolumFilamentVfxMaterialScalars.CurrentDecalSlot> sourceSlots=new java.util.ArrayList<>();
        java.util.ArrayList<Quad> extraComponents=new java.util.ArrayList<>();
        java.util.ArrayList<Texture> boundTextures=new java.util.ArrayList<>();
        Quad background=null,exitFace=null;SwapChain swap=null;
        SolumFilamentVfxComponentTree sourceTree=null;
        java.util.ArrayList<Integer> sourceRenderEntities=new java.util.ArrayList<>();
        JSONArray materialFrontier=new JSONArray();
        try {
            Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;
            clear.clearColor=new float[]{0,0,0,1};renderer.setClearOptions(clear);
            camera.setProjection(50,1,.1,100,Camera.Fov.VERTICAL);
            camera.lookAt(0,0,5,0,0,0,0,1,0);camera.setExposure(1);
            view.setScene(scene);view.setCamera(camera);view.setViewport(new Viewport(0,0,WIDTH,HEIGHT));
            view.setPostProcessingEnabled(false);view.setSampleCount(1);
            View.AmbientOcclusionOptions ao=view.getAmbientOcclusionOptions();ao.enabled=false;
            view.setAmbientOcclusionOptions(ao);
            view.setSolumVfxSceneDepthEnabled(true);
            if(!view.isSolumVfxSceneDepthEnabled())throw new IllegalStateException("PROJECTED_DECAL_DEPTH_NOT_ENABLED");
            swap=engine.createSwapChain(WIDTH,HEIGHT,SwapChainFlags.CONFIG_READABLE);
            opaque=loadMaterial(engine,opaquePath);decal=loadMaterial(engine,decalPath);
            receiver=opaque.createInstance();mid=decal.createInstance();
            if(binding!=null) {
                verifiedFile(binding.getJSONObject("program"));
                JSONArray textures=binding.getJSONArray("textures");
                for(int i=0;i<textures.length();i++) {
                    JSONObject texture=textures.getJSONObject(i);Texture actual=loadImportedTexture(engine,texture);
                    boundTextures.add(actual);
                    // Explicit diagnostic filtering. UE DeviceProfile/mip parity remains unassessed.
                    TextureSampler sampler=new TextureSampler(TextureSampler.MinFilter.LINEAR,
                        TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.REPEAT);
                    sampler.setWrapModeS("CLAMP".equals(texture.getString("wrap_u"))?
                        TextureSampler.WrapMode.CLAMP_TO_EDGE:TextureSampler.WrapMode.REPEAT);
                    sampler.setWrapModeT("CLAMP".equals(texture.getString("wrap_v"))?
                        TextureSampler.WrapMode.CLAMP_TO_EDGE:TextureSampler.WrapMode.REPEAT);
                    mid.setParameter(texture.getString("parameter"),actual,sampler);
                }
                JSONArray parameters=binding.getJSONArray("runtime_scalar_parameters");
                SolumFilamentVfxMaterialScalars.Scalar[] scalars=new SolumFilamentVfxMaterialScalars.Scalar[parameters.length()];
                for(int i=0;i<scalars.length;i++) {
                    JSONObject p=parameters.getJSONObject(i);
                    scalars[i]=new SolumFilamentVfxMaterialScalars.Scalar(p.getString("name"),p.getString("uniform"),(float)p.getDouble("default"));
                }
                if(sourceOwner!=null) {
                    // Execute only the original creation->authored assignment slice.
                    // The remaining full actor/world graph is NOT admitted by this fixture.
                    SolumFilamentVfxMaterialScalars.NativeCreationCall[] calls=
                        SolumVfxImportedSemanticAdapter.ownerMaterialCreationCalls(sourceOwner,scalarPacket);
                    if(calls.length!=1)throw new IllegalArgumentException("SOURCE_DECAL_ONE_FACTORY_SLICE_REQUIRED");
                    SolumFilamentVfxMaterialScalars.NativeCreationCall call=calls[0];
                    sourceFields=SolumVfxImportedSemanticAdapter.ownerInstanceData(sourceOwner);
                    final SolumVfxRuntime.OwnerInstanceData actualFields=sourceFields;
                    String treeDirectory=System.getenv("SOLUM_VFX_SOURCE_MATERIAL_TREE_DIR");
                    SolumVfxRuntime.OwnerCurrentDataSource treeInputs=null;
                    if(treeDirectory!=null && !treeDirectory.isEmpty()) {
                        if(!"CURRENT_SOURCE_COMPONENT_VOLUME".equals(binding.getJSONObject("decal_render_contract").optString("projection_inputs")))
                            throw new IllegalArgumentException("SOURCE_TREE_VOLUME_MATERIAL_CONTRACT_MISSING");
                        JSONObject plan=null;
                        for(File file:new File(treeDirectory).listFiles((dir,name)->name.endsWith(".actor_plan.json"))) {
                            JSONObject candidate=new JSONObject(new String(Files.readAllBytes(file.toPath()),StandardCharsets.UTF_8));
                            if(sourceMember.getString("owner").equals(candidate.getJSONObject("source").getString("package"))) {
                                if(plan!=null)throw new IllegalArgumentException("SOURCE_TREE_OWNER_DUPLICATE");plan=candidate;
                            }
                        }
                        if(plan==null)throw new IllegalArgumentException("SOURCE_TREE_ORIGINAL_OWNER_MISSING");
                        verifiedFile(plan.getJSONObject("source"));
                        sourceTree=new SolumFilamentVfxComponentTree(engine,scene,sourceMember.getString("owner"),plan,
                            new float[]{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1});
                        treeInputs=SolumVfxImportedSemanticAdapter.ownerScsMemberInputs(sourceOwner,sourceTree);
                    }
                    final java.util.HashMap<String,SolumFilamentVfxMaterialScalars.CurrentDecalSlot> components=new java.util.HashMap<>();
                    java.util.HashMap<String,Integer> expectedAssignments=new java.util.HashMap<>();
                    java.util.HashSet<String> admittedNodes=new java.util.HashSet<>();
                    admittedNodes.add(call.node);admittedNodes.add(sourceMember.getString("material_assignment_node"));
                    JSONArray sourceNodes=sourceOwner.getJSONArray("data_contracts");
                    for(int n=0;n<sourceNodes.length();n++)if("SetDecalMaterial".equals(sourceNodes.getJSONObject(n).optString("operation"))) {
                        JSONObject decalNode=sourceNodes.getJSONObject(n);admittedNodes.add(decalNode.getString("node"));
                        JSONArray decalPins=decalNode.getJSONArray("pins");
                        for(int p=0;p<decalPins.length();p++)if("self".equals(decalPins.getJSONObject(p).getString("name"))) {
                            JSONArray links=decalPins.getJSONObject(p).getJSONArray("linked_owner_pin_guids");
                            if(links.length()==0 || links.length()>64)throw new IllegalArgumentException("SOURCE_DECAL_COMPONENT_LINK_MISSING");
                            for(int t=0;t<links.length();t++) {
                                String componentOutput=links.getString(t);
                                expectedAssignments.put(componentOutput,expectedAssignments.containsKey(componentOutput)?expectedAssignments.get(componentOutput)+1:1);
                                if(components.containsKey(componentOutput))continue;
                                SolumFilamentVfxMaterialScalars.CurrentDecalSlot slot;
                                if(treeInputs!=null) {
                                    SolumFilamentVfxComponentTree.SourceComponent nativeComponent;
                                    try(SolumVfxRuntime.BoundOwnerData read=new SolumVfxRuntime.BoundOwnerData(
                                        new SolumVfxRuntime.OwnerDataInstruction[]{new SolumVfxRuntime.OwnerDataInstruction(componentOutput,
                                            SolumVfxRuntime.OwnerDataKind.OBJECT,SolumVfxRuntime.OwnerDataOp.CURRENT,new String[0],null,null)},treeInputs)) {
                                        read.beginInvocation();nativeComponent=(SolumFilamentVfxComponentTree.SourceComponent)read.read(componentOutput).reference();
                                    }
                                    if(!sourceRenderEntities.contains(nativeComponent.nativeEntity())) {
                                        nativeComponent.attachSourceDecalVolume(mid);sourceRenderEntities.add(nativeComponent.nativeEntity());
                                    }
                                    slot=nativeComponent.currentDecalSlot();
                                } else {
                                    Quad component=new Quad(engine,scene,mid,false,true);component.setZ(-.6f);scene.removeEntity(component.entity);
                                    if(exitFace==null)exitFace=component;else extraComponents.add(component);
                                    slot=new SolumFilamentVfxMaterialScalars.CurrentDecalSlot(engine,sourceMember.getString("owner"),component.entity,0);
                                }
                                if(sourceSlot==null)sourceSlot=slot;sourceSlots.add(slot);components.put(componentOutput,slot);
                            }
                        }
                    }
                    if(sourceSlots.size()==0 || sourceSlots.size()>16)throw new IllegalArgumentException("SOURCE_DECAL_COMPONENT_FIXTURE_BUDGET");
                    SolumVfxRuntime.OwnerNativeDataActions componentActions=SolumVfxImportedSemanticAdapter.ownerNativeDecalAssignments(
                        sourceOwner,new SolumVfxRuntime.OwnerCurrentDataSource(){
                            public boolean accepts(String pin,SolumVfxRuntime.OwnerDataKind kind) {
                                return (kind==SolumVfxRuntime.OwnerDataKind.OBJECT && components.containsKey(pin)) || actualFields.accepts(pin,kind);
                            }
                            public void read(String pin,SolumVfxRuntime.OwnerDataCell target) {
                                if(components.containsKey(pin))target.reference(components.get(pin));else actualFields.read(pin,target);
                            }
                        });
                    final MaterialInstance parent=mid;
                    factory=new SolumFilamentVfxMaterialScalars.NativeCreationActions(engine,sourceMember.getString("owner"),
                        true,sourceFields,calls,path->call.parent.equals(path)?parent:null,componentActions);
                    JSONObject assignmentInput=null;String assignmentThen=null,assignmentOutput=null;
                    JSONArray originalInputs=sourceOwner.getJSONArray("inputs"),originalRoutes=sourceOwner.getJSONArray("routes");
                    String assignmentNode=sourceMember.getString("material_assignment_node");
                    for(int i=0;i<originalInputs.length();i++)if(assignmentNode.equals(originalInputs.getJSONObject(i).getString("node")))
                        assignmentInput=originalInputs.getJSONObject(i);
                    for(int i=0;i<originalRoutes.length();i++)if(originalRoutes.getJSONObject(i).getString("output").startsWith(assignmentNode+":"))
                        assignmentThen=originalRoutes.getJSONObject(i).getString("output");
                    JSONArray originalNodes=sourceOwner.getJSONArray("data_contracts");
                    for(int i=0;i<originalNodes.length();i++)if(assignmentNode.equals(originalNodes.getJSONObject(i).getString("node"))) {
                        JSONArray originalPins=originalNodes.getJSONObject(i).getJSONArray("pins");
                        for(int p=0;p<originalPins.length();p++)if("OUTPUT".equals(originalPins.getJSONObject(p).getString("direction")))
                            assignmentOutput=originalPins.getJSONObject(p).getString("identity");
                    }
                    if(assignmentInput==null || assignmentThen==null || assignmentOutput==null)
                        throw new IllegalArgumentException("SOURCE_DECAL_ASSIGNMENT_SLICE_MISSING");
                    JSONObject slice=new JSONObject(sourceOwner.toString());
                    slice.put("inputs",new JSONArray().put(assignmentInput));
                    slice.put("routes",new JSONArray().put(new JSONObject().put("output",assignmentThen).put("targets",new JSONArray())));
                    SolumVfxRuntime.OwnerVariableSetActions setters=SolumVfxImportedSemanticAdapter.ownerVariableSetActions(
                        slice,sourceFields,sourceFields,factory);
                    java.util.ArrayList<SolumVfxRuntime.OwnerExecutionInput> selectedInputs=new java.util.ArrayList<>();
                    java.util.HashSet<String> selectedPins=new java.util.HashSet<>();
                    for(int i=0;i<originalInputs.length();i++) {
                        JSONObject input=originalInputs.getJSONObject(i);
                        if(!admittedNodes.contains(input.getString("node")))continue;
                        selectedInputs.add(new SolumVfxRuntime.OwnerExecutionInput(input.getString("input"),input.getString("node"),
                            input.getString("operation"),null));selectedPins.add(input.getString("input"));
                    }
                    java.util.ArrayList<SolumVfxRuntime.OwnerExecutionRoute> selectedRoutes=new java.util.ArrayList<>();
                    selectedRoutes.add(new SolumVfxRuntime.OwnerExecutionRoute("diagnostic.entry",new String[]{call.input}));
                    for(int i=0;i<originalRoutes.length();i++) {
                        JSONObject route=originalRoutes.getJSONObject(i);String outputPin=route.getString("output");
                        boolean included=false;for(String node:admittedNodes)if(outputPin.startsWith(node+":"))included=true;
                        if(!included)continue;
                        JSONArray targets=route.getJSONArray("targets");java.util.ArrayList<String> selectedTargets=new java.util.ArrayList<>();
                        for(int t=0;t<targets.length();t++) {
                            if(selectedPins.contains(targets.getString(t)))selectedTargets.add(targets.getString(t));
                            else materialFrontier.put(targets.getString(t));
                        }
                        // Explicit fixture frontier: non-material world actions are NOT executed.
                        selectedRoutes.add(new SolumVfxRuntime.OwnerExecutionRoute(outputPin,selectedTargets.toArray(new String[0])));
                    }
                    sourceExecution=new SolumVfxRuntime.BoundOwnerExecution(selectedInputs.toArray(new SolumVfxRuntime.OwnerExecutionInput[0]),
                        selectedRoutes.toArray(new SolumVfxRuntime.OwnerExecutionRoute[0]),setters);
                    sourceExecution.resume("diagnostic.entry");
                    try(SolumVfxRuntime.BoundOwnerData read=new SolumVfxRuntime.BoundOwnerData(
                            new SolumVfxRuntime.OwnerDataInstruction[]{new SolumVfxRuntime.OwnerDataInstruction(
                                assignmentOutput,SolumVfxRuntime.OwnerDataKind.OBJECT,SolumVfxRuntime.OwnerDataOp.CURRENT,
                                new String[0],null,null)},sourceFields)) {
                        read.beginInvocation();owned=(SolumFilamentVfxMaterialScalars.OwnedInstance)read.read(assignmentOutput).reference();
                    }
                    if(factory.createdCount()!=1 || owned==null)throw new IllegalStateException("SOURCE_DECAL_NATIVE_FACTORY_ASSIGNMENT_NOT_EXECUTED");
                    for(String componentId:components.keySet())if(components.get(componentId).assignments()!=expectedAssignments.get(componentId))
                        throw new IllegalStateException("SOURCE_DECAL_COMPONENT_ASSIGNMENT_MISSING_OR_DUPLICATED");
                    for(Quad component:extraComponents)SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(engine.getRenderableManager(),
                        engine.getRenderableManager().getInstance(component.entity),0,owned.material());
                } else owned=SolumFilamentVfxMaterialScalars.createOwned(engine,mid,sourceMember.getString("owner"),
                    sourceMember.getString("member_guid"),sourceMember.getString("member_name"),
                    sourceMember.getString("material_parent"),scalars,new SolumVfxRuntime.OwnerTimelinePort(){
                        public void writeFloat(String property,String pin,float value) { }
                        public void writeDirection(String property,boolean reverse) { }
                        public void resume(String pin) { }
                    });
            }
            MaterialInstance current=owned==null?mid:owned.material();
            // Fixture maps projection axis X to world Z, Y to world Y and Z to world X.
            if(sourceTree==null) {
                current.setParameter("decalFromWorld0",0f,0f,1f,-.5f);
                current.setParameter("decalFromWorld1",0f,1f,0f,0f);
                current.setParameter("decalFromWorld2",1f,0f,0f,0f);
            }
            current.setParameter("decalScreenFade",1f);current.setParameter("decalLifetimeOpacity",1f);
            current.setParameter("sceneColorPreExposure",1f);
            background=new Quad(engine,scene,receiver,true); // non-coplanar receiver
            if(sourceTree!=null) {
                // Move ONLY the diagnostic receiver/view to the actual source
                // component. Do not move/reorient/resize the source effect.
                float[] pose=new float[16];engine.getTransformManager().getWorldTransform(
                    engine.getTransformManager().getInstance(sourceRenderEntities.get(0)),pose);
                float[] receiverPose=pose.clone();
                for(int k=0;k<3;k++){receiverPose[k]*=2.56f/1.15f;receiverPose[4+k]*=2.56f/.62f;receiverPose[8+k]*=.02f;}
                background.transforms.setTransform(background.transform,receiverPose);
                double normalLength=Math.sqrt(pose[8]*pose[8]+pose[9]*pose[9]+pose[10]*pose[10]);
                double span=Math.max(Math.sqrt(pose[0]*pose[0]+pose[1]*pose[1]+pose[2]*pose[2]),
                    Math.sqrt(pose[4]*pose[4]+pose[5]*pose[5]+pose[6]*pose[6]));
                double distance=Math.max(3.,span*8.);
                camera.lookAt(pose[12]+pose[8]/normalLength*distance,pose[13]+pose[9]/normalLength*distance,
                    pose[14]+pose[10]/normalLength*distance,pose[12],pose[13],pose[14],pose[4],pose[5],pose[6]);
            }
            if(sourceTree==null) {
                if(exitFace==null){exitFace=new Quad(engine,scene,current,false,true);exitFace.setZ(-.6f);}
                sourceRenderEntities.add(exitFace.entity);
            }
            for(int e:sourceRenderEntities) {
                SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(engine.getRenderableManager(),engine.getRenderableManager().getInstance(e),0,current);
                scene.removeEntity(e);
            }
            int[] source=frame(engine,renderer,view,swap,readback,new File(output,"01_SOURCE.png"));
            for(int e:sourceRenderEntities)scene.addEntity(e);
            int[] full=frame(engine,renderer,view,swap,readback,new File(output,"02_PROJECTED.png"));
            long scalarDelta=-1;
            if(owned!=null) {
                JSONObject scalar=sourceMember.getJSONObject("scalar");
                owned.scalars.setMaterialScalar(sourceMember.getString("member_guid"),
                    sourceMember.getString("member_name"),scalar.getString("name"),1f);
                int[] hidden=frame(engine,renderer,view,swap,readback,new File(output,"07_SOURCE_SCALAR_HIDE.png"));
                scalarDelta=pixelDifference(source,hidden);
                owned.scalars.setMaterialScalar(sourceMember.getString("member_guid"),
                    sourceMember.getString("member_name"),scalar.getString("name"),(float)scalar.getDouble("default"));
                if(scalarDelta>1000)throw new IllegalStateException("SOURCE_DECAL_NATIVE_SCALAR_NOT_CONSUMED "+scalarDelta);
            }
            JSONObject timelineTruth=null;
            if(timelineBinding!=null) {
                if(owned==null || !sourceMember.getString("owner").equals(timelineBinding.getString("owner"))
                        || !sourceOwner.getString("source_program_sha256").equals(timelineBinding.getString("source_program_sha256")))
                    throw new IllegalArgumentException("SOURCE_DECAL_TIMELINE_SOURCE_IDENTITY_MISMATCH");
                final SolumFilamentVfxMaterialScalars.OwnedInstance actual=owned;
                final JSONArray tracks=timelineBinding.getJSONArray("tracks");
                final float[] properties=new float[tracks.length()];final boolean[] reversed={false};
                final JSONArray continuationWitness=new JSONArray();
                // Controlled current property/clock fixture, NOT source Actor/event activation.
                SolumVfxRuntime.BoundOwnerTimeline timeline=SolumVfxImportedSemanticAdapter.ownerTimelineWithScalarActions(
                    timelineBinding,new SolumVfxRuntime.OwnerTimelineInstancePort(){
                        public void writeFloat(String property,String pin,float value) {
                            try {
                                for(int i=0;i<tracks.length();i++)if(property.equals(tracks.getJSONObject(i).getString("property_name"))
                                        && pin.equals(tracks.getJSONObject(i).getString("output"))) {properties[i]=value;return;}
                            }catch(Exception e){throw new IllegalArgumentException("SOURCE_TIMELINE_PROPERTY_METADATA",e);}
                            throw new IllegalArgumentException("SOURCE_TIMELINE_UNKNOWN_GENERATED_PROPERTY");
                        }
                        public void writeDirection(String property,boolean reverse){reversed[0]=reverse;}
                        public void setMaterialScalar(String guid,String member,String parameter,float value){actual.scalars.setMaterialScalar(guid,member,parameter,value);}
                        public void resume(String originalPin){continuationWitness.put(originalPin);}
                    });
                timeline.control(SolumVfxRuntime.OwnerTimelineControl.PLAY_FROM_START);timeline.step(0);
                int[] onset=frame(engine,renderer,view,swap,readback,null,true);
                float firstValue=properties[0];
                JSONArray keys=tracks.getJSONObject(0).getJSONArray("keys");
                float lastKey=(float)keys.getJSONObject(keys.length()-1).getDouble("time");
                timeline.step(lastKey*.5f);
                int[] middle=frame(engine,renderer,view,swap,readback,null,true);float middleValue=properties[0];
                timeline.step(lastKey*.5f);
                int[] end=frame(engine,renderer,view,swap,readback,null,true);float lastValue=properties[0];
                long onsetDelta=pixelDifference(source,onset),middleDelta=pixelDifference(source,middle),endDelta=pixelDifference(full,end);
                if(onsetDelta>1000 || middleDelta<1000 || middleDelta>=pixelDifference(source,full) || endDelta>1000
                        || firstValue!=1f || Math.abs(middleValue-.5f)>1e-6f || lastValue!=0f)
                    throw new IllegalStateException("OWNER=SourceTimeline REASON_CODE=SOURCE_TIMELINE_NATIVE_PIXEL_OR_PROPERTY_NOT_CONSUMED"
                        +" INPUT_STATE="+sourceMember.getString("owner")+" tree="+(sourceTree!=null)
                        +" EXPECTED=onsetHidden,middleVisible,endFull,scalars1/.5/0"
                        +" ACTUAL=onset:"+onsetDelta+",middle:"+middleDelta+",full:"+pixelDifference(source,full)
                        +",end:"+endDelta+",scalars:"+firstValue+"/"+middleValue+"/"+lastValue
                        +" ACTION_TAKEN=RejectParityKeepCapture");
                timelineTruth=new JSONObject().put("source_curve_executed",true).put("first_scalar",firstValue)
                    .put("middle_scalar",middleValue).put("last_scalar",lastValue).put("onset_difference",onsetDelta)
                    .put("middle_difference",middleDelta).put("end_vs_full_difference",endDelta).put("reverse",reversed[0])
                    .put("controlled_clock_fixture",true).put("source_world_activation_executed",false)
                    .put("continuation_output_witness",continuationWitness).put("continuation_targets_executed",false);
            }
            current.setParameter("decalLifetimeOpacity",.5f);
            int[] half=frame(engine,renderer,view,swap,readback,new File(output,"03_HALF_LIFETIME.png"));
            current.setParameter("decalLifetimeOpacity",0f);
            int[] zero=frame(engine,renderer,view,swap,readback,new File(output,"04_ZERO_LIFETIME.png"));
            current.setParameter("decalLifetimeOpacity",1f);
            if(sourceTree==null)current.setParameter("decalFromWorld2",1f,0f,0f,4f);
            else sourceTree.setSpawnTransform(new float[]{1,0,0,0,0,1,0,0,0,0,1,0,10000,0,0,1});
            int[] outside=frame(engine,renderer,view,swap,readback,new File(output,"05_VOLUME_CLIPPED.png"));
            for(int e:sourceRenderEntities)scene.removeEntity(e);view.setSolumVfxSceneDepthEnabled(false);
            int[] restore=frame(engine,renderer,view,swap,readback,new File(output,"06_SOURCE_RESTORE.png"));
            long fullDelta=pixelDifference(source,full),halfDelta=pixelDifference(source,half);
            long zeroDelta=pixelDifference(source,zero),clipDelta=pixelDifference(source,outside);
            long restoreDelta=pixelDifference(source,restore);
            if(fullDelta<10000 || halfDelta<1000 || halfDelta>=fullDelta
                    || zeroDelta>1000 || clipDelta>1000 || restoreDelta>1000)
                throw new IllegalStateException("PROJECTED_DECAL_PIXEL_GATES_FAILED full="+fullDelta+
                    " half="+halfDelta+" zero="+zeroDelta+" clip="+clipDelta+" restore="+restoreDelta);
            JSONObject truth=new JSONObject().put("schema","solum.projected-decal-physical-proof/v1")
                .put("status","PASS").put("backend","VULKAN")
                .put("consumer",binding==null?"UE5.1.1_MOBILE_NON_STRATA_DIAGNOSTIC_KERNEL":
                    "UE5.1.1_MOBILE_NON_STRATA_SOURCE_KERNEL_CONTROLLED_COMPONENT")
                .put("non_coplanar_receiver",true).put("full_difference",fullDelta)
                .put("half_difference",halfDelta).put("zero_difference",zeroDelta)
                .put("outside_volume_difference",clipDelta).put("source_restore_difference",restoreDelta)
                .put("source_owner_graph_executed",false).put("source_material_executed",false)
                .put("full_volume_geometry_certified",false).put("desktop_dbuffer_parity",false)
                .put("whole_vfx_parity","NOT_TESTED").put("performance","NOT_MEASURED");
            if(binding!=null)truth.put("source_material_executed",true)
                .put("source_material",binding.getString("material"))
                .put("source_owner",sourceMember.getString("owner"))
                .put("source_member_guid",sourceMember.getString("member_guid"))
                .put("texture_count",boundTextures.size()).put("g16_precision_transport","R32F")
                .put("sampling_parity","DIAGNOSTIC_LINEAR_NO_SOURCE_DEVICE_PROFILE_OR_MIP_CERTIFICATION")
                .put("source_scalar_hide_difference",scalarDelta).put("source_create_mid_graph_executed",false);
            if(sourceExecution!=null)truth.put("original_source_create_mid_subset_executed",true)
                .put("original_source_variable_set_subset_executed",true).put("native_created_instances",factory.createdCount())
                .put("original_source_set_decal_material_subset_executed",true).put("native_component_count",sourceSlots.size())
                .put("native_component_assignments",assignmentCount(sourceSlots))
                .put("rendered_component_fixture_count",1).put("original_component_world_poses_certified",false)
                .put("full_source_owner_world_executed",false);
            truth.put("unexecuted_source_frontier_targets",materialFrontier);
            if(timelineTruth!=null)truth.put("source_timeline",timelineTruth);
            truth.put("original_source_tree_volume_bound",sourceTree!=null)
                .put("simultaneously_rendered_original_components",sourceTree==null?0:sourceRenderEntities.size());
            Files.write(new File(output,"truth.json").toPath(),truth.toString(2).getBytes(StandardCharsets.UTF_8));
            System.out.println("PROJECTED_DECAL_PASS full="+fullDelta+" half="+halfDelta+
                " zero="+zeroDelta+" clip="+clipDelta+" restore="+restoreDelta);
        } catch(Throwable failure) {
            // Preserve original failure BEFORE native destruction can fail or kill the process.
            System.err.println("OWNER=ProjectedDecal REASON_CODE=PHYSICAL_PROOF_FAILURE ACTION=NO_PARITY_CREDIT");
            failure.printStackTrace(System.err);throw failure;
        } finally {
            if(sourceExecution!=null)sourceExecution.close(); // Invalidate callbacks before native detach/release.
            for(SolumFilamentVfxMaterialScalars.CurrentDecalSlot slot:sourceSlots){slot.restore();slot.close();}
            for(Quad component:extraComponents)component.destroy(engine,scene);
            if(exitFace!=null)exitFace.destroy(engine,scene);
            if(background!=null)background.destroy(engine,scene);
            if(sourceTree!=null)sourceTree.close();
            if(factory!=null)factory.closeAfterDetach();
            else if(owned!=null)owned.close();
            if(sourceFields!=null)sourceFields.close();
            if(mid!=null)engine.destroyMaterialInstance(mid);
            if(receiver!=null)engine.destroyMaterialInstance(receiver);
            if(decal!=null)engine.destroyMaterial(decal);
            if(opaque!=null)engine.destroyMaterial(opaque);
            for(Texture texture:boundTextures)engine.destroyTexture(texture);
            if(swap!=null)engine.destroySwapChain(swap);
            engine.destroyView(view);engine.destroyRenderer(renderer);engine.destroyScene(scene);
            engine.destroyCameraComponent(cameraEntity);EntityManager.get().destroy(cameraEntity);
            engine.destroy();thread.quitSafely();
        }
    }

    private static int assignmentCount(java.util.ArrayList<SolumFilamentVfxMaterialScalars.CurrentDecalSlot> slots) {
        int count=0;for(SolumFilamentVfxMaterialScalars.CurrentDecalSlot slot:slots)count+=slot.assignments();return count;
    }

    /** Isolated original native call/current receiver negative controls only.
     * Empty continuation edges below are NOT an original Actor routing proof. */
    private static int verifyOriginalLifecycleBoundary(JSONObject binding,
            SolumVfxRuntime.OwnerCurrentDataSource current) throws Exception {
        JSONArray inputs=binding.getJSONArray("inputs"),routes=binding.getJSONArray("routes");
        java.util.ArrayList<SolumVfxRuntime.OwnerExecutionInput> selected=new java.util.ArrayList<>();
        for(int i=0;i<inputs.length();i++) {
            JSONObject row=inputs.getJSONObject(i);String operation=row.getString("operation");
            if("Activate".equals(operation)||"Deactivate".equals(operation))selected.add(
                new SolumVfxRuntime.OwnerExecutionInput(row.getString("input"),row.getString("node"),operation,null));
        }
        if(selected.isEmpty())return 0;
        SolumVfxRuntime.OwnerExecutionRoute[] boundaryRoutes=new SolumVfxRuntime.OwnerExecutionRoute[routes.length()];
        for(int i=0;i<routes.length();i++)boundaryRoutes[i]=new SolumVfxRuntime.OwnerExecutionRoute(
            routes.getJSONObject(i).getString("output"),new String[0]);
        int unavailable=0;
        for(int i=0;i<inputs.length();i++) {
            JSONObject row=inputs.getJSONObject(i);String operation=row.getString("operation");
            if(!"Activate".equals(operation)&&!"Deactivate".equals(operation))continue;
            SolumVfxRuntime.OwnerNativeDataActions calls=SolumVfxImportedSemanticAdapter.ownerNativeLifecycleActions(binding,current);
            SolumVfxRuntime.BoundOwnerExecution owner=new SolumVfxRuntime.BoundOwnerExecution(
                selected.toArray(new SolumVfxRuntime.OwnerExecutionInput[0]),boundaryRoutes,calls);
            try {
                calls.execute(row.getString("node"),operation,row.getString("input"),owner);
                throw new AssertionError("TRANSFORM_HANDLE_FABRICATED_NIAGARA_CONTROLLER");
            } catch(IllegalStateException expected) {
                if(!"vfx_owner_lifecycle_current_controller_unavailable".equals(expected.getMessage()))throw expected;
                unavailable++;
            } finally {owner.close();}
        }
        return unavailable;
    }

    private static int verifySourceActorLocationInputs(JSONObject binding,
            SolumVfxRuntime.OwnerCurrentDataSource current,float[] root) throws Exception {
        int reads=0;JSONArray rows=binding.getJSONArray("data_contracts");
        double[] expected={-(double)root[14]*100.0,(double)root[12]*100.0,(double)root[13]*100.0};
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i);
            if(!"K2_GetActorLocation".equals(row.optString("operation")))continue;
            JSONArray pins=row.getJSONArray("pins");
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);
                if(!"OUTPUT".equals(pin.getString("direction")))continue;
                String id=pin.getString("identity"),name=pin.getString("name");
                int component="ReturnValue".equals(name)?-1:"ReturnValue_X".equals(name)?0:
                    "ReturnValue_Y".equals(name)?1:"ReturnValue_Z".equals(name)?2:-2;
                if(component== -2)throw new AssertionError("SOURCE_ACTOR_LOCATION_UNEXPECTED_OUTPUT");
                try(SolumVfxRuntime.BoundOwnerData data=SolumVfxImportedSemanticAdapter.ownerData(binding,new String[]{id},current)) {
                    data.beginInvocation();SolumVfxRuntime.OwnerDataCell actual=data.read(id);
                    if(component<0) {
                        for(int c=0;c<3;c++)if(Math.abs(actual.number(c)-expected[c])>1e-6)
                            throw new AssertionError("SOURCE_ACTOR_LOCATION_BASIS_OR_UNIT_MISMATCH");
                    } else if(Math.abs(actual.number(0)-expected[component])>1e-6)
                        throw new AssertionError("SOURCE_ACTOR_LOCATION_SPLIT_PIN_MISMATCH");
                }
                reads++;
            }
        }
        return reads;
    }

    private static int verifySourceSpawnLocationVectors(JSONObject binding,
            SolumVfxRuntime.OwnerCurrentDataSource current,float[] root) throws Exception {
        JSONArray rows=binding.getJSONArray("data_contracts");int checked=0;
        java.util.HashMap<String,JSONObject> outputs=new java.util.HashMap<>();
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i);JSONArray pins=row.getJSONArray("pins");
            for(int p=0;p<pins.length();p++)if("OUTPUT".equals(pins.getJSONObject(p).getString("direction")))
                outputs.put(pins.getJSONObject(p).getString("identity"),row);
        }
        double[] location={-(double)root[14]*100.0,(double)root[12]*100.0,(double)root[13]*100.0};
        for(int i=0;i<rows.length();i++) {
            JSONObject row=rows.getJSONObject(i);
            if(!"MakeVector".equals(row.optString("operation")))continue;
            JSONArray pins=row.getJSONArray("pins");double[] expected=new double[3];String output=null;
            for(int p=0;p<pins.length();p++) {
                JSONObject pin=pins.getJSONObject(p);String name=pin.getString("name");
                if("OUTPUT".equals(pin.getString("direction")) && "ReturnValue".equals(name))output=pin.getString("identity");
                int c="X".equals(name)?0:"Y".equals(name)?1:"Z".equals(name)?2:-1;
                if(c<0)continue;
                JSONArray links=pin.getJSONArray("linked_owner_pin_guids");
                if(links.length()!=1)throw new AssertionError("SOURCE_SPAWN_VECTOR_REFERENCE_LINK");
                JSONObject producer=outputs.get(links.getString(0));double offset=0;
                if(producer!=null && "Add_DoubleDouble".equals(producer.optString("operation"))) {
                    JSONArray args=producer.getJSONArray("pins");String upstream=null;
                    for(int a=0;a<args.length();a++) {
                        JSONObject arg=args.getJSONObject(a);
                        if("A".equals(arg.getString("name"))) {
                            JSONArray edge=arg.getJSONArray("linked_owner_pin_guids");
                            if(edge.length()!=1)throw new AssertionError("SOURCE_SPAWN_ADD_REFERENCE_LINK");
                            upstream=edge.getString(0);
                        }
                        if("B".equals(arg.getString("name"))) {
                            if(arg.getJSONArray("linked_owner_pin_guids").length()!=0)
                                throw new AssertionError("SOURCE_SPAWN_ADD_REFERENCE_LITERAL_REQUIRED");
                            offset=Double.parseDouble(arg.getString("default_value"));
                        }
                    }
                    producer=outputs.get(upstream);
                }
                if(producer==null || !"K2_GetActorLocation".equals(producer.optString("operation")))
                    throw new AssertionError("SOURCE_SPAWN_VECTOR_REFERENCE_UNSUPPORTED");
                expected[c]=location[c]+offset;
            }
            if(output==null)throw new AssertionError("SOURCE_SPAWN_VECTOR_OUTPUT_MISSING");
            try(SolumVfxRuntime.BoundOwnerData data=SolumVfxImportedSemanticAdapter.ownerData(binding,new String[]{output},current)) {
                data.beginInvocation();SolumVfxRuntime.OwnerDataCell actual=data.read(output);
                for(int c=0;c<3;c++)if(Math.abs(actual.number(c)-expected[c])>1e-6)
                    throw new AssertionError("SOURCE_SPAWN_VECTOR_CURRENT_CHAIN_MISMATCH");
            }
            checked++;
        }
        return checked;
    }

    public static void main(String[] args) throws Exception {
        Thread.setDefaultUncaughtExceptionHandler((thread,failure)->{
            System.err.println("VFX_PROOF_FATAL OWNER="+thread.getName()+" REASON="+failure.getClass().getName());
            failure.printStackTrace(System.err);System.exit(1);
        });
        if((args.length>=3 && args.length<=5) && "--source-component-tree".equals(args[0])) {
            JSONObject sourceRoutes=args.length>=4?new JSONObject(new String(Files.readAllBytes(new File(args[3]).toPath()),StandardCharsets.UTF_8)):null;
            Class<?> tree;
            try {tree=Class.forName("com.solum.engine.vfx.SolumFilamentVfxComponentTree");}
            catch(ClassNotFoundException missing) {throw new AssertionError("SOURCE_COMPONENT_NATIVE_CONSUMER_MISSING",missing);}
            File[] plans=new File(args[1]).listFiles((dir,name)->name.endsWith(".actor_plan.json"));
            if(plans==null || plans.length!=6)throw new IllegalArgumentException("SOURCE_COMPONENT_BATCH_EXPECTED_SIX");
            Filament.init();Engine engine=Engine.create(Engine.Backend.VULKAN);Scene scene=engine.createScene();
            Material sourceVolumeMaterial=args.length==5?loadMaterial(engine,args[4]):null;
            MaterialInstance sourceVolumeMid=sourceVolumeMaterial==null?null:sourceVolumeMaterial.createInstance();
            java.util.HashMap<String,MaterialInstance> sourceDefaults=new java.util.HashMap<>();
            java.util.ArrayList<Material> defaultMaterials=new java.util.ArrayList<>();
            java.util.ArrayList<MaterialInstance> defaultInstances=new java.util.ArrayList<>();
            java.util.ArrayList<Texture> defaultTextures=new java.util.ArrayList<>();
            JSONArray receipts=new JSONArray();
            try {
                String defaultsFile=System.getenv("SOLUM_VFX_SOURCE_DEFAULT_MATERIAL_BINDINGS");
                if(defaultsFile!=null && !defaultsFile.isEmpty()) {
                    if(sourceVolumeMid==null)throw new IllegalArgumentException("SOURCE_DEFAULT_VOLUME_SCOPE_REQUIRED");
                    JSONObject table=new JSONObject(new String(Files.readAllBytes(new File(defaultsFile).toPath()),StandardCharsets.UTF_8));
                    if(!"solum.vfx-runtime-binding-plan/v1".equals(table.getString("schema")))
                        throw new IllegalArgumentException("SOURCE_DEFAULT_MATERIAL_TABLE_SCHEMA");
                    JSONArray bindings=table.getJSONArray("bindings");
                    for(int n=0;n<bindings.length();n++) {
                        JSONObject b=bindings.getJSONObject(n);
                        if(!"CURRENT_SOURCE_COMPONENT_VOLUME".equals(b.getJSONObject("decal_render_contract").optString("projection_inputs")))
                            throw new IllegalArgumentException("SOURCE_DEFAULT_PER_COMPONENT_CONTRACT_REQUIRED");
                        verifiedFile(b.getJSONObject("program"));
                        Material material=loadMaterial(engine,b.getJSONObject("program").getString("path"));defaultMaterials.add(material);
                        MaterialInstance instance=material.createInstance();defaultInstances.add(instance);
                        JSONArray textures=b.getJSONArray("textures");
                        for(int t=0;t<textures.length();t++) {
                            JSONObject binding=textures.getJSONObject(t);Texture texture=loadImportedTexture(engine,binding);defaultTextures.add(texture);
                            TextureSampler sampler=new TextureSampler(TextureSampler.MinFilter.LINEAR,TextureSampler.MagFilter.LINEAR,TextureSampler.WrapMode.REPEAT);
                            sampler.setWrapModeS("CLAMP".equals(binding.getString("wrap_u"))?TextureSampler.WrapMode.CLAMP_TO_EDGE:TextureSampler.WrapMode.REPEAT);
                            sampler.setWrapModeT("CLAMP".equals(binding.getString("wrap_v"))?TextureSampler.WrapMode.CLAMP_TO_EDGE:TextureSampler.WrapMode.REPEAT);
                            instance.setParameter(binding.getString("parameter"),texture,sampler);
                        }
                        JSONArray scalars=b.optJSONArray("runtime_scalar_parameters");
                        if(scalars!=null)for(int s=0;s<scalars.length();s++) {
                            JSONObject scalar=scalars.getJSONObject(s);instance.setParameter(scalar.getString("uniform"),(float)scalar.getDouble("default"));
                        }
                        instance.setParameter("decalScreenFade",1f);instance.setParameter("decalLifetimeOpacity",1f);instance.setParameter("sceneColorPreExposure",1f);
                        if(sourceDefaults.put(b.getString("material"),instance)!=null)throw new IllegalArgumentException("SOURCE_DEFAULT_MATERIAL_IDENTITY_DUPLICATE");
                    }
                }
                java.util.Arrays.sort(plans);
                for(File file:plans) {
                    JSONObject plan=new JSONObject(new String(Files.readAllBytes(file.toPath()),StandardCharsets.UTF_8));
                    verifiedFile(plan.getJSONObject("source"));
                    float[] spawn={1,0,0,0,0,1,0,0,0,0,1,0,3,2,1,1};
                    int rejected=0;
                    for(String failureKind:new String[]{"engine","socket","nonfinite","parent"}) {
                        JSONObject bad=new JSONObject(plan.toString());float[] badSpawn=spawn.clone();
                        if("engine".equals(failureKind))bad.getJSONObject("source").put("engine","UNKNOWN");
                        if("socket".equals(failureKind))bad.getJSONArray("components").getJSONObject(0).put("attach_socket","UnboundSocket");
                        if("nonfinite".equals(failureKind))badSpawn[12]=Float.NaN;
                        if("parent".equals(failureKind))bad.getJSONArray("components").getJSONObject(0).put("parent_node","MISSING_SOURCE_PARENT");
                        try {
                            Object invalid=tree.getConstructor(Engine.class,Scene.class,String.class,JSONObject.class,float[].class)
                                .newInstance(engine,scene,"negative",bad,badSpawn);
                            tree.getMethod("close").invoke(invalid);throw new AssertionError("SOURCE_COMPONENT_BAD_INPUT_ACCEPTED "+failureKind);
                        }catch(java.lang.reflect.InvocationTargetException denied) {
                            if(!(denied.getCause() instanceof IllegalArgumentException))throw denied;rejected++;
                        }
                    }
                    Object resource=tree.getConstructor(Engine.class,Scene.class,String.class,JSONObject.class,float[].class)
                        .newInstance(engine,scene,plan.getJSONObject("source").getString("package"),plan,spawn);
                    try {
                        int volumeCount=0;
                        if(sourceVolumeMid!=null) {
                            SolumFilamentVfxComponentTree actual=(SolumFilamentVfxComponentTree)resource;
                            JSONArray components=plan.getJSONArray("components");
                            for(int n=0;n<components.length();n++) {
                                JSONObject c=components.getJSONObject(n);
                                if(!"DecalComponent".equals(c.getString("class")))continue;
                                MaterialInstance current=sourceVolumeMid;
                                if(!sourceDefaults.isEmpty()) {
                                    String identity=c.getJSONObject("properties").getJSONObject("DecalMaterial").getString("object");
                                    current=sourceDefaults.get(identity);
                                    if(current==null)throw new IllegalArgumentException("SOURCE_COMPONENT_DEFAULT_MATERIAL_UNBOUND:"+identity);
                                }
                                actual.member(c.getString("member_guid"),c.getString("member_name"),c.getString("native_class"))
                                    .attachSourceDecalVolume(current);volumeCount++;
                            }
                        }
                        JSONObject receipt=(JSONObject)tree.getMethod("verifyNativeState").invoke(resource);
                        int getterCount=0,missingRenderSlots=0,actorLocationReads=0,spawnLocationVectors=0;
                        int unavailableSourceControllers=0;
                        JSONObject currentActorBinding=null;
                        SolumVfxRuntime.OwnerCurrentDataSource currentActorInputs=null;
                        if(sourceRoutes!=null) {
                            JSONObject ownerBinding=null;JSONArray bindings=sourceRoutes.getJSONArray("bindings");
                            for(int i=0;i<bindings.length();i++)if(plan.getJSONObject("source").getString("package").equals(bindings.getJSONObject(i).getString("owner")))ownerBinding=bindings.getJSONObject(i);
                            if(ownerBinding==null)throw new IllegalArgumentException("SOURCE_COMPONENT_ORIGINAL_OWNER_BINDING_MISSING");
                            java.lang.reflect.Method binder;
                            try {binder=SolumVfxImportedSemanticAdapter.class.getMethod("ownerScsMemberInputs",JSONObject.class,tree);}
                            catch(NoSuchMethodException missing){throw new AssertionError("SOURCE_COMPONENT_GETTER_NATIVE_BINDING_MISSING",missing);}
                            SolumVfxRuntime.OwnerCurrentDataSource getters=(SolumVfxRuntime.OwnerCurrentDataSource)binder.invoke(null,ownerBinding,resource);
                            currentActorBinding=ownerBinding;currentActorInputs=getters;
                            unavailableSourceControllers=verifyOriginalLifecycleBoundary(ownerBinding,getters);
                            actorLocationReads=verifySourceActorLocationInputs(ownerBinding,getters,spawn);
                            spawnLocationVectors=verifySourceSpawnLocationVectors(ownerBinding,getters,spawn);
                            JSONObject wrongReceiver=new JSONObject(ownerBinding.toString());
                            JSONArray negativeRows=wrongReceiver.getJSONArray("data_contracts");boolean changed=false;
                            for(int n=0;n<negativeRows.length();n++) {
                                JSONObject row=negativeRows.getJSONObject(n);
                                if(!"K2_GetActorLocation".equals(row.optString("operation")))continue;
                                JSONArray pins=row.getJSONArray("pins");
                                for(int p=0;p<pins.length();p++)if("self".equals(pins.getJSONObject(p).getString("name"))) {
                                    pins.getJSONObject(p).put("linked_owner_pin_guids",new JSONArray().put("foreign.actor:pin"));changed=true;
                                }
                            }
                            if(changed) {
                                try {binder.invoke(null,wrongReceiver,resource);throw new AssertionError("SOURCE_ACTOR_FOREIGN_RECEIVER_ACCEPTED");}
                                catch(java.lang.reflect.InvocationTargetException denied) {
                                    if(!(denied.getCause() instanceof IllegalArgumentException)
                                            || !"imported_actor_location_current_receiver_unbound".equals(denied.getCause().getMessage()))throw denied;
                                }
                                rejected++;
                            }
                            JSONArray data=ownerBinding.getJSONArray("data_contracts");
                            for(int i=0;i<data.length();i++) {
                                JSONObject node=data.getJSONObject(i),member=node.optJSONObject("member_binding");
                                if(member==null || !"CURRENT_SCS_COMPONENT".equals(member.optString("kind")))continue;
                                JSONArray pins=node.getJSONArray("pins");
                                for(int p=0;p<pins.length();p++)if("OUTPUT".equals(pins.getJSONObject(p).getString("direction"))) {
                                    String pin=pins.getJSONObject(p).getString("identity");
                                    if(!getters.accepts(pin,SolumVfxRuntime.OwnerDataKind.OBJECT))throw new AssertionError("SOURCE_COMPONENT_GETTER_NOT_ADMITTED");
                                    SolumVfxRuntime.BoundOwnerData resolved=new SolumVfxRuntime.BoundOwnerData(
                                        new SolumVfxRuntime.OwnerDataInstruction[]{new SolumVfxRuntime.OwnerDataInstruction(pin,
                                            SolumVfxRuntime.OwnerDataKind.OBJECT,SolumVfxRuntime.OwnerDataOp.CURRENT,new String[0],null,null)},getters);
                                    resolved.beginInvocation();Object actual=resolved.read(pin).reference();
                                    int nativeEntity=(Integer)actual.getClass().getMethod("nativeEntity").invoke(actual);
                                    if(!engine.getTransformManager().hasComponent(nativeEntity))throw new AssertionError("SOURCE_COMPONENT_GETTER_NOT_ACTUAL_NATIVE");
                                    String sourceClass=member.getJSONObject("declaration").getJSONObject("node_properties")
                                        .getJSONObject("ComponentClass").getString("value_ue_text");
                                    if(sourceClass.endsWith("/Script/Engine.DecalComponent'")) {
                                        if(sourceVolumeMid!=null) {
                                            actual.getClass().getMethod("currentDecalSlot").invoke(actual);
                                            if(sourceDefaults.isEmpty())SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(engine.getRenderableManager(),
                                                engine.getRenderableManager().getInstance(nativeEntity),0,sourceVolumeMid);
                                            else {
                                                JSONObject declaration=member.getJSONObject("declaration");
                                                String memberGuid=declaration.getJSONObject("node_properties").getJSONObject("VariableGuid").getString("value_ue_text");
                                                // Native material proof uses source component identity,not getter display names.
                                                JSONObject c=null;JSONArray componentRows=plan.getJSONArray("components");
                                                for(int n=0;n<componentRows.length();n++)if(componentRows.getJSONObject(n).getString("member_guid").replace("-","")
                                                    .equalsIgnoreCase(memberGuid.replace("-","")))c=componentRows.getJSONObject(n);
                                                if(c==null)throw new IllegalArgumentException("SOURCE_DEFAULT_GETTER_COMPONENT_IDENTITY_MISSING");
                                                MaterialInstance current=sourceDefaults.get(c.getJSONObject("properties").getJSONObject("DecalMaterial").getString("object"));
                                                SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(engine.getRenderableManager(),engine.getRenderableManager().getInstance(nativeEntity),0,current);
                                            }
                                        } else try {actual.getClass().getMethod("currentDecalSlot").invoke(actual);
                                            throw new AssertionError("TRANSFORM_ONLY_SOURCE_COMPONENT_MISTAKEN_FOR_RENDER_SLOT");}
                                        catch(java.lang.reflect.InvocationTargetException absentSlot) {
                                            if(!(absentSlot.getCause() instanceof IllegalArgumentException)
                                                    || !"vfx_decal_current_native_slot_missing".equals(absentSlot.getCause().getMessage()))throw absentSlot;
                                            missingRenderSlots++;
                                        }
                                    }
                                    resolved.close();
                                    getterCount++;
                                }
                            }
                        }
                        JSONObject root=receipt.getJSONArray("components").getJSONObject(0);
                        String guid=root.getString("member_guid"),name=root.getString("member_name");
                        int entity=(Integer)tree.getMethod("memberEntity",String.class,String.class).invoke(resource,guid,name);
                        String separated=guid.substring(0,8)+"-"+guid.substring(8,16)+"-"+guid.substring(16,24)+"-"+guid.substring(24);
                        if(entity!=(Integer)tree.getMethod("memberEntity",String.class,String.class).invoke(resource,separated,name))
                            throw new AssertionError("SOURCE_COMPONENT_GUID_FORMAT_CHANGED_IDENTITY");
                        try {tree.getMethod("memberEntity",String.class,String.class).invoke(resource,guid,"FOREIGN_MEMBER");
                            throw new AssertionError("SOURCE_COMPONENT_WRONG_MEMBER_ACCEPTED");}
                        catch(java.lang.reflect.InvocationTargetException wrongMember) {
                            if(!(wrongMember.getCause() instanceof IllegalArgumentException))throw wrongMember;
                        }
                        float[] next=spawn.clone();next[12]=4;next[13]=3;
                        tree.getMethod("setSpawnTransform",float[].class).invoke(resource,(Object)next);
                        JSONObject moved=(JSONObject)tree.getMethod("verifyNativeState").invoke(resource);
                        if(currentActorBinding!=null && verifySourceActorLocationInputs(currentActorBinding,currentActorInputs,next)!=actorLocationReads)
                            throw new AssertionError("SOURCE_ACTOR_LOCATION_CURRENT_BINDINGS_CHANGED");
                        if(currentActorBinding!=null && verifySourceSpawnLocationVectors(currentActorBinding,currentActorInputs,next)!=spawnLocationVectors)
                            throw new AssertionError("SOURCE_SPAWN_VECTOR_CURRENT_BINDINGS_CHANGED");
                        if(receipt.getDouble("world_translation_sum_x")==moved.getDouble("world_translation_sum_x"))
                            throw new AssertionError("SOURCE_COMPONENT_ROOT_TRANSITION_NOT_CONSUMED");
                        receipts.put(new JSONObject().put("source",plan.getJSONObject("source"))
                            .put("initial",receipt).put("moved",moved).put("source_getter_outputs_consumed",getterCount)
                            .put("render_slot_references_not_yet_created",missingRenderSlots)
                            .put("original_component_volume_renderables",volumeCount)
                            .put("source_default_material_resources",sourceDefaults.size())
                            .put("current_actor_location_outputs",actorLocationReads)
                            .put("current_actor_location_movement_verified",actorLocationReads>0)
                            .put("original_spawn_location_vectors_verified",spawnLocationVectors)
                            .put("source_lifecycle_calls_rejected_controller_unavailable",unavailableSourceControllers)
                            .put("source_lifecycle_calls_physically_executed",0)
                            .put("lifecycle_boundary",new JSONObject()
                                .put("OWNER","SolumVfxRuntime.OwnerLifecycleActions/current source component controller")
                                .put("REASON_CODE",unavailableSourceControllers>0?"CURRENT_SOURCE_CONTROLLER_UNAVAILABLE":"NO_LIFECYCLE_CALL_IN_THIS_OWNER")
                                .put("INPUT_STATE",plan.getJSONObject("source").getString("package"))
                                .put("EXPECTED","Original typed source receivers bound to actual controller before native lifecycle effects")
                                .put("ACTUAL",unavailableSourceControllers+" source calls rejected;0 source controller effects")
                                .put("ACTION_TAKEN","Fail closed;no preset/instant hide substitution;11/17 remains OPEN")
                                .put("proof_scope","ISOLATED_ORIGINAL_CALL_INPUTS_NOT_FULL_ACTOR_PROGRAM"))
                            .put("rejected_negative_inputs",rejected).put("world_clock_fixture",true)
                            .put("particle_execution",false).put("full_actor_execution",false));
                        engine.getTransformManager().destroy(entity);
                        if(actorLocationReads>0) {
                            try {verifySourceActorLocationInputs(currentActorBinding,currentActorInputs,next);
                                throw new AssertionError("SOURCE_ACTOR_LOCATION_STALE_GENERATION_ACCEPTED");}
                            catch(IllegalStateException expectedStale) { }
                        }
                        try {tree.getMethod("readWorldTransform",String.class,String.class,float[].class)
                                .invoke(resource,guid,name,new float[16]);throw new AssertionError("SOURCE_COMPONENT_STALE_NATIVE_GENERATION_ACCEPTED");}
                        catch(java.lang.reflect.InvocationTargetException staleNative) {
                            if(!(staleNative.getCause() instanceof IllegalStateException))throw staleNative;
                        }
                    } finally {tree.getMethod("close").invoke(resource);}
                    try {tree.getMethod("verifyNativeState").invoke(resource);throw new AssertionError("STALE_SOURCE_COMPONENT_ACCEPTED");}
                    catch(java.lang.reflect.InvocationTargetException stale) {
                        if(!(stale.getCause() instanceof IllegalStateException))throw stale;
                    }
                }
                // Coexistence matters: packed slots are relocated by deletion of
                // a different Actor. The previous serial test cannot detect it.
                java.util.ArrayList<SolumFilamentVfxComponentTree> concurrent=new java.util.ArrayList<>();
                java.util.ArrayList<SolumFilamentVfxMaterialScalars.CurrentDecalSlot> liveSlots=new java.util.ArrayList<>();
                int survivingOwners=0,sourceAssetReads=0,relocatedTransforms=0;
                java.util.HashMap<Integer,Integer> oldSlots=new java.util.HashMap<>();
                try {
                    for(File file:plans) {
                        JSONObject plan=new JSONObject(new String(Files.readAllBytes(file.toPath()),StandardCharsets.UTF_8));
                        float[] pose={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};
                        SolumFilamentVfxComponentTree current=new SolumFilamentVfxComponentTree(engine,scene,
                            "coexisting:"+plan.getJSONObject("source").getString("package"),plan,pose);
                        concurrent.add(current);
                        JSONArray rows=plan.getJSONArray("components");
                        for(int n=0;n<rows.length();n++) {
                            JSONObject c=rows.getJSONObject(n);
                            SolumFilamentVfxComponentTree.SourceComponent member=current.member(
                                c.getString("member_guid"),c.getString("member_name"),c.getString("native_class"));
                            oldSlots.put(member.nativeEntity(),engine.getTransformManager().getInstance(member.nativeEntity()));
                            if("NiagaraComponent".equals(c.getString("class"))) {
                                String expected=c.getJSONObject("properties").getJSONObject("Asset").getString("object");
                                if(!member.sourceParticleAsset().equals(expected))throw new AssertionError("SOURCE_PARTICLE_ASSET_SUBSTITUTED");
                                member.readCurrentWorldTransform(new float[16]);sourceAssetReads++;
                            }
                            if(sourceVolumeMid!=null && "DecalComponent".equals(c.getString("class"))) {
                                member.attachSourceDecalVolume(sourceVolumeMid);
                                if(concurrent.size()>1)liveSlots.add(member.currentDecalSlot());
                            }
                        }
                    }
                    concurrent.get(0).close();
                    for(int n=1;n<concurrent.size();n++) {
                        SolumFilamentVfxComponentTree current=concurrent.get(n);
                        JSONObject state=current.verifyNativeState();
                        JSONArray rows=state.getJSONArray("components");
                        for(int k=0;k<rows.length();k++) {
                            int entity=rows.getJSONObject(k).getInt("entity");
                            if(oldSlots.get(entity)!=engine.getTransformManager().getInstance(entity))relocatedTransforms++;
                        }
                        float[] moved={1,0,0,0,0,1,0,0,0,0,1,0,n,2,3,1};
                        current.setSpawnTransform(moved);current.verifyNativeState();survivingOwners++;
                    }
                    if(relocatedTransforms==0)throw new AssertionError("PACKED_RELOCATION_CONTROL_NOT_EXERCISED");
                    for(SolumFilamentVfxMaterialScalars.CurrentDecalSlot slot:liveSlots)slot.restore();
                } finally {for(int n=concurrent.size()-1;n>=0;n--)concurrent.get(n).close();}
                JSONObject truth=new JSONObject().put("status","NATIVE_COMPONENT_TREE_PARTIAL_PASS")
                    .put("coexisting_owner_count",6).put("surviving_owners_after_sibling_release",survivingOwners)
                    .put("relocated_transform_slots",relocatedTransforms).put("source_particle_asset_reads",sourceAssetReads)
                    .put("surviving_decal_slot_restores",liveSlots.size())
                    .put("owners",receipts).put("source_spawn_event_executed",false)
                    .put("full_actor_execution",false).put("visual_parity","UNASSESSED");
                File output=new File(args[2]);if(!output.isDirectory() && !output.mkdirs())throw new IllegalStateException("TREE_OUTPUT");
                Files.write(new File(output,"truth.json").toPath(),truth.toString(2).getBytes(StandardCharsets.UTF_8));
                System.out.println("SOURCE_COMPONENT_TREE_NATIVE_PASS owners="+receipts.length());
            } finally {
                if(sourceVolumeMid!=null)engine.destroyMaterialInstance(sourceVolumeMid);
                if(sourceVolumeMaterial!=null)engine.destroyMaterial(sourceVolumeMaterial);
                for(MaterialInstance instance:defaultInstances)engine.destroyMaterialInstance(instance);
                for(Material material:defaultMaterials)engine.destroyMaterial(material);
                for(Texture texture:defaultTextures)engine.destroyTexture(texture);
                engine.destroyScene(scene);engine.destroy();
            }
            return;
        }
        if((args.length==5 || args.length==6 || args.length==7) && "--source-owner-decal".equals(args[0])) {
            JSONObject packet=new JSONObject(new String(Files.readAllBytes(new File(args[2]).toPath()),StandardCharsets.UTF_8));
            JSONObject members=new JSONObject(new String(Files.readAllBytes(new File(args[3]).toPath()),StandardCharsets.UTF_8));
            JSONObject owners=args.length>=6?new JSONObject(new String(Files.readAllBytes(new File(args[5]).toPath()),StandardCharsets.UTF_8)):null;
            JSONObject timelines=args.length==7?new JSONObject(new String(Files.readAllBytes(new File(args[6]).toPath()),StandardCharsets.UTF_8)):null;
            JSONObject selected=null,member=null;
            java.util.HashSet<String> parents=new java.util.HashSet<>();
            java.util.HashSet<String> ownerNames=new java.util.HashSet<>();
            JSONArray tested=new JSONArray();
            if(!"solum.vfx-runtime-binding-plan/v1".equals(packet.getString("schema"))
                    || !"solum.owner-material-scalar-bindings/v1".equals(members.getString("schema")))
                throw new IllegalArgumentException("SOURCE_DECAL_PACKET_SCHEMA");
            JSONArray bindings=packet.getJSONArray("bindings");
            for(int i=0;i<bindings.length();i++) {
                JSONObject b=bindings.getJSONObject(i);
                if(!"PROJECTED_DECAL".equals(b.getString("consumer")) || !b.has("program")
                        || !"CURRENT_NAMED_MATERIAL_PARAMETER_EXECUTOR_REQUIRED".equals(b.optString("reason_code")))continue;
                JSONObject render=b.optJSONObject("decal_render_contract");
                if(render==null || !"5.1.1".equals(render.optString("source_engine"))
                        || !"MOBILE_NON_STRATA".equals(render.optString("stage"))
                        || !"FULL_RES_CURRENT_OPAQUE_COLOR_COPY".equals(render.optString("depth_source")))
                    throw new IllegalArgumentException("SOURCE_DECAL_CURRENT_STAGE_CONTRACT_REQUIRED");
                JSONArray source=members.getJSONArray("bindings");
                for(int j=0;j<source.length();j++) {
                    JSONObject m=source.getJSONObject(j);
                    if(m.getString("owner").equals(b.getString("owner"))
                            && m.getString("material_parent").equals(b.getString("material"))) {
                        selected=b;member=m;break;
                    }
                }
                if(selected!=null && (owners==null?parents.add(selected.getString("material")):ownerNames.add(member.getString("owner")))) {
                    parents.add(selected.getString("material"));
                    File output=new File(args[4],"parent-"+tested.length());
                    if(!output.isDirectory() && !output.mkdirs())throw new IllegalStateException("SOURCE_DECAL_OUTPUT_CREATE");
                    JSONObject currentOwner=null;
                    if(owners!=null) {
                        JSONArray rows=owners.getJSONArray("bindings");
                        for(int r=0;r<rows.length();r++)if(member.getString("owner").equals(rows.getJSONObject(r).getString("owner"))) {
                            if(currentOwner!=null)throw new IllegalArgumentException("SOURCE_DECAL_DUPLICATE_OWNER");
                            currentOwner=rows.getJSONObject(r);
                        }
                        if(currentOwner==null)throw new IllegalArgumentException("SOURCE_DECAL_ORIGINAL_OWNER_MISSING");
                    }
                    JSONObject currentTimeline=null;
                    if(timelines!=null) {
                        JSONArray rows=timelines.getJSONArray("bindings");
                        for(int r=0;r<rows.length();r++)if(member.getString("owner").equals(rows.getJSONObject(r).getString("owner"))) {
                            if(currentTimeline!=null)throw new IllegalArgumentException("SOURCE_DECAL_DUPLICATE_TIMELINE");
                            currentTimeline=rows.getJSONObject(r);
                        }
                        if(currentTimeline==null)throw new IllegalArgumentException("SOURCE_DECAL_CURRENT_TIMELINE_MISSING");
                    }
                    projectedDecal(args[1],selected.getJSONObject("program").getString("path"),output,selected,member,currentOwner,members,currentTimeline);
                    JSONObject result=new JSONObject(new String(Files.readAllBytes(new File(output,"truth.json").toPath()),StandardCharsets.UTF_8));
                    tested.put(result);
                }
                selected=null;member=null;
            }
            if(tested.length()==0)throw new IllegalArgumentException("SOURCE_DECAL_COMPATIBLE_MEMBER_MISSING");
            JSONObject result=new JSONObject().put("schema","solum.source-decal-batch-proof/v1")
                .put("status","PASS").put("unique_parents",parents.size()).put("tested_source_owners",tested.length()).put("results",tested)
                .put("source_owner_graph_executed",false).put("whole_vfx_parity","NOT_TESTED")
                .put("performance","NOT_MEASURED");
            Files.write(new File(args[4],"truth.json").toPath(),result.toString(2).getBytes(StandardCharsets.UTF_8));
            System.out.println("SOURCE_DECAL_BATCH_PASS UNIQUE_PARENTS="+parents.size()+" SOURCE_OWNERS="+tested.length());
            return;
        }
        if(args.length==4 && "--shared-projection".equals(args[0])) {
            sharedProjection(args[1],args[2],new File(args[3]));return;
        }
        if(args.length==4 && "--projected-decal".equals(args[0])) {
            projectedDecal(args[1],args[2],new File(args[3]));return;
        }
        Thread.setDefaultUncaughtExceptionHandler((thread, failure) -> {
            System.err.println("DEPTH_PROOF_FATAL OWNER=" + thread.getName()
                + " REASON=" + failure.getClass().getName());
            failure.printStackTrace(System.err);
            System.exit(1);
        });
        if (args.length != 6 && args.length != 7)
            throw new IllegalArgumentException("DEPTH_PROOF_ARGS_REQUIRED");
        File output = new File(args[5]);
        if (!output.isDirectory() && !output.mkdirs())
            throw new IllegalStateException("DEPTH_PROOF_OUTPUT_CREATE_FAILED");
        Filament.init();
        Engine engine = Engine.create(Engine.Backend.VULKAN);
        if (engine == null) throw new IllegalStateException("DEPTH_PROOF_VULKAN_UNAVAILABLE");
        Scene scene = engine.createScene();
        Renderer renderer = engine.createRenderer();
        Renderer.ClearOptions clear = new Renderer.ClearOptions();
        clear.clear = true;
        clear.clearColor = new float[]{0.02f, 0.03f, 0.04f, 1.0f};
        renderer.setClearOptions(clear);
        int cameraEntity = EntityManager.get().create();
        Camera camera = engine.createCamera(cameraEntity);
        camera.setProjection(50, 1.0, 0.1, 100.0, Camera.Fov.VERTICAL);
        camera.lookAt(0, 0, 5, 0, 0, 0, 0, 1, 0);
        View view = engine.createView();
        view.setScene(scene);
        view.setCamera(camera);
        view.setViewport(new Viewport(0, 0, WIDTH, HEIGHT));
        view.setSampleCount(1);
        view.setPostProcessingEnabled(false);
        View.AmbientOcclusionOptions ao = view.getAmbientOcclusionOptions();
        ao.enabled = false;
        view.setAmbientOcclusionOptions(ao);
        SwapChain swap = engine.createSwapChain(WIDTH, HEIGHT, SwapChainFlags.CONFIG_READABLE);
        Material opaque = loadMaterial(engine, args[0]);
        Material control = loadMaterial(engine, args[1]);
        Material faded = loadMaterial(engine, args[2]);
        Material sceneOnly = loadMaterial(engine, args[3]);
        Material fragmentOnly = loadMaterial(engine, args[4]);
        MaterialInstance opaqueInstance = opaque.createInstance();
        MaterialInstance controlInstance = control.createInstance();
        MaterialInstance fadedInstance = faded.createInstance();
        MaterialInstance sceneOnlyInstance = sceneOnly.createInstance();
        MaterialInstance fragmentOnlyInstance = fragmentOnly.createInstance();
        Material imported = null;
        MaterialInstance importedInstance = null;
        Texture importedTexture = null;
        Texture whiteControlTexture = null;
        TextureSampler importedSampler = null;
        JSONObject importedBinding = null;
        if (args.length == 7) {
            JSONObject plan = new JSONObject(new String(Files.readAllBytes(
                new File(args[6]).toPath()), StandardCharsets.UTF_8));
            if (!"solum.vfx-runtime-binding-plan/v1".equals(plan.getString("schema")))
                throw new IllegalArgumentException("IMPORTED_BINDING_PLAN_SCHEMA");
            JSONArray bindings = plan.getJSONArray("bindings");
            for (int i = 0; i < bindings.length(); i++) {
                JSONObject candidate = bindings.getJSONObject(i);
                if ("MESH".equals(candidate.getString("consumer"))
                        && "HOST_BINDABLE_PHYSICAL_UNVERIFIED".equals(candidate.getString("state"))
                        && candidate.getJSONArray("textures").length() == 1
                        && "TSF_G8".equals(candidate.getJSONArray("textures")
                            .getJSONObject(0).getString("source_format"))) {
                    importedBinding = candidate;
                    break;
                }
            }
            if (importedBinding == null)
                throw new IllegalArgumentException("IMPORTED_BINDING_COMPATIBLE_MESH_MISSING");
            byte[] programBytes = verifiedFile(importedBinding.getJSONObject("program"));
            ByteBuffer programPayload = ByteBuffer.allocateDirect(programBytes.length)
                .order(ByteOrder.nativeOrder());
            programPayload.put(programBytes).flip();
            imported = new Material.Builder().payload(programPayload,
                programBytes.length).build(engine);
            importedInstance = imported.createInstance();
            JSONObject textureRow = importedBinding.getJSONArray("textures").getJSONObject(0);
            importedTexture = loadImportedTexture(engine, textureRow);
            importedSampler = new TextureSampler(TextureSampler.MinFilter.LINEAR,
                TextureSampler.MagFilter.LINEAR, TextureSampler.WrapMode.REPEAT);
            importedInstance.setParameter(textureRow.getString("parameter"), importedTexture,
                importedSampler);
            whiteControlTexture = solidWhiteTexture(engine);
            importedInstance.setParameter("dynamic0Bound", true);
            importedInstance.setParameter("uvFlipV", 0.0f);
            System.out.println("IMPORTED_BINDING_LOADED OWNER=" + importedBinding.getString("owner")
                + " PROGRAM_SHA=" + importedBinding.getJSONObject("program").getString("sha256")
                + " TEXTURE_SHA=" + textureRow.getString("sha256")
                + " COLOR_SPACE=" + textureRow.getString("color_space")
                + " FILTER=DIAGNOSTIC_LINEAR_UNVERIFIED");
        }
        Quad background = new Quad(engine, scene, opaqueInstance, false);
        Quad transparent = new Quad(engine, scene, controlInstance, true);
        RenderableManager renderables = engine.getRenderableManager();
        int transparentInstance = renderables.getInstance(transparent.entity);
        HandlerThread thread = new HandlerThread("VfxDepthProofReadback");
        thread.start();
        Handler readback = new Handler(thread.getLooper());
        try {
            stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                controlInstance, false, output, "A0_SOURCE");
            stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                controlInstance, true, output, "B0_OPTIN_CONTROL");
            stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                fadedInstance, true, output, "B1_DEPTHFADE");
            stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                sceneOnlyInstance, true, output, "B1A_SCENE_DEPTH_ONLY");
            stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                fragmentOnlyInstance, true, output, "B1B_FRAGMENT_DEPTH_ONLY");
            background.setZ(-0.5f);
            stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                sceneOnlyInstance, true, output, "B1C_SCENE_DEPTH_OFFSET");
            stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                fadedInstance, true, output, "B2_DEPTH_OFFSET");
            background.setZ(0.5f);
            stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                controlInstance, true, output, "B3_OCCLUSION_CONTROL");
            background.setZ(0.0f);
            if (importedInstance != null) {
                stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                    importedInstance, false, output, "B_IMPORTED_BINDING");
                importedInstance.setParameter(importedBinding.getJSONArray("textures")
                    .getJSONObject(0).getString("parameter"), whiteControlTexture, importedSampler);
                stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                    importedInstance, false, output, "B_IMPORTED_WHITE_TEXTURE_CONTROL");
                System.out.println("IMPORTED_BINDING_PHYSICAL_FRAME=YES OWNER="
                    + importedBinding.getString("owner") + " SINGLE_FIXTURE_RENDERABLE=YES"
                    + " TEXTURE_CAUSAL_CONTROL=CAPTURED"
                    + " QUALITY=UNVERIFIED_DIAGNOSTIC_GEOMETRY");
            }
            stage(engine, renderer, view, swap, readback, renderables, transparentInstance,
                controlInstance, false, output, "A1_SOURCE_RESTORE");
            System.out.println("DEPTH_PROOF_COMPLETED=YES BACKEND=VULKAN"
                + " MATERIALS=IMPORTER_OUTPUT_ADAPTER SOURCE_RESTORED=YES");
        } finally {
            thread.quitSafely();
            engine.flushAndWait();
            transparent.destroy(engine, scene);
            background.destroy(engine, scene);
            engine.destroyMaterialInstance(fadedInstance);
            engine.destroyMaterialInstance(sceneOnlyInstance);
            engine.destroyMaterialInstance(fragmentOnlyInstance);
            engine.destroyMaterialInstance(controlInstance);
            engine.destroyMaterialInstance(opaqueInstance);
            if (importedInstance != null) engine.destroyMaterialInstance(importedInstance);
            if (importedTexture != null) engine.destroyTexture(importedTexture);
            if (whiteControlTexture != null) engine.destroyTexture(whiteControlTexture);
            if (imported != null) engine.destroyMaterial(imported);
            engine.destroyMaterial(faded);
            engine.destroyMaterial(sceneOnly);
            engine.destroyMaterial(fragmentOnly);
            engine.destroyMaterial(control);
            engine.destroyMaterial(opaque);
            engine.destroySwapChain(swap);
            engine.destroyView(view);
            engine.destroyCameraComponent(cameraEntity);
            EntityManager.get().destroy(cameraEntity);
            engine.destroyRenderer(renderer);
            engine.destroyScene(scene);
            engine.destroy();
        }
    }
}
