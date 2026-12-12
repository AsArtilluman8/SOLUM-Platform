import com.solum.engine.creator.SolumAnvilRecipeEditor;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.nio.file.Files;
import java.nio.file.Path;

public final class CheckAnvilRecipeEditor {
    private static byte[] utf8(String value) { return value.getBytes(StandardCharsets.UTF_8); }
    private static void equal(byte[] actual, byte[] expected) {
        if (!Arrays.equals(actual, expected)) throw new AssertionError(new String(actual, StandardCharsets.UTF_8));
    }
    private static void apply(SolumAnvilRecipeEditor editor, String action) { editor.apply(utf8(action)); }
    private static void reject(SolumAnvilRecipeEditor editor, String action, String code) {
        try { apply(editor, action); }
        catch (IllegalArgumentException error) {
            if (error.getMessage().contains("REASON_CODE=" + code)) return;
            throw error;
        }
        throw new AssertionError("Accepted " + action);
    }
    public static void main(String[] args) throws java.io.IOException {
        if (args.length == 2 && args[0].equals("--parity")) {
            Path dir = Path.of(args[1]);
            var lines = Files.readAllLines(dir.resolve("scenario.jsonl"));
            try (SolumAnvilRecipeEditor editor = new SolumAnvilRecipeEditor(utf8(lines.get(0)))) {
                for (String action : lines.subList(1, lines.size())) apply(editor, action);
                Files.write(dir.resolve("recipe.json"), editor.readRecipe());
                Files.write(dir.resolve("result.json"), editor.evaluateMesh());
            }
            return;
        }
        String base = "{\"schema\":\"solum.anvil.mesh_recipe\",\"version\":1,"
            + "\"base\":{\"primitive\":\"box\",\"size\":[1,1,1],\"center\":[0,0,0]},";
        String initial = base + "\"ops\":[],\"modifiers\":[]}";
        String crease = "{\"op\":\"crease_by_angle\",\"degrees\":65.5}";
        String subdivide = "{\"op\":\"subdivide\",\"levels\":1}";
        String mirror = "{\"kind\":\"mirror\",\"axis\":0,\"enabled\":false}";
        String weld = "{\"kind\":\"weld\",\"distance\":0.01}";
        String undo = "{\"action\":\"undo\"}", redo = "{\"action\":\"redo\"}";
        try (SolumAnvilRecipeEditor editor = new SolumAnvilRecipeEditor(utf8(initial))) {
            String[] actions = {
                "{\"action\":\"add\",\"target\":\"ops\",\"index\":0,\"value\":" + crease + "}",
                "{\"action\":\"add\",\"target\":\"ops\",\"index\":1,\"value\":" + subdivide + "}",
                "{\"action\":\"move\",\"target\":\"ops\",\"index\":1,\"to\":0}",
                "{\"action\":\"remove\",\"target\":\"ops\",\"index\":1}",
                "{\"action\":\"add\",\"target\":\"modifiers\",\"index\":0,\"value\":" + mirror + "}",
                "{\"action\":\"add\",\"target\":\"modifiers\",\"index\":0,\"value\":" + weld + "}",
                "{\"action\":\"move\",\"target\":\"modifiers\",\"index\":0,\"to\":1}",
                "{\"action\":\"remove\",\"target\":\"modifiers\",\"index\":0}"
            };
            byte[][] snapshots = new byte[actions.length + 1][];
            snapshots[0] = editor.readRecipe();
            equal(snapshots[0], utf8(initial));
            for (int i = 0; i < actions.length; i++) {
                apply(editor, actions[i]);
                snapshots[i + 1] = editor.readRecipe();
            }
            equal(editor.readRecipe(), utf8(base + "\"ops\":[" + subdivide + "],\"modifiers\":[" + weld + "]}"));
            for (int i = actions.length - 1; i >= 0; i--) {
                apply(editor, undo);
                equal(editor.readRecipe(), snapshots[i]);
            }
            reject(editor, undo, "RECIPE_UNDO_EMPTY");
            reject(editor, "{\"action\":\"add\",\"target\":\"ops\",\"index\":0,\"value\":{\"op\":\"bad\"}}",
                "RECIPE_OP_UNSUPPORTED_OP0");
            equal(editor.readRecipe(), snapshots[0]);
            for (int i = 1; i <= actions.length; i++) {
                apply(editor, redo);
                equal(editor.readRecipe(), snapshots[i]);
            }
            apply(editor, undo);
            apply(editor, "{\"action\":\"move\",\"target\":\"ops\",\"index\":0,\"to\":0}");
            apply(editor, redo);
            equal(editor.readRecipe(), snapshots[actions.length]);
            apply(editor, undo);
            apply(editor, "{\"action\":\"remove\",\"target\":\"modifiers\",\"index\":1}");
            reject(editor, redo, "RECIPE_REDO_EMPTY");
        }
        if (args.length > 0) {
            try (SolumAnvilRecipeEditor editor = new SolumAnvilRecipeEditor(Files.readAllBytes(Path.of(args[0])))) {
                byte[] original = editor.readRecipe();
                apply(editor, "{\"action\":\"enable\",\"target\":\"modifiers\",\"index\":3,\"enabled\":false}");
                if (Arrays.equals(original, editor.readRecipe())) throw new AssertionError("Boolean did not toggle");
                apply(editor, undo);
                equal(editor.readRecipe(), original);
            }
        }
        System.out.println("PASS Anvil JNI edit, byte-exact undo/redo, and history branching");
    }
}
