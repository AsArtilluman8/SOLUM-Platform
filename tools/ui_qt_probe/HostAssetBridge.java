// HOST PROBE ONLY: calls the existing engine owners, never a second asset registry.
import com.solum.engine.runtime.assets.SolumAssetRegistryV1;
import com.solum.engine.editor.SolumContentBrowserV1;
import java.io.*;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

public final class HostAssetBridge {
    private static final long MAX_IMPORT = 8L * 1024 * 1024;
    private static final class Store implements SolumAssetRegistryV1.AtomicStore {
        final Path path;
        Store(Path path) { this.path=path; }
        public boolean exists() { return Files.isRegularFile(path); }
        public byte[] read() throws Exception {
            if(Files.size(path)>4*1024*1024)throw new IOException("snapshot_budget");
            return Files.readAllBytes(path);
        }
        public void write(byte[] bytes) throws Exception {
            if(bytes.length>4*1024*1024)throw new IOException("snapshot_budget");
            Path temp=Files.createTempFile(path.getParent(),"registry-",".part");
            try {
                try(FileOutputStream stream=new FileOutputStream(temp.toFile())) { stream.write(bytes);stream.getFD().sync(); }
                Files.move(temp,path,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
            } finally { Files.deleteIfExists(temp); }
        }
    }
    private static String quote(String value) {
        StringBuilder out=new StringBuilder("\"");
        for(char c:value.toCharArray()) {
            if(c=='"'||c=='\\')out.append('\\').append(c);
            else if(c<32)out.append(String.format(Locale.ROOT,"\\u%04x",(int)c));
            else out.append(c);
        }
        return out.append('"').toString();
    }
    private static String strings(List<String> values) {
        StringJoiner out=new StringJoiner(",","[","]");for(String value:values)out.add(quote(value));return out.toString();
    }
    private static boolean contained(File root,File candidate) throws IOException {
        String base=root.getCanonicalPath(),path=candidate.getCanonicalPath();
        return path.startsWith(base+File.separator);
    }
    public static void main(String[] args) {
        try { run(args); }
        catch(Exception error) {
            // No stack traces/paths in public diagnostic; no success receipt on exceptions.
            System.out.println("{\"accepted\":false,\"owner\":\"UI_HOST_ASSET_BRIDGE\",\"reason\":\"BRIDGE_"+error.getClass().getSimpleName()+"\",\"action\":\"NO_AUTOMATIC_RETRY_REOPEN_REGISTRY\"}");
            System.exit(2);
        }
    }
    private static void run(String[] args) throws Exception {
        if(args.length<4||!args[1].matches("[A-Za-z0-9_-]{1,48}"))throw new IllegalArgumentException("arguments");
        File workspaceRoot=new File(args[0]).getCanonicalFile();
        File project=new File(workspaceRoot,args[1]).getCanonicalFile();
        File sources=new File(args[2]).getCanonicalFile();
        if(!contained(workspaceRoot,project))throw new SecurityException("project_boundary");
        Files.createDirectories(project.toPath());
        try(FileChannel lockChannel=FileChannel.open(project.toPath().resolve("registry.lock"),StandardOpenOption.CREATE,StandardOpenOption.WRITE);
            FileLock lock=lockChannel.tryLock()) {
            if(lock==null)throw new IOException("project_busy");
            SolumAssetRegistryV1 registry=SolumAssetRegistryV1.open(new File(project,"assets"),new Store(project.toPath().resolve("registry.properties")),MAX_IMPORT);
            String operation=args[3];
            int operationEnd=operation.equals("query")?4:operation.equals("import")?5:operation.equals("rename")?6:-1;
            if(operationEnd<0||args.length<operationEnd)throw new IllegalArgumentException("operation_arguments");
            String search="",folder=SolumContentBrowserV1.FOLDER_ALL,type="",validation="",sort="TYPE_THEN_NAME",collection="";
            boolean verifyHashes=false;
            final Set<String> members=new HashSet<>();
            if(args.length!=operationEnd) {
                if(args.length!=operationEnd+9||!args[operationEnd].equals("--query"))throw new IllegalArgumentException("query_arguments");
                search=args[operationEnd+1];folder=args[operationEnd+2];type=args[operationEnd+3];validation=args[operationEnd+4];sort=args[operationEnd+5];collection=args[operationEnd+6];
                if(search.length()>128||args[operationEnd+7].length()>8256)throw new IllegalArgumentException("query_budget");
                if(!args[operationEnd+7].isEmpty())for(String id:args[operationEnd+7].split(",")) {
                    if(!id.matches("[A-Za-z0-9._:-]{1,128}"))throw new IllegalArgumentException("collection_reference");
                    members.add(id);
                }
                if(members.size()>64)throw new IllegalArgumentException("collection_budget");
                if(!args[operationEnd+8].equals("true")&&!args[operationEnd+8].equals("false"))throw new IllegalArgumentException("hash_flag");
                verifyHashes=Boolean.parseBoolean(args[operationEnd+8]);
            }
            final boolean collectionActive=!collection.isEmpty();
            SolumContentBrowserV1.ProjectMetadata metadata=new SolumContentBrowserV1.ProjectMetadata() {
                public List<String> tags(String id) {return collectionActive&&members.contains(id)?Collections.singletonList("ui:collection"):Collections.emptyList();}
                public List<String> usedBy(String id) {return Collections.emptyList();}
            };
            SolumContentBrowserV1 browser=new SolumContentBrowserV1(registry,metadata,null);
            boolean accepted=true,changed=false;String reason="QUERY_COMPLETE",assetId="";
            if(operation.equals("import")) {
                File source=new File(sources,args[4]).getCanonicalFile();
                if(!contained(sources,source)||!source.isFile()||source.length()>MAX_IMPORT)throw new SecurityException("source_boundary");
                String name=source.getName(),ext=name.contains(".")?name.substring(name.lastIndexOf('.')).toLowerCase(Locale.ROOT):".bin";
                SolumAssetRegistryV1.AssetType importType=Arrays.asList(".png",".jpg",".jpeg",".webp").contains(ext)?SolumAssetRegistryV1.AssetType.TEXTURE:Arrays.asList(".glb",".gltf",".obj",".fbx").contains(ext)?SolumAssetRegistryV1.AssetType.MODEL:SolumAssetRegistryV1.AssetType.OTHER;
                try(InputStream stream=new FileInputStream(source)) {
                    SolumAssetRegistryV1.Receipt receipt=registry.importAsset(null,importType,source.toURI().toString(),name,ext,stream,Collections.emptyList(),null);
                    accepted=receipt.accepted;changed=receipt.changed;reason=receipt.reasonCode;assetId=receipt.entry==null?"":receipt.entry.assetId;
                }
            } else if(operation.equals("rename")) {
                SolumContentBrowserV1.OperationReceipt receipt=browser.rename(args[4],args[5]);
                accepted=receipt.accepted;changed=receipt.changed;reason=receipt.reasonCode;assetId=receipt.assetId;
            } else if(!operation.equals("query"))throw new IllegalArgumentException("operation");
            SolumContentBrowserV1.Query query=new SolumContentBrowserV1.Query(search,folder,
                type.isEmpty()?null:SolumAssetRegistryV1.AssetType.valueOf(type),
                validation.isEmpty()?null:SolumAssetRegistryV1.ValidationState.valueOf(validation),
                collectionActive?Collections.singletonList("ui:collection"):Collections.emptyList(),
                SolumContentBrowserV1.Sort.valueOf(sort),256);
            SolumContentBrowserV1.QueryResult result=browser.query(query,verifyHashes);
            StringJoiner folders=new StringJoiner(",","[","]");
            for(SolumAssetRegistryV1.AssetType category:SolumAssetRegistryV1.AssetType.values())
                folders.add("{\"type\":"+quote(category.name())+",\"folder\":"+quote(SolumContentBrowserV1.folderFor(category))+"}");
            StringJoiner rows=new StringJoiner(",","[","]");
            for(SolumContentBrowserV1.Item item:result.items) {
                SolumAssetRegistryV1.Entry entry=registry.find(item.assetId);
                rows.add("{\"assetId\":"+quote(item.assetId)+",\"name\":"+quote(item.displayName)+",\"type\":"+quote(item.type.name())+",\"folder\":"+quote(item.virtualFolder)+",\"validation\":"+quote(item.validation.name())+",\"dependencies\":"+strings(item.dependencies)+",\"usedBy\":"+strings(item.usedBy)+",\"revision\":"+item.revision+",\"bytes\":"+entry.derivedBytes+",\"derivedPath\":"+quote(entry.derivedPath)+",\"sourceLocator\":"+quote(entry.sourceLocator)+",\"updatedAtMs\":"+item.updatedAtMs+",\"usageKnowledge\":\"UNAVAILABLE_PROJECT_METADATA\",\"license\":\"UNAVAILABLE\"}");
            }
            System.out.println("{\"accepted\":"+accepted+",\"changed\":"+changed+",\"owner\":\"SolumAssetRegistryV1+SolumContentBrowserV1\",\"reason\":"+quote(reason)+",\"assetId\":"+quote(assetId)+",\"generation\":"+result.registryGeneration+",\"total\":"+result.totalRegistryItems+",\"matched\":"+result.matchedItems+",\"truncated\":"+result.truncated+",\"hashesVerified\":"+verifyHashes+",\"folders\":"+folders+",\"items\":"+rows+"}");
        }
    }
}
