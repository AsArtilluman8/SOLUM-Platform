package com.solum.engine.vfx;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.zip.CRC32;
import static com.solum.engine.vfx.SolumVfxResourceCatalog.*;

/** Cold project-file preparation. Descriptors feed the existing catalog and GPU loaders. */
public final class SolumVfxProjectResources {
    public static final long MAX_DECODED_BYTES = 16L * 1024 * 1024;
    // A legal uncompressed PNG also carries row filters, DEFLATE framing and
    // chunk CRCs. Keep pixel/decode limits independent of bounded file overhead.
    public static final int MAX_FILE_BYTES = (int) MAX_DECODED_BYTES + 64 * 1024;
    static final int MAX_RESOURCES = 64;
    private static final long MAX_PACK_BYTES = 64L * 1024 * 1024;

    private SolumVfxProjectResources() {}

    /** PNG RGB/RGBA/gray8 only in V1; BitmapFactory remains the actual device decoder. */
    public static Resource texture(Path projectRoot, String relativeFile, String logicalId,
            MaterialPath material, ColorSpace color, AlphaSemantic alpha, Wrap wrap) throws IOException {
        if (material == null || color == null || alpha == null || wrap == null
                || material == MaterialPath.PREPARED_SOURCE || material == MaterialPath.AUTHORED_FUNCTION || alpha == AlphaSemantic.NONE
                || alpha == AlphaSemantic.PREMULTIPLIED_COLOR
                || ((alpha == AlphaSemantic.DATA_MASK || alpha == AlphaSemantic.RED_OPACITY)
                    && color != ColorSpace.LINEAR_DATA))
            throw invalid("TEXTURE_SEMANTICS_UNSUPPORTED");
        Path file = resolve(projectRoot, relativeFile);
        byte[] bytes = readBounded(file);
        int[] dimensions = pngDimensions(bytes);
        String sha = sha256(bytes);
        // Existing PNG upload generates average mips. Native authoring declares
        // that actual fixed profile, rather than falsely requesting no mips.
        String identity=sha256((sha+"|"+material+"|"+color+"|"+alpha+"|"+wrap+"|"+MipRequest.AVERAGE)
            .getBytes(java.nio.charset.StandardCharsets.UTF_8));
        return new Resource(contentId(logicalId,identity),Type.TEXTURE,location(relativeFile),true,1,
            material,color,alpha,wrap,dimensions[0],dimensions[1],bytes.length,sha,0,0,
            MeshCoordinateBasis.SOLUM_Y_UP,SampleChannels.IDENTITY,MipRequest.AVERAGE,file);
    }

    /** Same-payload alpha/cutout view, not a second file or guessed default resource. */
    public static Resource maskView(Resource texture) {
        if (texture == null || texture.projectFile == null || texture.type != Type.TEXTURE)
            throw invalid("MASK_TEXTURE_REQUIRED");
        return new Resource(texture.id+".mask",Type.MASK,texture.packagedPath,true,texture.revision,
            MaterialPath.NONE,texture.colorSpace,AlphaSemantic.DATA_MASK,texture.wrap,
            texture.width,texture.height,texture.byteLength,texture.sha256,0,0,
            texture.meshCoordinateBasis,texture.sampleChannels,texture.mipRequest,texture.projectFile);
    }

    /** Existing SVXMESH2..5 ABI; no second mesh parser or substitute primitive. */
    public static Resource mesh(Path projectRoot,String relativeFile,String logicalId,
            int vertices,int indices,MeshCoordinateBasis basis) throws IOException {
        if (basis == null || vertices < 3 || vertices > 65535 || indices < 3
                || indices > 49152 || indices % 3 != 0) throw invalid("MESH_LIMIT");
        Path file = resolve(projectRoot,relativeFile);
        byte[] bytes = readBounded(file);
        SolumVfxIndexedMesh.decode(bytes,vertices,indices);
        String sha = sha256(bytes);
        String identity=sha256((sha+"|"+basis).getBytes(java.nio.charset.StandardCharsets.UTF_8));
        return new Resource(contentId(logicalId,identity),Type.MESH,location(relativeFile),true,1,
            MaterialPath.NONE,ColorSpace.LINEAR_DATA,AlphaSemantic.NONE,Wrap.CLAMP,
            0,0,bytes.length,sha,vertices,indices,basis,SampleChannels.IDENTITY,MipRequest.NONE,file);
    }

    /** One activation scope, shared with existing imports. Caller tears down consumers before close. */
    public static AutoCloseable activate(Resource[] resources) throws IOException {
        validateResourceBudget(resources);
        // Files may change since preparation. Reject before catalog publication.
        for (Resource resource : resources) readVerified(resource);
        validateMaterialDependencies(resources);
        return SolumVfxResourceCatalog.installImported(resources);
    }

    static void validateMaterialDependencies(Resource[] resources) throws IOException {
        for(Resource r:resources)if(r.type==Type.MATERIAL && r.materialPath==MaterialPath.AUTHORED_FUNCTION)
            SolumVfxMaterialProgram.decode(readVerified(r)).validateTextures(resources);
    }

    /** Shared by persisted packs and activation; no second budget policy in the manifest. */
    static void validateResourceBudget(Resource[] resources) {
        if (resources == null || resources.length == 0 || resources.length > MAX_RESOURCES)
            throw invalid("RESOURCE_COUNT");
        long bytes = 0, decoded = 0;
        for (int index=0;index<resources.length;index++) {
            Resource resource=resources[index];
            if (resource == null || resource.projectFile == null) throw invalid("PROJECT_RESOURCE_REQUIRED");
            boolean shared=false;
            for(int earlier=0;earlier<index;earlier++)
                if(resource.samePayload(resources[earlier]) && resource.byteLength==resources[earlier].byteLength)
                    shared=true;
            if(!shared) {
                bytes += resource.byteLength;
                if (resource.isTexturePayload()) decoded += (long)resource.width*resource.height*4;
            }
            if (bytes > MAX_PACK_BYTES || decoded > MAX_PACK_BYTES) throw invalid("PACK_MEMORY_LIMIT");
        }
    }

    /** Used by the existing HeroResources owner immediately before upload/template decode. */
    static byte[] readVerified(Resource descriptor) throws IOException {
        if (descriptor == null || descriptor.projectFile == null) throw invalid("PROJECT_RESOURCE_REQUIRED");
        byte[] bytes = readBounded(descriptor.projectFile);
        if (bytes.length != descriptor.byteLength || !sha256(bytes).equals(descriptor.sha256))
            throw invalid("PAYLOAD_CHANGED:"+descriptor.id);
        return bytes;
    }

    static Path resolve(Path root,String relative) throws IOException {
        if (root == null || relative == null || relative.isEmpty()
                || relative.indexOf('\\') >= 0 || relative.indexOf(':') >= 0)
            throw invalid("PROJECT_PATH_INVALID");
        Path realRoot = root.toRealPath();
        Path request = realRoot.getFileSystem().getPath(relative);
        if (request.isAbsolute() || !request.normalize().toString().equals(relative))
            throw invalid("PROJECT_PATH_INVALID");
        Path result = realRoot.resolve(request).toRealPath();
        if (!result.startsWith(realRoot) || !Files.isRegularFile(result))
            throw invalid("PROJECT_PATH_ESCAPE_OR_NOT_FILE");
        return result;
    }

    private static String location(String relative) { return "project:"+relative; }

    private static String contentId(String logical,String sha) {
        if (logical == null || !logical.matches("[A-Za-z0-9_.-]{1,24}")) throw invalid("LOGICAL_ID_INVALID");
        // New payload/interpretation -> new ID, preventing stale per-presenter cache hits.
        return logical+"."+sha;
    }

    private static byte[] readBounded(Path file) throws IOException {
        long length = Files.size(file);
        if (length < 1 || length > MAX_FILE_BYTES) throw invalid("FILE_SIZE_LIMIT");
        byte[] bytes = new byte[(int)length];
        try (InputStream input=Files.newInputStream(file)) {
            int offset=0;
            while(offset<bytes.length) {
                int count=input.read(bytes,offset,bytes.length-offset);
                if(count<0) throw invalid("FILE_CHANGED_DURING_READ");
                offset+=count;
            }
            if(input.read()!=-1) throw invalid("FILE_CHANGED_DURING_READ");
        }
        return bytes;
    }

    private static int[] pngDimensions(byte[] bytes) {
        byte[] signature={(byte)137,80,78,71,13,10,26,10};
        if(bytes.length<45) throw invalid("PNG_TRUNCATED");
        for(int i=0;i<8;i++)if(bytes[i]!=signature[i])throw invalid("PNG_SIGNATURE");
        ByteBuffer input=ByteBuffer.wrap(bytes).order(ByteOrder.BIG_ENDIAN);
        int position=8,width=0,height=0;
        boolean header=false,data=false,end=false;
        while(position<bytes.length) {
            if(bytes.length-position<12)throw invalid("PNG_CHUNK_TRUNCATED");
            int length=input.getInt(position), type=input.getInt(position+4);
            if(length<0 || (long)position+12+length>bytes.length)throw invalid("PNG_CHUNK_LENGTH");
            CRC32 crc=new CRC32(); crc.update(bytes,position+4,length+4);
            if(crc.getValue()!=Integer.toUnsignedLong(input.getInt(position+8+length)))throw invalid("PNG_CRC");
            if(!header) {
                if(type!=0x49484452 || length!=13)throw invalid("PNG_IHDR_REQUIRED");
                width=input.getInt(position+8); height=input.getInt(position+12);
                int depth=bytes[position+16]&255, color=bytes[position+17]&255;
                if(width<1 || height<1 || width>4096 || height>4096
                        || (long)width*height*4>MAX_DECODED_BYTES)throw invalid("PNG_PIXEL_LIMIT");
                if(depth!=8 || (color!=0&&color!=2&&color!=4&&color!=6)
                        || bytes[position+18]!=0 || bytes[position+19]!=0
                        || (bytes[position+20]!=0&&bytes[position+20]!=1))throw invalid("PNG_FORMAT_UNSUPPORTED");
                header=true;
            } else if(type==0x49484452)throw invalid("PNG_DUPLICATE_IHDR");
            if(type==0x49444154) { if(length>0)data=true; }
            if(type==0x49454e44) {
                if(length!=0 || !data || position+12!=bytes.length)throw invalid("PNG_IEND_INVALID");
                end=true;
            }
            position+=length+12;
        }
        if(!end)throw invalid("PNG_IEND_MISSING");
        return new int[]{width,height};
    }

    static String sha256(byte[] bytes) {
        try {
            byte[] digest=MessageDigest.getInstance("SHA-256").digest(bytes);
            char[] result=new char[64]; String hex="0123456789abcdef";
            for(int i=0;i<digest.length;i++) { result[i*2]=hex.charAt((digest[i]&255)>>>4); result[i*2+1]=hex.charAt(digest[i]&15); }
            return new String(result);
        } catch(NoSuchAlgorithmException error) { throw new AssertionError(error); }
    }

    private static IllegalArgumentException invalid(String reason) {
        return new IllegalArgumentException("VFX_PROJECT_RESOURCE_"+reason);
    }
}
