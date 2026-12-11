package com.solum.engine.physics;

import java.io.*;
import java.util.*;

/** P3 lab recipe and its actual authored bodies. Not a generic imported-model document. */
public final class SolumPhysicsLabAuthoring {
    public static final int MAX_BYTES = 256 * 1024;
    public final String scenario, profileId;
    public final float x, groundY, z;
    public final boolean spawned, debug;
    public final List<SolumPhysicsSceneBridge.FixtureSpec> bodies;
    public final SolumFluidPlane fluid;
    public final List<SolumDeformablePanelSpec> panels;
    public final List<SolumFractureSlabSpec> fractures;

    public SolumPhysicsLabAuthoring(String scenario, String profileId, float x, float y, float z,
            boolean spawned, boolean debug, List<SolumPhysicsSceneBridge.FixtureSpec> bodies) {
        this(scenario,profileId,x,y,z,spawned,debug,bodies,null);
    }
    public SolumPhysicsLabAuthoring(String scenario,String profileId,float x,float y,float z,
            boolean spawned,boolean debug,List<SolumPhysicsSceneBridge.FixtureSpec> bodies,SolumFluidPlane fluid){
        this(scenario,profileId,x,y,z,spawned,debug,bodies,fluid,Collections.emptyList());
    }
    public SolumPhysicsLabAuthoring(String scenario,String profileId,float x,float y,float z,
            boolean spawned,boolean debug,List<SolumPhysicsSceneBridge.FixtureSpec> bodies,SolumFluidPlane fluid,
            List<SolumDeformablePanelSpec> panels){
        this(scenario,profileId,x,y,z,spawned,debug,bodies,fluid,panels,Collections.emptyList());
    }
    public SolumPhysicsLabAuthoring(String scenario,String profileId,float x,float y,float z,
            boolean spawned,boolean debug,List<SolumPhysicsSceneBridge.FixtureSpec> bodies,SolumFluidPlane fluid,
            List<SolumDeformablePanelSpec> panels,List<SolumFractureSlabSpec> fractures){
        if (!Arrays.asList("DROP","SLOPE","DOMINO","WATER","DEFORMATION","FRACTURE").contains(scenario) || profileId == null
                || !Float.isFinite(x) || !Float.isFinite(y) || !Float.isFinite(z)
                || bodies == null || bodies.size() > 32 || (!spawned && !bodies.isEmpty())
                || (spawned && bodies.size() < 2))
            throw new IllegalArgumentException("PHYSICS_LAB_AUTHORING_INVALID");
        if("WATER".equals(scenario)!=(fluid!=null))throw new IllegalArgumentException("PHYSICS_LAB_FLUID_REQUIRED");
        if(panels==null||("DEFORMATION".equals(scenario)?panels.size()!=3:!panels.isEmpty()))
            throw new IllegalArgumentException("PHYSICS_LAB_PANEL_BUDGET");
        for(SolumDeformablePanelSpec panel:panels)if(panel==null)throw new IllegalArgumentException("PANEL_REQUIRED");
        if(fractures==null||("FRACTURE".equals(scenario)?fractures.size()!=1:!fractures.isEmpty()))
            throw new IllegalArgumentException("PHYSICS_LAB_FRACTURE_BUDGET");
        for(SolumFractureSlabSpec slab:fractures)if(slab==null)throw new IllegalArgumentException("FRACTURE_REQUIRED");
        Set<String> ids = new HashSet<>();
        for (SolumPhysicsSceneBridge.FixtureSpec body : bodies)
            if (body == null || !ids.add(body.stableId) || (!"WATER".equals(scenario)&&!body.matterProfile.id.equals(profileId)))
                throw new IllegalArgumentException("PHYSICS_LAB_BODY_ID_OR_PROFILE_INVALID");
        this.scenario=scenario; this.profileId=profileId;
        this.x=x; groundY=y; this.z=z; this.spawned=spawned; this.debug=debug;
        this.bodies=Collections.unmodifiableList(new ArrayList<>(bodies));
        this.fluid=fluid;
        this.panels=Collections.unmodifiableList(new ArrayList<>(panels));
        this.fractures=Collections.unmodifiableList(new ArrayList<>(fractures));
    }

    public byte[] encode() throws IOException {
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        DataOutputStream out = new DataOutputStream(buffer);
        out.writeInt(0x534c5031); out.writeInt(4);
        out.writeUTF(scenario); out.writeUTF(profileId);
        out.writeFloat(x); out.writeFloat(groundY); out.writeFloat(z);
        out.writeBoolean(spawned); out.writeBoolean(debug);
        out.writeBoolean(fluid!=null);
        if(fluid!=null){out.writeDouble(fluid.surfaceY);out.writeDouble(fluid.densityKgM3);out.writeFloat(fluid.linearDrag);out.writeFloat(fluid.angularDrag);}
        out.writeInt(panels.size());for(SolumDeformablePanelSpec panel:panels)panel.write(out);
        out.writeInt(fractures.size());for(SolumFractureSlabSpec slab:fractures)slab.write(out);
        out.writeInt(bodies.size());
        for (SolumPhysicsSceneBridge.FixtureSpec spec : bodies) {
            byte[] bytes=SolumPhysicsFixtureCodec.encode(spec);
            out.writeInt(bytes.length); out.write(bytes);
        }
        out.flush();
        if(buffer.size()>MAX_BYTES)throw new IOException("PHYSICS_LAB_BYTE_BUDGET");
        return buffer.toByteArray();
    }

    public static SolumPhysicsLabAuthoring decode(byte[] bytes) throws IOException {
        if(bytes==null||bytes.length>MAX_BYTES)throw new IOException("PHYSICS_LAB_BYTE_BUDGET");
        DataInputStream in=new DataInputStream(new ByteArrayInputStream(bytes));
        if(in.readInt()!=0x534c5031)throw new IOException("PHYSICS_LAB_SCHEMA_UNSUPPORTED");
        int schema=in.readInt();if(schema<1||schema>4)throw new IOException("PHYSICS_LAB_SCHEMA_UNSUPPORTED");
        String scenario=in.readUTF(),profile=in.readUTF();
        float x=in.readFloat(),y=in.readFloat(),z=in.readFloat();
        boolean spawned=in.readBoolean(),debug=in.readBoolean();
        SolumFluidPlane fluid=null;
        try{if(schema>=2&&in.readBoolean())fluid=new SolumFluidPlane(in.readDouble(),in.readDouble(),in.readFloat(),in.readFloat());}
        catch(IllegalArgumentException invalid){throw new IOException("PHYSICS_LAB_FLUID_INVALID",invalid);}
        List<SolumDeformablePanelSpec> panels=new ArrayList<>();
        if(schema>=3){int count=in.readInt();if(count<0||count>3)throw new IOException("PHYSICS_LAB_PANEL_BUDGET");
            for(int i=0;i<count;i++)panels.add(SolumDeformablePanelSpec.read(in));}
        List<SolumFractureSlabSpec> fractures=new ArrayList<>();
        if(schema>=4){int count=in.readInt();if(count<0||count>1)throw new IOException("PHYSICS_LAB_FRACTURE_BUDGET");
            for(int i=0;i<count;i++)fractures.add(SolumFractureSlabSpec.read(in));}
        int count=in.readInt();
        if(count<0||count>32)throw new IOException("PHYSICS_LAB_BODY_BUDGET");
        List<SolumPhysicsSceneBridge.FixtureSpec> bodies=new ArrayList<>();
        for(int i=0;i<count;i++) {
            int size=in.readInt();
            if(size<1||size>SolumPhysicsFixtureCodec.MAX_BYTES||size>in.available())
                throw new IOException("PHYSICS_LAB_BODY_LENGTH_INVALID");
            byte[] body=new byte[size];in.readFully(body);bodies.add(SolumPhysicsFixtureCodec.decode(body));
        }
        if(in.available()!=0)throw new IOException("PHYSICS_LAB_TRAILING_BYTES");
        try{return new SolumPhysicsLabAuthoring(scenario,profile,x,y,z,spawned,debug,bodies,fluid,panels,fractures);}
        catch(IllegalArgumentException error){throw new IOException("PHYSICS_LAB_VALUES_INVALID",error);}
    }
}
