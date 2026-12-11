package com.solum.engine.vfx;

import com.google.android.filament.*;
import android.os.Handler;
import android.os.HandlerThread;
import java.nio.*;
import java.nio.file.*;
import java.util.concurrent.*;
import org.json.JSONObject;

/** Bounded real JNI/pixel canary. NOT imported-owner/decal/effect parity. */
public final class SolumVfxMaterialSlotPhysicalProof {
    private static final int SIZE=64;
    private static final String GUID="11111111111111111111111111111111";
    /** Controlled diagnostic graph, not source Blueprint or a decal adapter. */
    private static final class NativeWorkflow implements SolumVfxRuntime.OwnerExecutionPort {
        final Engine engine;final MaterialInstance parent;final RenderableManager manager;final int component;
        SolumFilamentVfxMaterialScalars.OwnedInstance member;
        final SolumVfxRuntime.OwnerInstanceData fields=new SolumVfxRuntime.OwnerInstanceData(
            new SolumVfxRuntime.OwnerInstanceData.Declaration[]{
                new SolumVfxRuntime.OwnerInstanceData.Declaration("DiagnosticCreate.return",SolumVfxRuntime.OwnerDataKind.OBJECT,
                    new String[]{"DiagnosticCreate.return"}),
                new SolumVfxRuntime.OwnerInstanceData.Declaration(GUID,SolumVfxRuntime.OwnerDataKind.OBJECT,
                    new String[]{"DiagnosticMember.get"})});
        final SolumVfxRuntime.BoundOwnerData data=new SolumVfxRuntime.BoundOwnerData(
            new SolumVfxRuntime.OwnerDataInstruction[]{
                new SolumVfxRuntime.OwnerDataInstruction("DiagnosticCreate.return",SolumVfxRuntime.OwnerDataKind.OBJECT,
                    SolumVfxRuntime.OwnerDataOp.CURRENT,new String[0],null,null),
                new SolumVfxRuntime.OwnerDataInstruction("DiagnosticMember.get",SolumVfxRuntime.OwnerDataKind.OBJECT,
                    SolumVfxRuntime.OwnerDataOp.CURRENT,new String[0],null,null),
                new SolumVfxRuntime.OwnerDataInstruction("DiagnosticParameter",SolumVfxRuntime.OwnerDataKind.NAME,
                    SolumVfxRuntime.OwnerDataOp.LITERAL,new String[0],null,"Gradient"),
                new SolumVfxRuntime.OwnerDataInstruction("DiagnosticValue",SolumVfxRuntime.OwnerDataKind.FLOAT,
                    SolumVfxRuntime.OwnerDataOp.LITERAL,new String[0],new double[]{.8},null)},fields);
        final SolumFilamentVfxMaterialScalars.NativeScalarActions scalarAction=new SolumFilamentVfxMaterialScalars.NativeScalarActions(
            "diagnostic.slot.canary",new SolumFilamentVfxMaterialScalars.NativeScalarCall[]{
                new SolumFilamentVfxMaterialScalars.NativeScalarCall("DiagnosticUpdate","DiagnosticUpdate.in",
                    "DiagnosticMember.get","DiagnosticParameter","DiagnosticValue","DiagnosticUpdate.then",GUID,"diagnosticMember")});
        int creates,assignments,updates,restores;boolean wrongMidRejected;
        NativeWorkflow(Engine engine,MaterialInstance parent,RenderableManager manager,int component) {
            this.engine=engine;this.parent=parent;this.manager=manager;this.component=component;
        }
        public void bindOwner(SolumVfxRuntime.BoundOwnerExecution owner) {scalarAction.bindOwner(owner);}
        public boolean accepts(String node,String operation,String input) {
            return node.equals(operation) && input.equals(operation+".in")
                && (operation.equals("DiagnosticCreate") || operation.equals("DiagnosticAssign")
                    || operation.equals("DiagnosticUpdate") || operation.equals("DiagnosticRestore"));
        }
        public void execute(String node,String operation,String input,SolumVfxRuntime.BoundOwnerExecution owner) {
            if(operation.equals("DiagnosticCreate")) {
                if(member!=null)throw new IllegalStateException("CANARY_DUPLICATE_CREATE");
                member=SolumFilamentVfxMaterialScalars.createOwned(engine,parent,"diagnostic.slot.canary",GUID,
                    "diagnosticMember","/Diagnostic/SlotCanary.SlotCanary",
                    new SolumFilamentVfxMaterialScalars.Scalar[]{new SolumFilamentVfxMaterialScalars.Scalar(
                        "Gradient","ueScalar_2523561c32e9d8df",.25f)},new SolumVfxRuntime.OwnerTimelinePort() {
                        public void writeFloat(String property,String pin,float value) { }
                        public void writeDirection(String property,boolean reverse) { }
                        public void resume(String pin) {owner.resume(pin);}
                    });
                creates++;
                fields.publishReference("DiagnosticCreate.return",member);
                try {SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,component,0,member.material());}
                catch(IllegalStateException expected) {wrongMidRejected=true;}
                if(!wrongMidRejected)throw new IllegalStateException("NATIVE_SLOT_CANARY_FALSE_RECEIPT");
                owner.resume("DiagnosticCreate.then");
            } else if(operation.equals("DiagnosticAssign")) {
                SolumFilamentVfxMaterialScalars.OwnedInstance current=currentMember();
                manager.setMaterialInstanceAt(component,0,current.material());
                SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,component,0,current.material());
                assignments++;owner.resume("DiagnosticAssign.then");
            } else if(operation.equals("DiagnosticUpdate")) {
                data.beginInvocation();scalarAction.execute(node,"SetScalarParameterValue",input,data,owner);
                updates++;
            } else if(operation.equals("DiagnosticRestore")) {
                manager.setMaterialInstanceAt(component,0,parent);
                SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,component,0,parent);
                member.close();member.close();restores++;owner.resume("DiagnosticRestore.then");
            } else throw new IllegalArgumentException("CANARY_UNADMITTED_OPERATION");
        }
        private SolumFilamentVfxMaterialScalars.OwnedInstance currentMember() {
            data.beginInvocation();Object current=data.read("DiagnosticMember.get").reference();
            if(!(current instanceof SolumFilamentVfxMaterialScalars.OwnedInstance))
                throw new IllegalStateException("CANARY_CURRENT_MEMBER_MISSING");
            return (SolumFilamentVfxMaterialScalars.OwnedInstance)current;
        }
        public void invalidated() {scalarAction.invalidated();data.close();fields.close();}
        SolumVfxRuntime.BoundOwnerExecution bind() {
            String[] ops={"DiagnosticCreate","DiagnosticAssign","DiagnosticUpdate","DiagnosticRestore"};
            SolumVfxRuntime.OwnerExecutionInput[] inputs=new SolumVfxRuntime.OwnerExecutionInput[5];
            for(int i=0;i<4;i++)inputs[i]=new SolumVfxRuntime.OwnerExecutionInput(ops[i]+".in",ops[i],ops[i],null);
            inputs[4]=new SolumVfxRuntime.OwnerExecutionInput("DiagnosticSet.in","DiagnosticSet","K2Node_VariableSet",null);
            SolumVfxRuntime.OwnerVariableSetActions setters=new SolumVfxRuntime.OwnerVariableSetActions(
                new SolumVfxRuntime.OwnerVariableSetBinding[]{new SolumVfxRuntime.OwnerVariableSetBinding(
                    "DiagnosticSet","DiagnosticSet.in",GUID,"DiagnosticCreate.return","DiagnosticSet.then")},fields,data,this);
            return new SolumVfxRuntime.BoundOwnerExecution(inputs,new SolumVfxRuntime.OwnerExecutionRoute[]{
                new SolumVfxRuntime.OwnerExecutionRoute("Begin",new String[]{"DiagnosticCreate.in"}),
                new SolumVfxRuntime.OwnerExecutionRoute("DiagnosticCreate.then",new String[]{"DiagnosticSet.in"}),
                new SolumVfxRuntime.OwnerExecutionRoute("DiagnosticSet.then",new String[]{"DiagnosticAssign.in"}),
                new SolumVfxRuntime.OwnerExecutionRoute("DiagnosticAssign.then",new String[0]),
                new SolumVfxRuntime.OwnerExecutionRoute("Update",new String[]{"DiagnosticUpdate.in"}),
                new SolumVfxRuntime.OwnerExecutionRoute("DiagnosticUpdate.then",new String[0]),
                new SolumVfxRuntime.OwnerExecutionRoute("Restore",new String[]{"DiagnosticRestore.in"}),
                new SolumVfxRuntime.OwnerExecutionRoute("DiagnosticRestore.then",new String[0])},setters);
        }
    }
    private static int red(Engine engine,Renderer renderer,View view,SwapChain swap,Handler handler) throws Exception {
        boolean begun=false;
        for(int i=0;i<8;i++) {
            if(renderer.beginFrame(swap,System.nanoTime())) {begun=true;break;}
            Thread.sleep(4);
        }
        if(!begun)throw new IllegalStateException("NATIVE_SLOT_CANARY_FRAME_NOT_ACCEPTED");
        ByteBuffer pixels=ByteBuffer.allocateDirect(SIZE*SIZE*4);
        CountDownLatch done=new CountDownLatch(1);
        renderer.render(view);
        renderer.readPixels(0,0,SIZE,SIZE,new Texture.PixelBufferDescriptor(pixels,
            Texture.Format.RGBA,Texture.Type.UBYTE,1,0,0,0,handler,done::countDown));
        renderer.endFrame();engine.flushAndWait();
        if(!done.await(10,TimeUnit.SECONDS))throw new IllegalStateException("NATIVE_SLOT_CANARY_READBACK_TIMEOUT");
        return pixels.get((SIZE/2*SIZE+SIZE/2)*4)&255;
    }
    public static void main(String[] args) throws Exception {
        System.out.println("NATIVE_SLOT_PHASE=JAVA_MAIN_ENTERED");
        Filament.init();Engine engine=Engine.create(Engine.Backend.VULKAN);
        System.out.println("NATIVE_SLOT_PHASE=VULKAN_ENGINE_CREATED");
        if(engine==null)throw new IllegalStateException("NATIVE_SLOT_CANARY_VULKAN_UNAVAILABLE");
        HandlerThread thread=new HandlerThread("NativeSlotCanaryReadback");thread.start();
        Handler handler=new Handler(thread.getLooper());
        Material program=null;MaterialInstance parent=null;
        SolumFilamentVfxMaterialScalars.OwnedInstance child=null;
        NativeWorkflow workflow=null;SolumVfxRuntime.BoundOwnerExecution owner=null;
        VertexBuffer vertices=null;IndexBuffer indices=null;Scene scene=null;
        Renderer renderer=null;View view=null;SwapChain swap=null;int entity=0,cameraEntity=0;
        try {
            byte[] payload=Files.readAllBytes(Paths.get(args[0]));
            ByteBuffer binary=ByteBuffer.allocateDirect(payload.length);binary.put(payload).flip();
            program=new Material.Builder().payload(binary,payload.length).build(engine);
            parent=program.createInstance();parent.setParameter("ueScalar_2523561c32e9d8df",.25f);
            scene=engine.createScene();renderer=engine.createRenderer();view=engine.createView();
            Renderer.ClearOptions clear=new Renderer.ClearOptions();clear.clear=true;
            clear.clearColor=new float[]{0,0,0,1};renderer.setClearOptions(clear);
            cameraEntity=EntityManager.get().create();Camera camera=engine.createCamera(cameraEntity);
            camera.setProjection(45,1,.1,100,Camera.Fov.VERTICAL);
            camera.lookAt(0,0,3,0,0,0,0,1,0);camera.setExposure(1);
            view.setCamera(camera);view.setScene(scene);view.setViewport(new Viewport(0,0,SIZE,SIZE));
            view.setPostProcessingEnabled(false);swap=engine.createSwapChain(SIZE,SIZE,SwapChainFlags.CONFIG_READABLE);
            vertices=new VertexBuffer.Builder().vertexCount(3).bufferCount(1)
                .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,28)
                .attribute(VertexBuffer.VertexAttribute.TANGENTS,0,VertexBuffer.AttributeType.FLOAT4,12,28).build(engine);
            FloatBuffer points=ByteBuffer.allocateDirect(3*28).order(ByteOrder.nativeOrder()).asFloatBuffer();
            for(float[] p:new float[][]{{-2,-2,0},{2,-2,0},{0,2,0}})points.put(p).put(0).put(0).put(0).put(1);
            points.flip();vertices.setBufferAt(engine,0,points);
            indices=new IndexBuffer.Builder().indexCount(3).bufferType(IndexBuffer.Builder.IndexType.USHORT).build(engine);
            ShortBuffer ids=ByteBuffer.allocateDirect(6).order(ByteOrder.nativeOrder()).asShortBuffer();ids.put(new short[]{0,1,2}).flip();indices.setBuffer(engine,ids);
            entity=EntityManager.get().create();
            new RenderableManager.Builder(1).geometry(0,RenderableManager.PrimitiveType.TRIANGLES,vertices,indices)
                .material(0,parent).boundingBox(new Box(0,0,0,2,2,.01f)).culling(false)
                .castShadows(false).receiveShadows(false).build(engine,entity);scene.addEntity(entity);
            RenderableManager manager=engine.getRenderableManager();int component=manager.getInstance(entity);
            SolumFilamentVfxMaterialScalars.verifyRenderableAssignment(manager,component,0,parent);
            int source=red(engine,renderer,view,swap,handler);
            System.out.println("NATIVE_SLOT_PHASE=SOURCE_PIXEL_READBACK red="+source);
            workflow=new NativeWorkflow(engine,parent,manager,component);owner=workflow.bind();
            owner.resume("Begin");child=workflow.member;
            System.out.println("NATIVE_SLOT_PHASE=OWNER_CREATE_SET_ASSIGN_COMPLETE");
            owner.resume("Update");
            System.out.println("NATIVE_SLOT_PHASE=OWNER_TYPED_SCALAR_COMPLETE");
            int changed=red(engine,renderer,view,swap,handler);
            owner.resume("Restore");owner.close();
            boolean releasedOwnerRejected=false;
            try {owner.resume("Update");}catch(IllegalStateException expected) {releasedOwnerRejected=true;}
            boolean staleRejected=false;
            try {child.scalars.setMaterialScalar(GUID,"diagnosticMember","Gradient",1);}
            catch(IllegalStateException expected) {staleRejected=true;}
            int restore=red(engine,renderer,view,swap,handler);
            if(source<=0 || changed<=source+20 || Math.abs(restore-source)>1 || !staleRejected
                    || !releasedOwnerRejected || workflow.creates!=1 || workflow.assignments!=1
                    || workflow.updates!=1 || workflow.restores!=1)
                throw new IllegalStateException("NATIVE_SLOT_CANARY_PIXEL_OR_RESTORE_FAILURE:"+source+","+changed+","+restore);
            JSONObject result=new JSONObject().put("schema","solum.native-material-slot-canary/v1")
                .put("status","PASS").put("source_red",source).put("changed_red",changed).put("restore_red",restore)
                .put("wrong_mid_rejected",true).put("stale_write_rejected",true)
                .put("canonical_owner_execution",true).put("released_owner_rejected",releasedOwnerRejected)
                .put("canonical_instance_member_storage",true)
                .put("canonical_variable_set_execution",true)
                .put("canonical_typed_native_scalar_execution",true)
                .put("native_creates",workflow.creates).put("native_assignments",workflow.assignments)
                .put("native_updates",workflow.updates).put("native_restores",workflow.restores)
                .put("graph_authority","CONTROLLED_DIAGNOSTIC_NOT_SOURCE_BLUEPRINT")
                .put("truth","REAL_FILAMENT_JNI_ASSIGNMENT_AND_PIXEL_READBACK")
                .put("source_owner_graph_executed",false).put("deferred_decal_executed",false)
                .put("full_vfx_parity","NOT_TESTED").put("performance","NOT_MEASURED");
            Files.write(Paths.get(args[1]),result.toString(2).getBytes(java.nio.charset.StandardCharsets.UTF_8));
            System.out.println("NATIVE_MATERIAL_SLOT_CANARY="+result);
        } catch(Throwable failure) {
            // Print the original boundary failure before cleanup: native cleanup
            // may itself block or be killed and must not erase the actual cause.
            System.out.println("NATIVE_SLOT_FAILURE_BEFORE_CLEANUP="+failure);
            failure.printStackTrace(System.out);
            throw failure;
        } finally {
            System.out.println("NATIVE_SLOT_PHASE=CLEANUP_ENTERED");
            if(owner!=null)owner.close();
            if(scene!=null && entity!=0)scene.removeEntity(entity);
            if(entity!=0) {engine.destroyEntity(entity);EntityManager.get().destroy(entity);}
            if(child!=null)child.close();
            else if(workflow!=null && workflow.member!=null)workflow.member.close();
            if(parent!=null)engine.destroyMaterialInstance(parent);
            if(vertices!=null)engine.destroyVertexBuffer(vertices);
            if(indices!=null)engine.destroyIndexBuffer(indices);
            if(program!=null)engine.destroyMaterial(program);
            if(swap!=null)engine.destroySwapChain(swap);
            if(view!=null)engine.destroyView(view);
            if(renderer!=null)engine.destroyRenderer(renderer);
            if(scene!=null)engine.destroyScene(scene);
            if(cameraEntity!=0) {engine.destroyCameraComponent(cameraEntity);EntityManager.get().destroy(cameraEntity);}
            thread.quitSafely();engine.destroy();
        }
        System.exit(0);
    }
}
