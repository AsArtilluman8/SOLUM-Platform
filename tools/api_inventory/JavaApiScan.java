import com.sun.source.tree.*;
import com.sun.source.util.*;
import javax.lang.model.element.Modifier;
import javax.tools.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;

/** Parse only: no symbol resolution, annotation processors, Android SDK or execution of sources. */
public final class JavaApiScan {
    static String quote(String text) {
        StringBuilder out = new StringBuilder("\"");
        for (char ch : text.toCharArray()) {
            if (ch == '"' || ch == '\\') out.append('\\').append(ch);
            else if (ch < 32) out.append(String.format("\\u%04x", (int) ch));
            else out.append(ch);
        }
        return out.append('"').toString();
    }
    static String sha(String text) throws Exception {
        byte[] bytes = MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8));
        StringBuilder out = new StringBuilder();
        for(byte value:bytes) out.append(String.format("%02x", value & 255));
        return out.toString();
    }
    public static void main(String[] args) throws Exception {
        Path root = Paths.get(args[0]).toRealPath();
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        if(compiler == null) throw new IllegalStateException("JAVA_COMPILER_UNAVAILABLE");
        try (PrintWriter out = new PrintWriter(Files.newBufferedWriter(Paths.get(args[2]), StandardCharsets.UTF_8))) {
            for(String relative:Files.readAllLines(Paths.get(args[1]), StandardCharsets.UTF_8)) {
                Path file = root.resolve(relative).normalize();
                if(!file.startsWith(root)) throw new IllegalArgumentException("SOURCE_OUTSIDE_ROOT");
                DiagnosticCollector<JavaFileObject> diagnostics = new DiagnosticCollector<>();
                List<String> rows = new ArrayList<>();
                String recoveryError = "";
                try(StandardJavaFileManager manager = compiler.getStandardFileManager(diagnostics, Locale.ROOT, StandardCharsets.UTF_8)) {
                    JavacTask task = (JavacTask) compiler.getTask(null,manager,diagnostics,
                        Arrays.asList("-proc:none", "-Xlint:none", "-encoding", "UTF-8"),null,
                        manager.getJavaFileObjects(file.toFile()));
                    for(CompilationUnitTree unit:task.parse()) {
                        String source = unit.getSourceFile().getCharContent(true).toString();
                        Trees trees = Trees.instance(task);
                        DocTrees docs = DocTrees.instance(task);
                        SourcePositions positions = trees.getSourcePositions();
                        String pkg = unit.getPackageName()==null ? "" : unit.getPackageName().toString();
                        new TreePathScanner<Void,Void>() {
                            final Deque<String> owners = new ArrayDeque<>();
                            final Deque<Tree.Kind> kinds = new ArrayDeque<>();
                            final Deque<String> access = new ArrayDeque<>();
                            final Deque<String> ownerDocs = new ArrayDeque<>();
                            int anonymous;
                            @Override public Void visitClass(ClassTree node,Void unused) {
                                String name = node.getSimpleName().toString();
                                if(name.isEmpty()) name = "<anonymous"+(++anonymous)+">";
                                boolean implicitPublic = kinds.peekLast()==Tree.Kind.INTERFACE
                                    || kinds.peekLast()==Tree.Kind.ANNOTATION_TYPE;
                                owners.addLast(name); kinds.addLast(node.getKind());
                                Set<Modifier> flags = node.getModifiers().getFlags();
                                access.addLast(flags.contains(Modifier.PUBLIC)||implicitPublic ? "public"
                                    : flags.contains(Modifier.PRIVATE) ? "private" : "package");
                                String classDoc=docs.getDocComment(getCurrentPath());
                                ownerDocs.addLast(classDoc==null?"":classDoc.substring(0,Math.min(2048,classDoc.length())));
                                super.visitClass(node,unused);
                                owners.removeLast(); kinds.removeLast(); access.removeLast();ownerDocs.removeLast();
                                return null;
                            }
                            @Override public Void visitMethod(MethodTree node,Void unused) {
                                try {
                                    long start = positions.getStartPosition(unit,node);
                                    long end = node.getBody()==null ? positions.getEndPosition(unit,node)
                                        : positions.getStartPosition(unit,node.getBody());
                                    long line = unit.getLineMap().getLineNumber(start);
                                    if(start<0 || end<start) return super.visitMethod(node,unused);
                                    String name = node.getReturnType()==null ? owners.peekLast() : node.getName().toString();
                                    String owner = (pkg.isEmpty()?"":pkg+".")+String.join(".",owners);
                                    Set<Modifier> flags = node.getModifiers().getFlags();
                                    boolean iface = kinds.peekLast()==Tree.Kind.INTERFACE || kinds.peekLast()==Tree.Kind.ANNOTATION_TYPE;
                                    String visibility = flags.contains(Modifier.PUBLIC) ? "public"
                                        : flags.contains(Modifier.PROTECTED) ? "protected"
                                        : flags.contains(Modifier.PRIVATE) ? "private" : iface ? "public" : "package";
                                    String signature = source.substring((int)start,(int)end).trim().replaceAll("\\s+"," ");
                                    String doc = docs.getDocComment(getCurrentPath());
                                    if(doc==null) doc="";
                                    if(doc.length()>2048) doc=doc.substring(0,2048);
                                    List<String> params = new ArrayList<>();
                                    for(VariableTree p:node.getParameters()) params.add(p.getType().toString());
                                    String symbol = owner+"#"+name+"("+String.join(",",params)+")";
                                    String body = node.getBody()==null ? "" : node.getBody().toString();
                                    boolean exposed = !access.contains("private") && !access.contains("package")
                                        && (visibility.equals("public") || visibility.equals("protected"));
                                    rows.add("{\"kind\":\"function\",\"path\":"+quote(relative)
                                        +",\"owner\":"+quote(owner)+",\"name\":"+quote(name)
                                        +",\"line\":"+line+",\"signature\":"+quote(signature)
                                        +",\"symbol_key\":"+quote(symbol)+",\"visibility\":"+quote(visibility)
                                        +",\"owner_public\":"+exposed+",\"definition\":"+(node.getBody()!=null)
                                        +",\"native\":"+flags.contains(Modifier.NATIVE)
                                        +",\"static\":"+flags.contains(Modifier.STATIC)
                                        +",\"constructor\":"+(node.getReturnType()==null)
                                        +",\"doc\":"+quote(doc)+",\"owner_doc\":"+quote(ownerDocs.peekLast()==null?"":ownerDocs.peekLast())
                                        +",\"body_sha256\":"+quote(body.length()>=200?sha(body):"")+"}");
                                } catch(Exception error) { throw new IllegalStateException(error); }
                                return super.visitMethod(node,unused);
                            }
                        }.scan(unit,null);
                    }
                } catch(RuntimeException error) { recoveryError="JAVA_AST_RECOVERY_FAILED:"+error.getClass().getSimpleName(); }
                List<String> errors = new ArrayList<>();
                if(!recoveryError.isEmpty())errors.add(recoveryError);
                for(Diagnostic<?> item:diagnostics.getDiagnostics()) {
                    if(item.getKind()==Diagnostic.Kind.ERROR && errors.size()<6)
                        errors.add(item.getCode()+":"+item.getLineNumber()+":"+item.getMessage(Locale.ROOT));
                }
                for(String row:rows) out.println(row);
                out.println("{\"kind\":\"file\",\"path\":"+quote(relative)+",\"status\":"
                    +quote(errors.isEmpty()?"AST_PARSED":"PARTIAL_AST")+",\"errors\":"+quote(String.join(" | ",errors))+"}");
                out.flush();
            }
        }
    }
}
