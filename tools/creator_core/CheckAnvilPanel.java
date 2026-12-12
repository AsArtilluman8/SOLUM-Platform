import com.solum.engine.creator.SolumAnvilPanelModel;
import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Font;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.geom.Line2D;
import java.awt.image.BufferedImage;
import java.io.File;
import java.util.Locale;
import javax.imageio.ImageIO;

/** Drives the editor's Anvil panel model through the real native recipe session and
 * renders the evaluated meshes with the panel's own wireframe projection.
 * Usage: java -Djava.awt.headless=true CheckAnvilPanel <out.png>
 */
public final class CheckAnvilPanel {
    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }

    private static final int TILE_W = 480, TILE_H = 400, PREVIEW_H = 320;

    private static void tile(Graphics2D g, int col, int row, String title, SolumAnvilPanelModel model) {
        int x0 = col * TILE_W, y0 = row * TILE_H;
        g.setColor(new Color(16, 20, 26));
        g.fillRect(x0 + 6, y0 + 6, TILE_W - 12, TILE_H - 12);
        float[] seg = SolumAnvilPanelModel.wireframe(model.mesh(), TILE_W - 12, PREVIEW_H, 35, 25);
        g.setColor(new Color(98, 214, 232));
        g.setStroke(new BasicStroke(1.2f));
        for (int i = 0; i + 3 < seg.length; i += 4)
            g.draw(new Line2D.Float(x0 + 6 + seg[i], y0 + 30 + seg[i + 1], x0 + 6 + seg[i + 2], y0 + 30 + seg[i + 3]));
        SolumAnvilPanelModel.Mesh m = model.mesh();
        g.setColor(new Color(230, 236, 242));
        g.setFont(new Font(Font.SANS_SERIF, Font.BOLD, 15));
        g.drawString(title, x0 + 16, y0 + 26);
        g.setColor(new Color(170, 182, 196));
        g.setFont(new Font(Font.SANS_SERIF, Font.PLAIN, 13));
        g.drawString(String.format(Locale.US, "%d verts · %d faces · %d tris · %s", m.verts, m.faces,
            m.triangles, m.closed ? "closed" : "open"), x0 + 16, y0 + TILE_H - 36);
        g.drawString(model.stackSummary(), x0 + 16, y0 + TILE_H - 18);
    }

    public static void main(String[] args) throws Exception {
        check(SolumAnvilPanelModel.nativeAvailable(), SolumAnvilPanelModel.nativeReason());
        BufferedImage image = new BufferedImage(TILE_W * 2, TILE_H * 2, BufferedImage.TYPE_INT_RGB);
        Graphics2D g = image.createGraphics();
        g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
        g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
        g.setColor(new Color(30, 36, 44));
        g.fillRect(0, 0, image.getWidth(), image.getHeight());

        try (SolumAnvilPanelModel model = new SolumAnvilPanelModel()) {
            check(model.mesh() != null && model.mesh().faces > 0, "box base: " + model.lastError());
            String base = model.recipeJson();
            tile(g, 0, 0, "Куб (база)", model);

            check(model.addStep("op.inset_top"), "inset: " + model.lastError());
            check(model.addStep("op.extrude_top"), "extrude: " + model.lastError());
            check(model.addStep("mod.subdivide"), "subdivide modifier: " + model.lastError());
            long faces = model.mesh().faces;
            check(faces > 6, "steps must change the mesh");
            String edited = model.recipeJson();
            tile(g, 1, 0, "Куб + вставка + выдавливание + сглаживание", model);

            check(model.undo() && model.undo() && model.undo(), "undo: " + model.lastError());
            check(model.recipeJson().equals(base), "undo must restore the base recipe byte-exact");
            check(!model.canUndo() && model.canRedo(), "history flags after undo");
            check(model.redo() && model.redo() && model.redo(), "redo: " + model.lastError());
            check(model.recipeJson().equals(edited), "redo must restore the edited recipe byte-exact");
            check(model.mesh().faces == faces, "redo must restore the mesh");

            check(model.reset("cylinder"), "cylinder: " + model.lastError());
            check(model.addStep("mod.mirror_x") && model.addStep("mod.array_z"), "cylinder mods: " + model.lastError());
            tile(g, 0, 1, "Цилиндр + зеркало + массив ×3", model);

            check(model.reset("grid"), "grid: " + model.lastError());
            check(model.addStep("mod.solidify") && model.addStep("op.crease"), "grid steps: " + model.lastError());
            tile(g, 1, 1, "Плоскость + толщина + фаски", model);

            for (String step : SolumAnvilPanelModel.STEPS) {
                check(model.reset(step.equals("mod.solidify") ? "grid" : "box"), "reset");
                check(model.addStep(step), "step " + step + ": " + model.lastError());
            }
            for (int i = 0; i < 6; i++) model.reset(SolumAnvilPanelModel.BASES[i % 3]);  // session reuse, limit 4
            check(model.mesh() != null, "sessions must be released on reset");
        }
        g.dispose();
        File out = new File(args.length > 0 ? args[0] : "out/anvil_panel/anvil_panel.png");
        out.getAbsoluteFile().getParentFile().mkdirs();
        ImageIO.write(image, "png", out);
        System.out.println("PASS Anvil panel model: steps, byte-exact undo/redo, session reuse; frame " + out);
    }
}
