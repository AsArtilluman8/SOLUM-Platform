package com.solum.engine.vfx;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.charset.CodingErrorAction;
import java.security.MessageDigest;
import java.util.Arrays;

/** Immutable cold authored source + derived typed GPU artefact. Not a VM,
 * scheduler or permission to execute arbitrary cached SPIR-V. Decode proves
 * framing/hash/type bounds only;trusted compiler/native admission owns semantics.
 * The source and derived bytes travel INSIDE the canonical effect/history. */
public final class SolumVfxStageProgramme {
    public static final int MAX_BYTES=1024*1024;
    public static final String PROFILE="SOLUM_TYPED_GPU_HEALTH_V1";
    public final int capacity,fieldCount;
    public final String sourceSha256;
    private final byte[] packet;
    private final String source;
    private final String[] names;
    private final int[] kinds,widths;
    private final int seedOffset,initializeOffset,initializeLength,updateOffset,updateLength;
    private final MeshPorts meshPorts;
    private final String[] frameKeys;
    private final int[] frameLanes;
    private final byte[] frameKinds;
    private final byte[] resourceCache;
    private final ParticleInput particleInput;
    public boolean hasParticleInput(){return particleInput!=null;}
    ParticleInput particleInput(){need(particleInput!=null,"PARTICLE_INPUT_REQUIRED");return particleInput;}
    /** Cold declaration,not a particle array or execution permission. Actual
     * producer layout must match by name/kind/width/slot,not stride alone. */
    static final class ParticleInput {
        final int strideFields,capacity;
        private final String[] names;
        private final int[] kinds,widths,slots;
        private final byte[] encoded;
        ParticleInput(byte[] bytes) {
            encoded=bytes.clone();ByteBuffer b=ByteBuffer.wrap(encoded).order(ByteOrder.LITTLE_ENDIAN);
            byte[] magic=new byte[8];b.get(magic);
            need(Arrays.equals(magic,new byte[]{'S','V','X','P','I','N','0','1'}),"PARTICLE_INPUT_ABI");
            strideFields=count(b,1,256);capacity=count(b,1,4096);int n=count(b,1,strideFields);
            names=new String[n];kinds=new int[n];widths=new int[n];slots=new int[n];boolean[] occupied=new boolean[strideFields];
            for(int i=0;i<n;i++) {
                int length=Byte.toUnsignedInt(b.get());need(length>0&&length<=96,"PARTICLE_FIELD_NAME_LENGTH");
                byte[] text=new byte[length];b.get(text);names[i]=utf8(text);
                need(names[i].matches("[A-Za-z][A-Za-z0-9_.]{0,95}")&&(i==0||names[i-1].compareTo(names[i])<0),"PARTICLE_FIELD_ORDER_OR_NAME");
                kinds[i]=Byte.toUnsignedInt(b.get());widths[i]=Byte.toUnsignedInt(b.get());slots[i]=Byte.toUnsignedInt(b.get());
                need(kinds[i]<=3&&widths[i]>=1&&widths[i]<=4&&(kinds[i]!=3||widths[i]==3),"PARTICLE_FIELD_TYPE");
                need(slots[i]<strideFields&&!occupied[slots[i]],"PARTICLE_FIELD_SLOT");occupied[slots[i]]=true;
            }
            need(!b.hasRemaining(),"PARTICLE_INPUT_TRAILING");
        }
        void requireProducer(String[] sourceNames,int[] sourceKinds,int[] sourceWidths,int sourceCapacity) {
            need(sourceNames!=null&&sourceKinds!=null&&sourceWidths!=null&&sourceNames.length==strideFields
                &&sourceKinds.length==strideFields&&sourceWidths.length==strideFields&&sourceCapacity==capacity,"PARTICLE_PRODUCER_LAYOUT");
            for(int i=0;i<names.length;i++) {
                int slot=slots[i];need(names[i].equals(sourceNames[slot])&&kinds[i]==sourceKinds[slot]
                    &&widths[i]==sourceWidths[slot],"PARTICLE_PRODUCER_BINDING");
            }
        }
        byte[] encode(){return encoded.clone();}
    }
    public boolean hasResources(){return resourceCache.length>0;}
    byte[] resourceDeclarations(){return resourceCache.clone();}
    private final double[] framePositionOrigin=new double[3];
    public boolean hasFrameInputs(){return frameKeys.length>0;}
    boolean hasFrameKey(String key){for(String value:frameKeys)if(value.equals(key))return true;return false;}
    /** Resolve once for the accepted tick into caller-owned bounded storage.
     * The world snapshot owns meaning/units;missing data is not zero/default.
     * No allocation,particle transfer,clock or provider lookup on the GPU. */
    void resolveFrameInputs(SolumVfxParameterSource.Resolver resolver,float[] out,int offset) {
        need(out!=null&&offset>=0&&offset<=out.length-64,"FRAME_DESTINATION");
        need(!hasFrameInputs()||resolver!=null,"FRAME_PROVIDER_REQUIRED");
        Arrays.fill(out,offset,offset+64,0f);
        for(int i=0;i<frameKeys.length;i++) {
            try {
            if(frameKinds[i]==1) {
                int bits=resolver.resolveInteger(frameKeys[i]);
                out[offset+frameLanes[i]]=bits&0xffff;
                out[offset+frameLanes[i]+1]=(bits>>>16)&0xffff;
                continue;
            }
            if(frameKinds[i]==2) {
                out[offset+frameLanes[i]]=resolver.resolveBoolean(frameKeys[i])?1f:0f;
                continue;
            }
            if(frameKinds[i]==3) {
                double absolute=resolver.resolvePositionComponent(frameKeys[i]);
                float value=(float)(absolute-framePositionOrigin[frameLanes[i]%4]);
                if(!Double.isFinite(absolute)||!Float.isFinite(value))
                    throw new IllegalStateException("VFX_TYPED_POSITION_PROVIDER_NONFINITE:"+frameKeys[i]);
                out[offset+frameLanes[i]]=value;continue;
            }
            float value=resolver.resolve(frameKeys[i],Float.NaN);
            if(!Float.isFinite(value))throw new IllegalStateException(
                "OWNER=SolumVfxStageProgramme REASON_CODE=FRAME_PROVIDER_UNAVAILABLE INPUT_STATE="+frameKeys[i]
                +" EXPECTED=FINITE_DECLARED_WORLD_VALUE ACTUAL=UNAVAILABLE ACTION_TAKEN=REJECT_TICK_NO_DISPATCH");
            out[offset+frameLanes[i]]=value;
            } catch(RuntimeException failure) {
                throw new IllegalStateException("OWNER=SolumVfxStageProgramme REASON_CODE=FRAME_PROVIDER_READ_REJECTED"
                    +" INPUT_STATE="+frameKeys[i]+" EXPECTED=COMPLETE_TYPED_CURRENT_SNAPSHOT ACTUAL="+failure.getClass().getSimpleName()
                    +" ACTION_TAKEN=REJECT_TICK_NO_DISPATCH",failure);
            }
        }
    }
    /** Derived typed binding table. Only Admitted validates correspondence to
     * source;decode alone is not execution authority. No Android JSON parser. */
    public static final class MeshPorts {
        private final int[] inputs,outputs;
        public final int attributeMask;
        private MeshPorts(ByteBuffer b,SolumVfxStageProgramme p) {
            need(b.get()==1&&b.get()==1,"PORT_DOMAIN_SPACE");
            int count=Short.toUnsignedInt(b.getShort());need(count<=p.fieldCount,"PORT_INPUT_COUNT");
            inputs=new int[count*2];int previous=-1;int[] widths={3,2,3,4,4};
            for(int i=0;i<count;i++) {
                int field=Short.toUnsignedInt(b.getShort()),semantic=Byte.toUnsignedInt(b.get()),reserved=Byte.toUnsignedInt(b.get());
                need(field>previous&&field<p.fieldCount&&semantic<5&&reserved==0,"PORT_INPUT_LAYOUT");
                need(p.kinds[field]==0&&p.widths[field]==widths[semantic],"PORT_INPUT_TYPE");
                inputs[i*2]=field;inputs[i*2+1]=semantic;previous=field;
            }
            count=Short.toUnsignedInt(b.getShort());need(count>=1&&count<=13&&b.getShort()==0,"PORT_OUTPUT_COUNT");
            outputs=new int[count*3];previous=-1;int mask=0;
            for(int i=0;i<count;i++) {
                int semantic=Byte.toUnsignedInt(b.get()),width=Byte.toUnsignedInt(b.get()),field=Short.toUnsignedInt(b.getShort());
                need(semantic>previous&&semantic<13&&field<p.fieldCount&&p.kinds[field]==0&&p.widths[field]==width,"PORT_OUTPUT_LAYOUT");
                need(semantic==0?width==3:semantic<=2?width==2:semantic<=4?width==4:width>=1&&width<=4,"PORT_OUTPUT_TYPE");
                outputs[i*3]=semantic;outputs[i*3+1]=field;outputs[i*3+2]=width;mask|=1<<semantic;previous=semantic;
            }
            need((mask&1)!=0,"PORT_POSITION_REQUIRED");attributeMask=mask;
        }
        public int inputCount(){return inputs.length/2;}
        public int inputField(int index){return inputs[index*2];}
        public int inputSemantic(int index){return inputs[index*2+1];}
        public int[] outputBindings(){return outputs.clone();}
    }

    private static void need(boolean ok,String reason) {if(!ok)throw new IllegalArgumentException("STAGE_PROGRAMME_"+reason);}
    private static int count(ByteBuffer b,int min,int max) {int n=b.getInt();need(n>=min&&n<=max,"SIZE");return n;}
    private static byte[] digest(byte[] bytes,int count) {
        try {MessageDigest h=MessageDigest.getInstance("SHA-256");h.update(bytes,0,count);return h.digest();}
        catch(java.security.NoSuchAlgorithmException e){throw new IllegalStateException(e);}
    }
    private static String utf8(byte[] bytes) {
        try {return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString();}
        catch(java.nio.charset.CharacterCodingException e){throw new IllegalArgumentException("STAGE_PROGRAMME_UTF8",e);}
    }
    public static SolumVfxStageProgramme decode(byte[] bytes) {
        need(bytes!=null&&bytes.length>=100&&bytes.length<=MAX_BYTES,"BYTE_BUDGET");
        try {return new SolumVfxStageProgramme(bytes);}
        catch(java.nio.BufferUnderflowException|IndexOutOfBoundsException e){throw new IllegalArgumentException("STAGE_PROGRAMME_TRUNCATED",e);}
    }
    private SolumVfxStageProgramme(byte[] bytes) {
        packet=bytes.clone();
        need(MessageDigest.isEqual(digest(packet,packet.length-32),Arrays.copyOfRange(packet,packet.length-32,packet.length)),"PACKET_HASH");
        ByteBuffer b=ByteBuffer.wrap(packet).order(ByteOrder.LITTLE_ENDIAN);
        byte[] magic=new byte[8];b.get(magic);
        boolean linked=Arrays.equals(magic,new byte[]{'S','V','X','S','T','G','0','6'});
        boolean resources=linked||Arrays.equals(magic,new byte[]{'S','V','X','S','T','G','0','5'});
        boolean typedFrames=Arrays.equals(magic,new byte[]{'S','V','X','S','T','G','0','4'});
        boolean framed=resources||typedFrames||Arrays.equals(magic,new byte[]{'S','V','X','S','T','G','0','3'});
        boolean typedPorts=Arrays.equals(magic,new byte[]{'S','V','X','S','T','G','0','2'});
        need(framed||typedPorts||Arrays.equals(magic,new byte[]{'S','V','X','S','T','G','0','1'}),"ABI");
        byte[] rawSource=new byte[count(b,2,65536)];b.get(rawSource);source=utf8(rawSource);
        need(source.indexOf('\0')<0,"SOURCE_NUL");
        byte[] declared=new byte[32];b.get(declared);
        need(MessageDigest.isEqual(declared,digest(rawSource,rawSource.length)),"SOURCE_HASH");
        StringBuilder hex=new StringBuilder(64);for(byte value:declared)hex.append(String.format(java.util.Locale.ROOT,"%02x",value&255));sourceSha256=hex.toString();
        capacity=count(b,1,4096);fieldCount=count(b,1,256);
        names=new String[fieldCount];kinds=new int[fieldCount];widths=new int[fieldCount];
        for(int i=0;i<fieldCount;i++) {
            int length=Short.toUnsignedInt(b.getShort());need(length>=1&&length<=96,"FIELD_NAME_LENGTH");
            byte[] name=new byte[length];b.get(name);names[i]=utf8(name);
            need(names[i].matches("[A-Za-z][A-Za-z0-9_.]{0,95}")&&(i==0||names[i-1].compareTo(names[i])<0),"FIELD_ORDER_OR_NAME");
            kinds[i]=Byte.toUnsignedInt(b.get());widths[i]=Byte.toUnsignedInt(b.get());
            need(kinds[i]<=2&&widths[i]>=1&&widths[i]<=4,"FIELD_TYPE");
        }
        seedOffset=b.position();
        for(int i=0;i<fieldCount;i++)for(int lane=0;lane<4;lane++) {
            int bits=b.getInt();
            if(lane>=widths[i])need(bits==0,"SEED_PADDING");
            else if(kinds[i]==0)need(Float.isFinite(Float.intBitsToFloat(bits)),"SEED_NONFINITE");
            else if(kinds[i]==2)need(bits==0||bits==Float.floatToRawIntBits(1f),"SEED_BOOL");
        }
        if(framed){int flag=Byte.toUnsignedInt(b.get());need(flag<=1,"FRAME_PORT_FLAG");typedPorts=flag==1;}
        meshPorts=typedPorts?new MeshPorts(b,this):null;
        int frameEnd=-1;
        if(resources) {
            int length=count(b,0,8192);need(length<=b.remaining()-32,"FRAME_RESOURCE_LENGTH");
            frameEnd=b.position()+length;framed=length>0;
            if(framed)typedFrames=(b.get(b.position())&0x80)!=0;
        }
        if(framed) {
            int header=Byte.toUnsignedInt(b.get());need(((header&0x80)!=0)==typedFrames,"FRAME_INPUT_KIND_HEADER");
            int n=header&0x7f;need(n>0&&n<=16,"FRAME_INPUT_COUNT");
            if(typedFrames)for(int i=0;i<3;i++) {
                framePositionOrigin[i]=b.getDouble();need(Double.isFinite(framePositionOrigin[i]),"FRAME_POSITION_ORIGIN_NONFINITE");
            }
            String[] keys=new String[64];int[] lanes=new int[64];byte[] types=new byte[64];int size=0,nextRow=0;
            for(int i=0;i<n;i++) {
                int row=Byte.toUnsignedInt(b.get()),width=Byte.toUnsignedInt(b.get());
                int kind=typedFrames?Byte.toUnsignedInt(b.get()):width==16?4:0;
                need(kind<=4&&(kind==0?width>=1&&width<=4:kind==4?width==16:kind==3?width==3:width==1),"FRAME_INPUT_KIND_WIDTH");
                need(row==nextRow&&(width>=1&&width<=4||width==16),"FRAME_INPUT_LAYOUT");
                nextRow+=width==16?4:1;need(nextRow<=16,"FRAME_INPUT_ROW_BUDGET");
                for(int j=0;j<width;j++) {
                    int length=Byte.toUnsignedInt(b.get());need(length>0&&length<=96,"FRAME_KEY_BUDGET");
                    byte[] raw=new byte[length];b.get(raw);String key=utf8(raw);
                    need(key.matches("[A-Za-z][A-Za-z0-9_.]{0,95}"),"FRAME_KEY_NAME");
                    keys[size]=key;types[size]=(byte)kind;lanes[size++]=row*4+j;
                }
            }
            frameKeys=Arrays.copyOf(keys,size);frameLanes=Arrays.copyOf(lanes,size);frameKinds=Arrays.copyOf(types,size);
        } else {frameKeys=new String[0];frameLanes=new int[0];frameKinds=new byte[0];}
        if(resources) {
            need(b.position()==frameEnd,"FRAME_RESOURCE_TRAILING");
            int length=count(b,linked?0:9,65536);need(length<=b.remaining()-32,"RESOURCE_LENGTH");
            resourceCache=new byte[length];b.get(resourceCache);
            need(linked&&length==0||length>=9&&Arrays.equals(Arrays.copyOf(resourceCache,8),new byte[]{'S','V','X','R','E','S','0','1'})
                &&resourceCache[8]>0&&resourceCache[8]<=8,"RESOURCE_HEADER");
            // Decode is framing only. Admitted recompiles exact source/cache;
            // the existing native factory validates every typed declaration.
        } else resourceCache=new byte[0];
        if(linked) {
            int length=count(b,20,32768);need(length<=b.remaining()-32,"PARTICLE_INPUT_LENGTH");
            byte[] input=new byte[length];b.get(input);particleInput=new ParticleInput(input);
        } else particleInput=null;
        initializeLength=count(b,20,256*1024);initializeOffset=b.position();shader(b,initializeLength);
        updateLength=count(b,20,256*1024);updateOffset=b.position();shader(b,updateLength);
        need(b.position()==packet.length-32,"TRAILING_OR_TRUNCATED");
    }
    private static void shader(ByteBuffer b,int length) {
        need(length%4==0&&length<=b.remaining()-32,"SHADER_LENGTH");int at=b.position();
        need(b.getInt()==0x07230203&&b.getInt()==0x00010000,"SPIRV_VERSION");b.getInt();
        int bound=b.getInt();need(bound>0&&bound<=65536&&b.getInt()==0,"SPIRV_HEADER");b.position(at+length);
    }
    public String sourceJson(){return source;}
    public String fieldName(int index){return names[index];}
    public int fieldKind(int index){return kinds[index];}
    public int fieldWidth(int index){return widths[index];}
    public MeshPorts meshPorts(){need(meshPorts!=null,"TYPED_PORTS_RECOOK_REQUIRED");return meshPorts;}
    public byte[] encode(){return packet.clone();}
    public int byteSize(){return packet.length;}
    public byte[] initialRecord(){return Arrays.copyOfRange(packet,seedOffset,seedOffset+fieldCount*16);}
    public byte[] initializeSpirv(){return Arrays.copyOfRange(packet,initializeOffset,initializeOffset+initializeLength);}
    public byte[] updateSpirv(){return Arrays.copyOfRange(packet,updateOffset,updateOffset+updateLength);}
    /** Application-selected cold compiler,NOT a permission flag from an asset.
     * It must validate the typed source and derive layout/seed/both shaders via
     * the trusted compiler. Imported cache hashes alone never grant execution.
     * No compiler process/file access is performed on the frame path. */
    public interface Compiler {
        byte[] compile(String sourceJson,int capacity) throws Exception;
    }
    /** Source/cache admission only. Engine/backend/ports/lifetime and numeric
     * initialization admission remain mandatory at the native factory. */
    public static final class Admitted {
        final SolumVfxStageProgramme programme;
        private Admitted(SolumVfxStageProgramme verified){programme=verified;}
        public String sourceSha256(){return programme.sourceSha256;}
        public int capacity(){return programme.capacity;}
    }
    public Admitted admit(Compiler compiler) {
        need(compiler!=null,"TRUSTED_COMPILER_REQUIRED");
        final byte[] derived;
        try {derived=compiler.compile(source,capacity);}
        catch(Exception failure){throw new IllegalArgumentException("STAGE_PROGRAMME_SOURCE_COMPILE_REJECTED",failure);}
        // Decode snapshots callback-owned bytes. The accepted object must not
        // borrow storage from a compiler or retain the untrusted cache object.
        SolumVfxStageProgramme verified=decode(derived);
        need(MessageDigest.isEqual(packet,verified.packet),"SOURCE_CACHE_MISMATCH_RECOOK_REQUIRED");
        return new Admitted(verified);
    }
    String base64(){return java.util.Base64.getEncoder().encodeToString(packet);}
}
