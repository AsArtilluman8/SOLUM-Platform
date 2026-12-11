package com.solum.engine.editor;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;

/** Real Android vector-like Drawable for the three existing transform actions; no emoji/font. */
public final class SolumTransformToolIcon extends Drawable {
    private final int mode;
    private final int size;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final RectF rect = new RectF();
    private int color = 0xffdce8ed;
    private int alpha = 255;

    public SolumTransformToolIcon(int mode, float density) {
        if (mode < 0 || mode > 2 || !Float.isFinite(density) || density <= 0) {
            throw new IllegalArgumentException("transform_tool_icon_contract");
        }
        this.mode = mode;
        size = Math.max(1, Math.round(20 * density));
        paint.setStrokeWidth(1.7f);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeJoin(Paint.Join.ROUND);
    }

    @Override public void draw(Canvas canvas) {
        int saved = canvas.save();
        canvas.translate(getBounds().left, getBounds().top);
        canvas.scale(getBounds().width()/24f, getBounds().height()/24f);
        paint.setColor(color);
        paint.setAlpha(alpha);
        paint.setStyle(Paint.Style.STROKE);
        if (mode == 0) {
            canvas.drawLine(3,12,21,12,paint); canvas.drawLine(12,3,12,21,paint);
            chevron(canvas,6,9,3,12,6,15); chevron(canvas,18,9,21,12,18,15);
            chevron(canvas,9,6,12,3,15,6); chevron(canvas,9,18,12,21,15,18);
        } else if (mode == 1) {
            rect.set(4,4,20,20);
            canvas.drawArc(rect,-50,280,false,paint);
            chevron(canvas,16,3,20,6,20,2);
            paint.setStyle(Paint.Style.FILL);
            canvas.drawCircle(12,12,1.7f,paint);
        } else {
            rect.set(3,10,14,21);
            canvas.drawRoundRect(rect,1,1,paint);
            canvas.drawLine(10,14,21,3,paint);
            chevron(canvas,15,3,21,3,21,9);
        }
        canvas.restoreToCount(saved);
    }

    private void chevron(Canvas canvas, float ax, float ay, float bx, float by,
            float cx, float cy) {
        path.reset(); path.moveTo(ax,ay); path.lineTo(bx,by); path.lineTo(cx,cy);
        canvas.drawPath(path,paint);
    }

    @Override public boolean isStateful() { return true; }
    @Override protected boolean onStateChange(int[] state) {
        boolean selected = false, enabled = false;
        for (int value : state) {
            if (value == android.R.attr.state_selected) selected = true;
            if (value == android.R.attr.state_enabled) enabled = true;
        }
        int next = !enabled ? 0xff71838a : selected ? 0xff6ee6df : 0xffdce8ed;
        if (next == color) return false;
        color = next; invalidateSelf(); return true;
    }
    @Override public int getIntrinsicWidth() { return size; }
    @Override public int getIntrinsicHeight() { return size; }
    @Override public void setAlpha(int alpha) { this.alpha = alpha; invalidateSelf(); }
    @Override public void setColorFilter(ColorFilter filter) {
        paint.setColorFilter(filter); invalidateSelf();
    }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
