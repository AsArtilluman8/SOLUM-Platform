package com.solum.engine.editor;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.view.MotionEvent;
import android.view.View;

import com.solum.engine.creator.SolumAnvilPanelModel;

/** Wireframe preview of the mesh evaluated by the native Anvil recipe session.
 * Drag horizontally/vertically to orbit. Uses SolumAnvilPanelModel.wireframe, the same
 * projection as the host frame check, so the panel and the check show the same image.
 */
public final class SolumAnvilPreviewView extends View {
    private final Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
    private SolumAnvilPanelModel.Mesh mesh;
    private String emptyMessage = "";
    private float yaw = 35f, pitch = 25f, lastX, lastY;

    public SolumAnvilPreviewView(Context context) {
        super(context);
        float density = context.getResources().getDisplayMetrics().density;
        line.setColor(Color.rgb(98, 214, 232));
        line.setStrokeWidth(Math.max(1f, density));
        text.setColor(Color.rgb(170, 182, 196));
        text.setTextSize(13f * density);
        setBackgroundColor(Color.rgb(16, 20, 26));
        setContentDescription("Anvil mesh preview");
    }

    public void show(SolumAnvilPanelModel.Mesh value, String messageWhenEmpty) {
        mesh = value;
        emptyMessage = messageWhenEmpty == null ? "" : messageWhenEmpty;
        invalidate();
    }

    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        float[] segments = SolumAnvilPanelModel.wireframe(mesh, getWidth(), getHeight(), yaw, pitch);
        if (segments.length == 0) {
            canvas.drawText(emptyMessage, 16f, getHeight() * 0.5f, text);
            return;
        }
        canvas.drawLines(segments, line);
    }

    @Override public boolean onTouchEvent(MotionEvent event) {
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                lastX = event.getX();
                lastY = event.getY();
                getParent().requestDisallowInterceptTouchEvent(true);
                return true;
            case MotionEvent.ACTION_MOVE:
                yaw += (event.getX() - lastX) * 0.4f;
                pitch = Math.max(-85f, Math.min(85f, pitch + (event.getY() - lastY) * 0.4f));
                lastX = event.getX();
                lastY = event.getY();
                invalidate();
                return true;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL:
                getParent().requestDisallowInterceptTouchEvent(false);
                return true;
            default:
                return super.onTouchEvent(event);
        }
    }
}
