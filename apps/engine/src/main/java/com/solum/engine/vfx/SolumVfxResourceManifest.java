package com.solum.engine.vfx;

import java.io.IOException;
import java.nio.file.Path;
import java.util.HashSet;
import com.solum.engine.vfx.SolumVfxDocumentCodec.Transfer;
import static com.solum.engine.vfx.SolumVfxResourceCatalog.*;

/** Versioned native project-resource recipe. Opening verifies, but never activates a catalog. */
public final class SolumVfxResourceManifest {
    public static final String SCHEMA = "solum.vfx.project-resources/v1";
    private static final int MAX_RESOURCES = SolumVfxProjectResources.MAX_RESOURCES;

    public static final class Pack {
        public final String provenance;
        private final Resource[] resources;

        private Pack(String provenance, Resource[] resources) {
            this.provenance = provenance;
            this.resources = resources.clone();
        }

        public Resource[] resources() { return resources.clone(); }

        /** Caller owns consumers and must release them before closing this scope. */
        public AutoCloseable activate() throws IOException {
            return SolumVfxProjectResources.activate(resources);
        }
    }

    private SolumVfxResourceManifest() {}

    public static void save(Path projectRoot, Path manifest, Resource[] resources,
            String provenance) throws IOException {
        Pack pack = verify(projectRoot, resources, provenance);
        SolumVfxDocumentFile.writeAtomic(manifest, encode(pack));
    }

    public static Pack load(Path projectRoot, Path manifest) throws IOException {
        return decode(projectRoot, SolumVfxDocumentFile.read(manifest));
    }

    public static Pack decode(Path projectRoot, String document) throws IOException {
        if (document == null) throw invalid("MISSING");
        Transfer transfer = new Transfer(SCHEMA, document);
        String provenance = transfer.s("provenance", null);
        int count = transfer.count("resources", 0, MAX_RESOURCES);
        Resource[] resources = new Resource[count];
        for (int index = 0; index < count; index++)
            resources[index] = resource(transfer, "resource." + index, null, projectRoot);
        transfer.finish();
        Pack verified = verify(projectRoot, resources, provenance);
        if (!encode(verified).equals(document)) throw invalid("METADATA_MISMATCH_OR_NONCANONICAL");
        return verified;
    }

    private static String encode(Pack pack) throws IOException {
        Transfer transfer = new Transfer(SCHEMA, null);
        transfer.s("provenance", pack.provenance);
        transfer.count("resources", pack.resources.length, MAX_RESOURCES);
        for (int index = 0; index < pack.resources.length; index++)
            resource(transfer, "resource." + index, pack.resources[index], null);
        return transfer.finish();
    }

    /** Reuse preparation owners rather than trusting executable flags/declared dimensions. */
    private static Pack verify(Path root, Resource[] resources, String provenance) throws IOException {
        if (root == null || provenance == null || provenance.isEmpty() || provenance.length() > 4096)
            throw invalid("ROOT_OR_PROVENANCE_INVALID");
        if (resources == null || resources.length == 0 || resources.length > MAX_RESOURCES)
            throw invalid("RESOURCE_COUNT");
        HashSet<String> ids = new HashSet<>();
        Resource[] verified = new Resource[resources.length];
        for (int index = 0; index < resources.length; index++) {
            Resource resource = resources[index];
            if (resource == null || resource.id == null || !ids.add(resource.id)
                    || resource.projectFile == null || resource.packagedPath == null
                    || !resource.packagedPath.startsWith("project:"))
                throw invalid("RESOURCE_INVALID_OR_DUPLICATE");
            String relative = resource.packagedPath.substring("project:".length());
            if (!resource.projectFile.equals(SolumVfxProjectResources.resolve(root, relative)))
                throw invalid("RESOURCE_ROOT_MISMATCH");
            if (resource.type == Type.TEXTURE) {
                verified[index] = SolumVfxProjectResources.texture(root, relative,
                    logicalId(resource.id), resource.materialPath, resource.colorSpace,
                    resource.alphaSemantic, resource.wrap);
            } else if (resource.type == Type.MESH) {
                verified[index] = SolumVfxProjectResources.mesh(root, relative,
                    logicalId(resource.id), resource.vertexCount, resource.indexCount,
                    resource.meshCoordinateBasis);
            } else if (resource.type == Type.MATERIAL && resource.materialPath == MaterialPath.AUTHORED_FUNCTION) {
                if(!resource.id.startsWith(SolumVfxMaterialProgram.ID_PREFIX))throw invalid("MATERIAL_ID_TYPE");
                verified[index] = SolumVfxMaterialProgram.prepare(root,relative,
                    logicalId(resource.id.substring(SolumVfxMaterialProgram.ID_PREFIX.length())));
            } else if (resource.type != Type.MASK) {
                throw invalid("RESOURCE_TYPE_UNSUPPORTED");
            }
        }
        // Mask views may precede their texture in the manifest. Resolve in a second pass.
        for (int index = 0; index < resources.length; index++) {
            Resource resource = resources[index];
            if (resource.type != Type.MASK) continue;
            if (!resource.id.endsWith(".mask")) throw invalid("MASK_PARENT_MISSING");
            String parent = resource.id.substring(0, resource.id.length() - 5);
            for (Resource prepared : verified)
                if (prepared != null && prepared.type == Type.TEXTURE && prepared.id.equals(parent)) {
                    verified[index] = SolumVfxProjectResources.maskView(prepared);
                    break;
                }
            if (verified[index] == null) throw invalid("MASK_PARENT_MISSING");
        }
        for (int index = 0; index < resources.length; index++) {
            if (!encodedResource(resources[index]).equals(encodedResource(verified[index])))
                throw invalid("METADATA_MISMATCH:" + index);
        }
        SolumVfxProjectResources.validateResourceBudget(verified);
        SolumVfxProjectResources.validateMaterialDependencies(verified);
        return new Pack(provenance, verified);
    }

    private static String logicalId(String id) {
        int suffix = id.length() - 65;
        if (suffix < 1 || id.charAt(suffix) != '.'
                || !id.substring(suffix + 1).matches("[0-9a-f]{64}"))
            throw invalid("CONTENT_ID_INVALID");
        return id.substring(0, suffix);
    }

    private static String encodedResource(Resource resource) throws IOException {
        Transfer transfer = new Transfer(SCHEMA, null);
        resource(transfer, "resource", resource, null);
        return transfer.finish();
    }

    /** Full descriptor inventory, excluding absolute machine-specific projectFile. */
    private static Resource resource(Transfer t, String p, Resource r, Path root) throws IOException {
        String id = t.s(p + ".id", r == null ? null : r.id);
        Type type = t.e(p + ".type", Type.class, r == null ? null : r.type);
        String location = t.s(p + ".location", r == null ? null : r.packagedPath);
        boolean executable = t.b(p + ".executable", r != null && r.executable);
        long revision = t.revision(p + ".revision", r == null ? 0 : r.revision);
        MaterialPath material = t.e(p + ".material", MaterialPath.class, r == null ? null : r.materialPath);
        ColorSpace color = t.e(p + ".colorSpace", ColorSpace.class, r == null ? null : r.colorSpace);
        AlphaSemantic alpha = t.e(p + ".alpha", AlphaSemantic.class, r == null ? null : r.alphaSemantic);
        Wrap wrap = t.e(p + ".wrap", Wrap.class, r == null ? null : r.wrap);
        int width = t.i(p + ".width", r == null ? 0 : r.width);
        int height = t.i(p + ".height", r == null ? 0 : r.height);
        int length = t.i(p + ".bytes", r == null ? 0 : r.byteLength);
        String sha = t.s(p + ".sha256", r == null ? null : r.sha256);
        int vertices = t.i(p + ".vertices", r == null ? 0 : r.vertexCount);
        int indices = t.i(p + ".indices", r == null ? 0 : r.indexCount);
        MeshCoordinateBasis basis = t.e(p + ".basis", MeshCoordinateBasis.class, r == null ? null : r.meshCoordinateBasis);
        SampleChannels channels = t.e(p + ".channels", SampleChannels.class, r == null ? null : r.sampleChannels);
        MipRequest mips = t.e(p + ".mips", MipRequest.class, r == null ? null : r.mipRequest);
        if (!t.reading) return r;
        if (!location.startsWith("project:")) throw invalid("PROJECT_LOCATION_REQUIRED");
        Path file = SolumVfxProjectResources.resolve(root, location.substring("project:".length()));
        return new Resource(id, type, location, executable, revision, material, color, alpha, wrap,
            width, height, length, sha, vertices, indices, basis, channels, mips, file);
    }

    private static IllegalArgumentException invalid(String reason) {
        return new IllegalArgumentException("VFX_RESOURCE_MANIFEST_" + reason);
    }
}
